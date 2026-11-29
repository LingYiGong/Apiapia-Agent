import logging
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timezone
from typing import Optional, Any
from app.core.database import get_db
from app.core.config import settings as app_settings
from app.models.user import User
from app.models.setting import UserSetting
from app.schemas.setting import (
    UserSettingUpdate,
    UserSettingResponse,
)
from app.api.v1.deps import get_current_user
from app.core.errors import ApiError
from app.core.i18n import tr
from app.services.catalog import has_full_model_access, check_user_can_use_model
from app.services.image_gen import image_gen_service
from app.services.video_gen import video_gen_service
from app.services.speech.service import CAPABILITY_STT, CAPABILITY_TTS, speech_service

logger = logging.getLogger("settings_api")

router = APIRouter(prefix="/settings", tags=["settings"])


async def _validate_visual_model(
    current_user: User,
    model_id: Optional[str],
    service: Any,
    unavailable_code: str,
    forbidden_code: str,
) -> None:
    """Reject visual models that are unavailable or outside account entitlement."""
    model_id = (model_id or "").strip()
    if not model_id:
        return

    catalog = await service.list_available_models()
    entry = next((m for m in catalog if m["id"] == model_id), None)
    if entry is None:
        raise ApiError(status.HTTP_400_BAD_REQUEST, unavailable_code, model_id=model_id)
    if not has_full_model_access(current_user) and not entry.get("is_free"):
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            forbidden_code,
            name=entry.get("name") or model_id,
        )


async def _validate_image_model(current_user: User, model_id: Optional[str]) -> None:
    """Reject image models that are unavailable or outside the account entitlement."""
    await _validate_visual_model(
        current_user,
        model_id,
        image_gen_service,
        "MODEL_IMAGE_UNAVAILABLE",
        "TRIAL_IMAGE_MODEL_FORBIDDEN",
    )


async def _validate_video_model(current_user: User, model_id: Optional[str]) -> None:
    """Reject video models that are unavailable or outside the account entitlement."""
    await _validate_visual_model(
        current_user,
        model_id,
        video_gen_service,
        "MODEL_VIDEO_UNAVAILABLE",
        "TRIAL_VIDEO_MODEL_FORBIDDEN",
    )


async def _validate_audio_model(
    current_user: User, model_id: Optional[str], capability: str
) -> None:
    """Reject an audio model that is unavailable, of the wrong capability, or outside entitlement."""
    model_id = (model_id or "").strip()
    if not model_id:
        return

    label = tr("MODEL_KIND_STT" if capability == CAPABILITY_STT else "MODEL_KIND_TTS")
    catalog = await speech_service.list_available_models()
    entry = next(
        (m for m in catalog if m["id"] == model_id and m.get("capability") == capability),
        None,
    )
    if entry is None:
        # Distinguish "wrong kind of model" from "not available at all": the STT
        # selector being handed a TTS model is a far likelier mistake than a
        # stale id, and it deserves its own message.
        wrong_kind = next((m for m in catalog if m["id"] == model_id), None)
        if wrong_kind is not None:
            other = tr(
                "MODEL_KIND_TTS"
                if wrong_kind.get("capability") == CAPABILITY_TTS
                else "MODEL_KIND_STT"
            )
            raise ApiError(
                status.HTTP_400_BAD_REQUEST,
                "MODEL_AUDIO_WRONG_KIND",
                model_id=model_id,
                other=other,
                label=label,
            )
        raise ApiError(
            status.HTTP_400_BAD_REQUEST,
            "MODEL_AUDIO_UNAVAILABLE",
            label=label,
            model_id=model_id,
        )
    if not has_full_model_access(current_user) and not entry.get("is_free"):
        raise ApiError(
            status.HTTP_403_FORBIDDEN,
            "TRIAL_AUDIO_MODEL_FORBIDDEN",
            label=label,
            name=entry.get("name") or model_id,
        )


@router.get("", response_model=UserSettingResponse)
async def get_user_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(UserSetting).where(UserSetting.user_id == current_user.id)
    setting = (await db.execute(stmt)).scalar_one_or_none()

    if not setting:
        # Create default if not found
        setting = UserSetting(
            user_id=current_user.id,
            default_model=None,
            memory_model="openai/gpt-4o-mini",
            consolidation_model="openrouter/free",
            system_prompt="你是一个智能、真诚、有洞察力的个人智能助理。请根据用户提供的历史背景和长期记忆为用户提供高质量服务。",
            temperature=0.7,
            memory_enabled=True
        )
        db.add(setting)
        await db.commit()
        await db.refresh(setting)
    elif not setting.memory_model:
        setting.memory_model = "openai/gpt-4o-mini"
        await db.commit()
        await db.refresh(setting)

    if not setting.consolidation_model:
        setting.consolidation_model = "openrouter/free"
        await db.commit()
        await db.refresh(setting)

    # For users restricted to free models, ensure default_model falls back to system default (None) if not permitted
    can_all = has_full_model_access(current_user)
    if not can_all:
        try:
            if setting.default_model and not check_user_can_use_model(current_user, setting.default_model):
                setting.default_model = None
                await db.commit()
                await db.refresh(setting)
        except Exception:
            pass

        # A previously stored paid image model must not survive a downgrade to
        # trial mode, otherwise the chat endpoint would have to reject it.
        if setting.image_model and not image_gen_service.is_free_image_model(setting.image_model):
            setting.image_model = None
            await db.commit()
            await db.refresh(setting)

        if setting.video_model and not video_gen_service.is_free_video_model(setting.video_model):
            setting.video_model = None
            await db.commit()
            await db.refresh(setting)

        # Same rule for both audio directions: a paid speech model stored before
        # an account was downgraded must not survive it, or /speech/* would have
        # to reject it at request time.
        if setting.stt_model and not speech_service.is_free_audio_model(setting.stt_model):
            setting.stt_model = None
            await db.commit()
            await db.refresh(setting)

        if setting.tts_model and not speech_service.is_free_audio_model(setting.tts_model):
            setting.tts_model = None
            await db.commit()
            await db.refresh(setting)

    # Same contract as default_model: an unset image model always resolves to the
    # zero-cost default, so it is never null and never silently becomes a paid
    # model. Applies to every account, not just trial ones.
    if not setting.image_model:
        fallback_image = image_gen_service.default_image_model()
        if fallback_image:
            setting.image_model = fallback_image
            await db.commit()
            await db.refresh(setting)

    if not setting.video_model:
        fallback_video = video_gen_service.default_video_model()
        if fallback_video:
            setting.video_model = fallback_video
            await db.commit()
            await db.refresh(setting)

    # Unset speech models resolve to the configured default rather than staying
    # null, so the frontend never has to decide what an empty selection means and
    # /speech/* always has a concrete model to send.
    if not setting.stt_model:
        fallback_stt = speech_service.default_model_for(CAPABILITY_STT)
        if fallback_stt:
            setting.stt_model = fallback_stt
            await db.commit()
            await db.refresh(setting)

    if not setting.tts_model:
        fallback_tts = speech_service.default_model_for(CAPABILITY_TTS)
        if fallback_tts:
            setting.tts_model = fallback_tts
            await db.commit()
            await db.refresh(setting)

    return setting


@router.patch("", response_model=UserSettingResponse)
async def update_user_settings(
    update_data: UserSettingUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(UserSetting).where(UserSetting.user_id == current_user.id)
    setting = (await db.execute(stmt)).scalar_one_or_none()

    if not setting:
        setting = UserSetting(user_id=current_user.id)
        db.add(setting)

    if update_data.default_model is not None:
        chosen = update_data.default_model.strip()
        if chosen and not check_user_can_use_model(current_user, chosen):
            raise ApiError(status.HTTP_403_FORBIDDEN, "TRIAL_DEFAULT_MODEL_FORBIDDEN")
        setting.default_model = chosen or None
    if update_data.memory_model is not None:
        if getattr(current_user, "is_superuser", False):
            setting.memory_model = update_data.memory_model
    if update_data.consolidation_model is not None:
        if getattr(current_user, "is_superuser", False):
            setting.consolidation_model = update_data.consolidation_model
    if "image_model" in update_data.model_fields_set:
        await _validate_image_model(current_user, update_data.image_model)
        chosen = (update_data.image_model or "").strip()
        setting.image_model = chosen or image_gen_service.default_image_model()
    if "video_model" in update_data.model_fields_set:
        await _validate_video_model(current_user, update_data.video_model)
        chosen_video = (update_data.video_model or "").strip()
        setting.video_model = chosen_video or video_gen_service.default_video_model()
    if "stt_model" in update_data.model_fields_set:
        await _validate_audio_model(current_user, update_data.stt_model, CAPABILITY_STT)
        chosen_stt = (update_data.stt_model or "").strip()
        setting.stt_model = chosen_stt or speech_service.default_model_for(CAPABILITY_STT)
    if "tts_model" in update_data.model_fields_set:
        await _validate_audio_model(current_user, update_data.tts_model, CAPABILITY_TTS)
        chosen_tts = (update_data.tts_model or "").strip()
        setting.tts_model = chosen_tts or speech_service.default_model_for(CAPABILITY_TTS)
    if update_data.system_prompt is not None:
        setting.system_prompt = update_data.system_prompt
    if update_data.custom_instructions_about_user is not None:
        setting.custom_instructions_about_user = update_data.custom_instructions_about_user
    if update_data.custom_instructions_response_style is not None:
        setting.custom_instructions_response_style = update_data.custom_instructions_response_style
    if update_data.temperature is not None:
        setting.temperature = update_data.temperature
    if update_data.memory_enabled is not None:
        setting.memory_enabled = update_data.memory_enabled
    if update_data.web_search_mode is not None:
        mode = update_data.web_search_mode.strip().lower()
        if mode not in ("auto", "on", "off"):
            raise ApiError(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_WEB_SEARCH_MODE",
                value=update_data.web_search_mode,
            )
        setting.web_search_mode = mode

    setting.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(setting)

    return setting

