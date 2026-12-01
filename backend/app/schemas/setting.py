from pydantic import BaseModel, ConfigDict, Field, field_validator
from datetime import datetime
from typing import Optional


class UserSettingUpdate(BaseModel):
    default_model: Optional[str] = Field(default=None, max_length=100)
    memory_model: Optional[str] = Field(default=None, max_length=100)
    consolidation_model: Optional[str] = Field(default=None, max_length=120)
    image_model: Optional[str] = Field(default=None, max_length=120)
    video_model: Optional[str] = Field(default=None, max_length=120)
    stt_model: Optional[str] = Field(default=None, max_length=120)
    tts_model: Optional[str] = Field(default=None, max_length=120)
    system_prompt: Optional[str] = Field(default=None, max_length=10000)
    custom_instructions_about_user: Optional[str] = Field(default=None, max_length=4000)
    custom_instructions_response_style: Optional[str] = Field(default=None, max_length=4000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    memory_enabled: Optional[bool] = None
    web_search_mode: Optional[str] = Field(default=None, max_length=10)


class UserSettingResponse(BaseModel):
    id: str
    user_id: str
    default_model: Optional[str] = None
    memory_model: Optional[str] = "openai/gpt-4o-mini"
    consolidation_model: Optional[str] = None

    @field_validator("default_model", "consolidation_model", mode="after")
    @classmethod
    def resolve_default_model(cls, v: Optional[str]) -> str:
        if not v:
            from app.core.config import settings
            return settings.DEFAULT_MODEL
        return v
    image_model: Optional[str] = None
    video_model: Optional[str] = None
    stt_model: Optional[str] = None
    tts_model: Optional[str] = None
    system_prompt: str
    custom_instructions_about_user: Optional[str] = ""
    custom_instructions_response_style: Optional[str] = ""
    temperature: float
    memory_enabled: bool
    web_search_mode: str = "auto"
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
