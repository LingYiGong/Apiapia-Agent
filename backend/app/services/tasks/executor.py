"""Persistent PostgreSQL-backed task scheduler and background agent execution engine."""

import asyncio
from datetime import datetime, timezone
import json
import logging
import time
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import select, update

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.conversation import Conversation, MediaAsset, Message
from app.models.setting import UserSetting
from app.models.task import ScheduledTask, TaskRun
from app.models.user import User
from app.services.agent import (
    AGENT_BROWSER_SYSTEM_HINT,
    AgentRunResult,
    ToolContext,
    build_agent_tool_registry,
    run_agent_loop,
)
from app.services.browser import browser_manager
from app.services.catalog import check_user_can_use_model
from app.services.context_manager import apply_prompt_cache_markers, normalize_messages_payload
from app.services.llm.factory import detect_provider, get_llm_provider
from app.services.llm.types import ToolsNotSupportedError
from app.services.prompt.temporal import get_current_temporal_context
from app.services.tasks.notifier import dispatch_notifications
from app.services.tasks.schedule import compute_next_run_at

logger = logging.getLogger("task_executor")


def _safe_json_loads(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _build_task_system_prompt(task: ScheduledTask) -> str:
    now_block = get_current_temporal_context().get("prompt_instruction", "")
    parts = [
        "你是 Apiapia 后台自主助理，正在后台无人值守地为用户执行一项定时/监控任务。",
        now_block,
        AGENT_BROWSER_SYSTEM_HINT,
        "【任务输出要求】\n"
        "1. 直接给出结构清晰、重点突出的中文 Markdown 报告（标题、要点、关键数据、来源链接）。\n"
        "2. 不要寒暄或反问用户，直接交付最终结果。",
    ]
    if task.notify_on_change_only and task.last_result_preview:
        parts.append(
            "【变化检测模式已开启】\n"
            "以下是你上一次执行该任务时的结果摘要：\n"
            f"---\n{task.last_result_preview[:1200]}\n---\n"
            "如果本次检查发现**没有实质性新变化**（例如价格、榜首、状态或最新动态与上次一致），"
            "请只在回复最开头输出 `[NO_CHANGE]` 并简述一句原因，系统将自动静默跳过打扰用户；"
            "如果有明显变化，则正常输出完整更新报告（不要包含 `[NO_CHANGE]`）。"
        )
    return "\n\n".join(parts)


async def execute_scheduled_task(task_id: str, trigger: str = "schedule") -> Optional[str]:
    """Execute one ScheduledTask end-to-end in the background and persist results + notifications."""
    started_monotonic = time.time()
    started_at = datetime.now(timezone.utc)
    run_id: Optional[str] = None
    agent_ctx: Optional[ToolContext] = None

    # 1. Load task + user + create running TaskRun record
    async with AsyncSessionLocal() as db:
        task = await db.get(ScheduledTask, task_id)
        if not task:
            logger.warning("Task %s not found; skipping execution.", task_id)
            return None

        user = await db.get(User, task.user_id)
        if not user or not user.is_active:
            logger.warning("Task %s owner missing/inactive; skipping.", task_id)
            return None

        settings_stmt = select(UserSetting).where(UserSetting.user_id == user.id)
        user_settings = (await db.execute(settings_stmt)).scalar_one_or_none()

        model_to_use = (
            (task.model or "").strip()
            or (user_settings.effective_default_model if user_settings else settings.DEFAULT_MODEL)
            or settings.DEFAULT_MODEL
        )
        try:
            check_user_can_use_model(user, model_to_use)
        except Exception:
            model_to_use = settings.DEFAULT_MODEL

        # Ensure a dedicated conversation exists for this task so screenshots work
        # and users can click "Continue in Chat" from any run report.
        conv_id = task.conversation_id
        if conv_id:
            conv = await db.get(Conversation, conv_id)
            if not conv or conv.is_deleted:
                conv_id = None
        if not conv_id:
            conv = Conversation(
                user_id=user.id,
                title=f"⏰ {task.name}"[:255],
                model=model_to_use,
                last_message_at=started_at,
            )
            db.add(conv)
            await db.flush()
            conv_id = conv.id
            task.conversation_id = conv_id

        task.status = "running"
        task_run = TaskRun(
            task_id=task.id,
            user_id=user.id,
            trigger=trigger,
            status="running",
            model=model_to_use,
            started_at=started_at,
        )
        db.add(task_run)
        await db.commit()
        run_id = task_run.id

        # Snapshot primitive fields needed outside this DB session
        task_snapshot = {
            "id": task.id,
            "name": task.name,
            "prompt": task.prompt,
            "schedule_type": task.schedule_type,
            "interval_minutes": task.interval_minutes,
            "schedule_time": task.schedule_time,
            "schedule_weekdays": task.schedule_weekdays,
            "timezone": task.timezone,
            "web_search_enabled": bool(task.web_search_enabled),
            "browser_enabled": bool(task.browser_enabled),
            "notify_channels": _safe_json_loads(task.notify_channels, ["in_app"]),
            "notify_target": _safe_json_loads(task.notify_target, {}),
            "notify_on_change_only": bool(task.notify_on_change_only),
            "system_prompt": _build_task_system_prompt(task),
        }
        user_id = user.id
        user_email = user.email

    # 2. Execute Agent Loop outside open DB transaction
    tool_invocations: List[Dict[str, Any]] = []
    search_results: List[Dict[str, Any]] = []
    generated_images: List[Dict[str, Any]] = []
    output_parts: List[str] = []
    error_message: Optional[str] = None
    run_status = "success"
    run_result = AgentRunResult()

    try:
        provider_name = detect_provider(model_to_use)
        provider = get_llm_provider(provider=provider_name, model=model_to_use)

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": task_snapshot["system_prompt"]},
            {"role": "user", "content": task_snapshot["prompt"]},
        ]
        messages = normalize_messages_payload(messages)
        messages = apply_prompt_cache_markers(messages, provider=provider_name)

        agent_ctx = ToolContext(
            user_id=user_id,
            conversation_id=conv_id,
            locale="zh-CN",
            web_search_mode="auto" if task_snapshot["web_search_enabled"] else "off",
            browser_enabled=task_snapshot["browser_enabled"] and browser_manager.is_enabled(),
            allow_task_management=False,
            keep_browser_alive=False,
            search_results=search_results,
            generated_images=generated_images,
        )
        registry = build_agent_tool_registry(agent_ctx)

        if registry.list_names():
            try:
                async for ev in run_agent_loop(
                    provider=provider,
                    messages=messages,
                    model=model_to_use,
                    registry=registry,
                    ctx=agent_ctx,
                    run_result=run_result,
                    temperature=0.4,
                    max_steps=settings.AGENT_MAX_STEPS,
                    max_total_seconds=240.0,
                ):
                    if ev.type == "text" and ev.text:
                        output_parts.append(ev.text)
                    elif ev.type == "tool_call":
                        tool_invocations.append({
                            "toolCallId": ev.tool_call_id,
                            "toolName": ev.tool_name,
                            "args": ev.args or {},
                            "state": "call",
                        })
                    elif ev.type == "tool_result":
                        for item in reversed(tool_invocations):
                            if item.get("toolCallId") == ev.tool_call_id:
                                item["state"] = "result"
                                item["result"] = ev.result
                                break
            except ToolsNotSupportedError:
                logger.info("Task %s model %s lacks tool support; falling back to plain completion.", task_id, model_to_use)
                reply = await provider.complete(messages=messages, model=model_to_use, temperature=0.4)
                output_parts.append(reply or "")
                run_result.absorb_provider_stats(provider)
        else:
            reply = await provider.complete(messages=messages, model=model_to_use, temperature=0.4)
            output_parts.append(reply or "")
            run_result.absorb_provider_stats(provider)

    except Exception as exc:
        run_status = "error"
        error_message = str(exc)
        logger.error("Background task %s execution failed: %s", task_id, exc, exc_info=True)
    finally:
        if agent_ctx is not None:
            try:
                await agent_ctx.aclose()
            except Exception:
                pass

    finished_at = datetime.now(timezone.utc)
    duration_ms = max(20, int((time.time() - started_monotonic) * 1000))
    output_text = "".join(output_parts).strip()
    is_no_change = bool(
        run_status == "success"
        and task_snapshot["notify_on_change_only"]
        and output_text.upper().startswith("[NO_CHANGE]")
    )

    # 3. Persist TaskRun, update ScheduledTask, append to Conversation, and dispatch notifications
    async with AsyncSessionLocal() as db:
        task = await db.get(ScheduledTask, task_id)
        task_run = await db.get(TaskRun, run_id)
        if not task or not task_run:
            return run_id

        # Save result into the task's dedicated conversation (enables media ownership & chat follow-up)
        if conv_id and (output_text or error_message):
            conv = await db.get(Conversation, conv_id)
            if conv:
                conv.updated_at = finished_at
                conv.last_message_at = finished_at
                prompt_msg = Message(
                    conversation_id=conv_id,
                    role="user",
                    content=f"[定时任务自动触发 · {trigger}] {task_snapshot['prompt']}",
                    created_at=started_at,
                )
                db.add(prompt_msg)
                await db.flush()

                asst_msg = Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=output_text if run_status == "success" else f"❌ 后台任务执行失败：{error_message}",
                    model=run_result.last_model or model_to_use,
                    parent_id=prompt_msg.id,
                    token_usage=run_result.total_tokens,
                    prompt_tokens=run_result.prompt_tokens,
                    completion_tokens=run_result.completion_tokens,
                    duration_ms=duration_ms,
                    finish_reason="stop" if run_status == "success" else "error",
                    search_results=json.dumps(search_results, ensure_ascii=False) if search_results else None,
                    tool_invocations=json.dumps(tool_invocations, ensure_ascii=False) if tool_invocations else None,
                    generated_images=json.dumps(generated_images, ensure_ascii=False) if generated_images else None,
                    created_at=finished_at,
                )
                db.add(asst_msg)
                await db.flush()

                for img in generated_images:
                    img_id = img.get("id") if isinstance(img, dict) else None
                    if img_id:
                        db.add(
                            MediaAsset(
                                id=img_id,
                                user_id=user_id,
                                conversation_id=conv_id,
                                message_id=asst_msg.id,
                                kind="image",
                            )
                        )

        # Dispatch notifications unless monitor mode detected no change
        notified_channels: List[str] = []
        notify_errors: Dict[str, str] = {}
        if not is_no_change:
            notif_title = (
                f"任务完成：{task_snapshot['name']}"
                if run_status == "success"
                else f"任务失败：{task_snapshot['name']}"
            )
            notif_body = output_text if run_status == "success" else f"执行出错：{error_message}"
            notified_channels, notify_errors = await dispatch_notifications(
                db=db,
                user_id=user_id,
                user_email=user_email,
                task_id=task.id,
                run_id=task_run.id,
                title=notif_title,
                body=notif_body,
                level="success" if run_status == "success" else "error",
                channels=task_snapshot["notify_channels"],
                target_config=task_snapshot["notify_target"],
            )

        task_run.status = run_status
        task_run.model = run_result.last_model or model_to_use
        task_run.output_text = output_text or None
        task_run.error_message = error_message
        task_run.tool_invocations = json.dumps(tool_invocations, ensure_ascii=False) if tool_invocations else None
        task_run.search_results = json.dumps(search_results, ensure_ascii=False) if search_results else None
        task_run.generated_images = json.dumps(generated_images, ensure_ascii=False) if generated_images else None
        task_run.notified_channels = json.dumps(notified_channels, ensure_ascii=False)
        task_run.notify_errors = json.dumps(notify_errors, ensure_ascii=False) if notify_errors else None
        task_run.prompt_tokens = run_result.prompt_tokens
        task_run.completion_tokens = run_result.completion_tokens
        task_run.total_tokens = run_result.total_tokens
        task_run.duration_ms = duration_ms
        task_run.finished_at = finished_at

        task.last_run_at = finished_at
        task.last_run_status = "skipped" if is_no_change else run_status
        task.run_count = int(task.run_count or 0) + 1
        if run_status == "success" and output_text and not is_no_change:
            task.last_result_preview = output_text[:600]
        elif run_status == "error" and error_message:
            task.last_result_preview = f"错误：{error_message[:400]}"

        # Schedule next occurrence
        if task.schedule_type == "once" and trigger == "schedule":
            task.enabled = False
            task.status = "completed" if run_status == "success" else "error"
            task.next_run_at = None
        else:
            if task.enabled:
                task.status = "idle" if run_status == "success" else "error"
                if trigger == "schedule" or task.next_run_at is None or task.next_run_at <= finished_at:
                    task.next_run_at = compute_next_run_at(
                        schedule_type=task.schedule_type,
                        interval_minutes=task.interval_minutes,
                        schedule_time=task.schedule_time,
                        schedule_weekdays=task.schedule_weekdays,
                        tz_name=task.timezone,
                        after=finished_at,
                    )
            else:
                task.status = "paused"

        await db.commit()

    logger.info(
        "Task %s run %s finished (status=%s, duration=%dms, notified=%s)",
        task_id, run_id, run_status, duration_ms, notified_channels,
    )
    return run_id


class TaskScheduler:
    """In-process persistent scheduler backed by PostgreSQL scheduled_tasks."""

    def __init__(self) -> None:
        self._loop_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self._active_tasks: Set[asyncio.Task] = set()
        self._running_task_ids: Set[str] = set()
        self._semaphore: Optional[asyncio.Semaphore] = None

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            limit = max(1, int(getattr(settings, "TASK_MAX_CONCURRENT_RUNS", 2)))
            self._semaphore = asyncio.Semaphore(limit)
        return self._semaphore

    @property
    def is_running(self) -> bool:
        return self._loop_task is not None and not self._loop_task.done()

    async def start(self) -> None:
        if not getattr(settings, "TASK_SCHEDULER_ENABLED", True):
            logger.info("Background task scheduler disabled by configuration.")
            return
        if self.is_running:
            return

        # Recover any tasks stranded in 'running' state after a previous server restart
        try:
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(ScheduledTask)
                    .where(ScheduledTask.status == "running")
                    .values(status="idle")
                )
                await db.commit()
        except Exception as e:
            logger.warning("Failed to recover stranded running tasks on startup: %s", e)

        self._stop_event.clear()
        self._loop_task = asyncio.create_task(self._poll_loop(), name="apiapia-task-scheduler")
        logger.info("Background task scheduler started (poll=%ss).", settings.TASK_SCHEDULER_POLL_SECONDS)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._loop_task and not self._loop_task.done():
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
        self._loop_task = None

        if self._active_tasks:
            pending = list(self._active_tasks)
            done, still = await asyncio.wait(pending, timeout=10.0)
            for t in still:
                t.cancel()
        logger.info("Background task scheduler stopped.")

    def trigger_now(self, task_id: str, trigger: str = "manual") -> bool:
        """Launch a task immediately in the background; returns False if already running."""
        if task_id in self._running_task_ids:
            return False
        self._spawn(task_id, trigger=trigger)
        return True

    def _spawn(self, task_id: str, trigger: str) -> None:
        self._running_task_ids.add(task_id)

        async def _runner() -> None:
            sem = self._get_semaphore()
            try:
                async with sem:
                    await execute_scheduled_task(task_id, trigger=trigger)
            finally:
                self._running_task_ids.discard(task_id)

        t = asyncio.create_task(_runner(), name=f"task-run-{task_id[:8]}")
        self._active_tasks.add(t)
        t.add_done_callback(self._active_tasks.discard)

    async def _poll_once(self) -> int:
        now = datetime.now(timezone.utc)
        due_ids: List[str] = []
        async with AsyncSessionLocal() as db:
            stmt = (
                select(ScheduledTask)
                .where(
                    ScheduledTask.enabled.is_(True),
                    ScheduledTask.status != "running",
                    ScheduledTask.next_run_at.is_not(None),
                    ScheduledTask.next_run_at <= now,
                )
                .order_by(ScheduledTask.next_run_at.asc())
                .limit(5)
                .with_for_update(skip_locked=True)
            )
            rows = (await db.execute(stmt)).scalars().all()
            for task in rows:
                if task.id in self._running_task_ids:
                    continue
                task.status = "running"
                due_ids.append(task.id)
            if due_ids:
                await db.commit()

        for tid in due_ids:
            self._spawn(tid, trigger="schedule")
        return len(due_ids)

    async def _poll_loop(self) -> None:
        poll_interval = max(5, int(getattr(settings, "TASK_SCHEDULER_POLL_SECONDS", 20)))
        while not self._stop_event.is_set():
            try:
                await self._poll_once()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Task scheduler poll error: %s", e)

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=poll_interval)
            except asyncio.TimeoutError:
                continue


#: Process-wide singleton scheduler.
task_scheduler = TaskScheduler()
