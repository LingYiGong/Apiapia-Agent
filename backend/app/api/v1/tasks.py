"""REST API for background scheduled tasks, run history, and proactive notifications."""

from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.core.database import get_db
from app.models.task import Notification, ScheduledTask, TaskRun
from app.models.user import User
from app.schemas.task import (
    NotificationListResponse,
    NotificationResponse,
    ScheduledTaskCreate,
    ScheduledTaskResponse,
    ScheduledTaskUpdate,
    TaskRunResponse,
)
from app.services.tasks import (
    compute_next_run_at,
    format_weekdays,
    parse_weekdays,
    task_scheduler,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _safe_json(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _mask_notify_target(raw: Optional[str]) -> Dict[str, Any]:
    data = _safe_json(raw, {})
    return data if isinstance(data, dict) else {}


def _serialize_task(task: ScheduledTask) -> ScheduledTaskResponse:
    return ScheduledTaskResponse(
        id=task.id,
        name=task.name,
        prompt=task.prompt,
        schedule_type=task.schedule_type,
        interval_minutes=task.interval_minutes,
        schedule_time=task.schedule_time,
        schedule_weekdays=parse_weekdays(task.schedule_weekdays),
        timezone=task.timezone,
        model=task.model,
        web_search_enabled=bool(task.web_search_enabled),
        browser_enabled=bool(task.browser_enabled),
        notify_channels=_safe_json(task.notify_channels, ["in_app"]),
        notify_target=_mask_notify_target(task.notify_target),
        notify_on_change_only=bool(task.notify_on_change_only),
        enabled=bool(task.enabled),
        status=task.status,
        next_run_at=task.next_run_at,
        last_run_at=task.last_run_at,
        last_run_status=task.last_run_status,
        last_result_preview=task.last_result_preview,
        run_count=int(task.run_count or 0),
        conversation_id=task.conversation_id,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _serialize_run(run: TaskRun) -> TaskRunResponse:
    return TaskRunResponse(
        id=run.id,
        task_id=run.task_id,
        trigger=run.trigger,
        status=run.status,
        model=run.model,
        output_text=run.output_text,
        error_message=run.error_message,
        tool_invocations=_safe_json(run.tool_invocations, []),
        search_results=_safe_json(run.search_results, []),
        generated_images=_safe_json(run.generated_images, []),
        notified_channels=_safe_json(run.notified_channels, []),
        notify_errors=_safe_json(run.notify_errors, {}),
        prompt_tokens=int(run.prompt_tokens or 0),
        completion_tokens=int(run.completion_tokens or 0),
        total_tokens=int(run.total_tokens or 0),
        duration_ms=int(run.duration_ms or 0),
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


# ── Notification endpoints (declared before /{task_id}) ──────────────────────


@router.get("/notifications", response_model=NotificationListResponse)
async def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    unread_stmt = select(func.count(Notification.id)).where(
        Notification.user_id == current_user.id,
        Notification.is_read.is_(False),
    )
    unread_count = int((await db.execute(unread_stmt)).scalar() or 0)

    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    return NotificationListResponse(
        unread_count=unread_count,
        items=[
            NotificationResponse(
                id=n.id,
                task_id=n.task_id,
                run_id=n.run_id,
                title=n.title,
                body=n.body,
                level=n.level,
                is_read=bool(n.is_read),
                created_at=n.created_at,
            )
            for n in rows
        ],
    )


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.commit()
    return {"ok": True}


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    notif = await db.get(Notification, notification_id)
    if not notif or notif.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    notif.is_read = True
    await db.commit()
    return {"ok": True}


@router.delete("/notifications/{notification_id}")
async def delete_notification(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    notif = await db.get(Notification, notification_id)
    if not notif or notif.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    await db.delete(notif)
    await db.commit()
    return {"ok": True}


# ── ScheduledTask CRUD & Execution endpoints ─────────────────────────────────


@router.get("", response_model=List[ScheduledTaskResponse])
async def list_tasks(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(ScheduledTask)
        .where(ScheduledTask.user_id == current_user.id)
        .order_by(ScheduledTask.created_at.desc())
    )
    tasks = (await db.execute(stmt)).scalars().all()
    return [_serialize_task(t) for t in tasks]


@router.post("", response_model=ScheduledTaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: ScheduledTaskCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    weekdays_str = format_weekdays(payload.schedule_weekdays)
    next_run = (
        compute_next_run_at(
            schedule_type=payload.schedule_type,
            interval_minutes=payload.interval_minutes,
            schedule_time=payload.schedule_time,
            schedule_weekdays=weekdays_str,
            tz_name=payload.timezone,
            run_at=payload.run_at,
        )
        if payload.enabled
        else None
    )

    channels = payload.notify_channels or ["in_app"]
    target_dict = payload.notify_target.model_dump(exclude_none=True) if payload.notify_target else {}

    task = ScheduledTask(
        user_id=current_user.id,
        name=payload.name.strip(),
        prompt=payload.prompt.strip(),
        schedule_type=payload.schedule_type,
        interval_minutes=payload.interval_minutes or 60,
        schedule_time=payload.schedule_time or "08:00",
        schedule_weekdays=weekdays_str,
        timezone=payload.timezone or "Asia/Shanghai",
        model=(payload.model or "").strip() or None,
        web_search_enabled=payload.web_search_enabled,
        browser_enabled=payload.browser_enabled,
        notify_channels=json.dumps(channels, ensure_ascii=False),
        notify_target=json.dumps(target_dict, ensure_ascii=False) if target_dict else None,
        notify_on_change_only=payload.notify_on_change_only,
        enabled=payload.enabled,
        status="idle" if payload.enabled else "paused",
        next_run_at=next_run,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return _serialize_task(task)


@router.patch("/{task_id}", response_model=ScheduledTaskResponse)
async def update_task(
    task_id: str,
    payload: ScheduledTaskUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await db.get(ScheduledTask, task_id)
    if not task or task.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    recompute_next = False
    if payload.name is not None:
        task.name = payload.name.strip()
    if payload.prompt is not None:
        task.prompt = payload.prompt.strip()
    if payload.schedule_type is not None:
        task.schedule_type = payload.schedule_type
        recompute_next = True
    if payload.interval_minutes is not None:
        task.interval_minutes = payload.interval_minutes
        recompute_next = True
    if payload.schedule_time is not None:
        task.schedule_time = payload.schedule_time
        recompute_next = True
    if payload.schedule_weekdays is not None:
        task.schedule_weekdays = format_weekdays(payload.schedule_weekdays)
        recompute_next = True
    if payload.timezone is not None:
        task.timezone = payload.timezone
        recompute_next = True
    if payload.model is not None:
        task.model = payload.model.strip() or None
    if payload.web_search_enabled is not None:
        task.web_search_enabled = payload.web_search_enabled
    if payload.browser_enabled is not None:
        task.browser_enabled = payload.browser_enabled
    if payload.notify_channels is not None:
        task.notify_channels = json.dumps(payload.notify_channels or ["in_app"], ensure_ascii=False)
    if payload.notify_target is not None:
        target_dict = payload.notify_target.model_dump(exclude_none=True)
        task.notify_target = json.dumps(target_dict, ensure_ascii=False) if target_dict else None
    if payload.notify_on_change_only is not None:
        task.notify_on_change_only = payload.notify_on_change_only
    if payload.enabled is not None:
        task.enabled = payload.enabled
        if not task.enabled:
            if task.status != "running":
                task.status = "paused"
            task.next_run_at = None
        else:
            if task.status != "running":
                task.status = "idle"
            recompute_next = True

    if recompute_next and task.enabled:
        task.next_run_at = compute_next_run_at(
            schedule_type=task.schedule_type,
            interval_minutes=task.interval_minutes,
            schedule_time=task.schedule_time,
            schedule_weekdays=task.schedule_weekdays,
            tz_name=task.timezone,
            run_at=payload.run_at,
        )

    task.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(task)
    return _serialize_task(task)


@router.delete("/{task_id}")
async def delete_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await db.get(ScheduledTask, task_id)
    if not task or task.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    await db.delete(task)
    await db.commit()
    return {"ok": True}


@router.post("/{task_id}/run")
async def run_task_now(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await db.get(ScheduledTask, task_id)
    if not task or task.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    started = task_scheduler.trigger_now(task.id, trigger="manual")
    if not started:
        return {"ok": False, "already_running": True}
    return {"ok": True, "already_running": False}


@router.get("/{task_id}/runs", response_model=List[TaskRunResponse])
async def list_task_runs(
    task_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await db.get(ScheduledTask, task_id)
    if not task or task.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    stmt = (
        select(TaskRun)
        .where(TaskRun.task_id == task_id, TaskRun.user_id == current_user.id)
        .order_by(TaskRun.started_at.desc())
        .limit(limit)
    )
    runs = (await db.execute(stmt)).scalars().all()
    return [_serialize_run(r) for r in runs]
