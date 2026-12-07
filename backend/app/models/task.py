import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class ScheduledTask(Base):
    """Persistent user-configured background or recurring agent task."""

    __tablename__ = "scheduled_tasks"
    __table_args__ = (
        Index("idx_scheduled_tasks_user_enabled", "user_id", "enabled", "next_run_at"),
        Index("idx_scheduled_tasks_due", "enabled", "status", "next_run_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    prompt = Column(Text, nullable=False)

    # 'interval' | 'daily' | 'weekly' | 'once'
    schedule_type = Column(String(20), nullable=False, default="daily")
    interval_minutes = Column(Integer, nullable=True, default=60)
    schedule_time = Column(String(8), nullable=True, default="08:00")  # HH:MM
    schedule_weekdays = Column(String(32), nullable=True, default="1,2,3,4,5")  # 1=Mon..7=Sun
    timezone = Column(String(64), nullable=False, default="Asia/Shanghai")

    model = Column(String(100), nullable=True)
    web_search_enabled = Column(Boolean, nullable=False, default=True)
    browser_enabled = Column(Boolean, nullable=False, default=True)

    # JSON array of channels: ["in_app", "email", "webhook", "telegram", "bark"]
    notify_channels = Column(Text, nullable=False, default='["in_app"]')
    # JSON dict of optional per-task channel settings:
    # {"email": "...", "webhook_url": "...", "telegram_bot_token": "...", "telegram_chat_id": "...", "bark_url": "..."}
    notify_target = Column(Text, nullable=True)
    notify_on_change_only = Column(Boolean, nullable=False, default=False)

    enabled = Column(Boolean, nullable=False, default=True, index=True)
    # 'idle' | 'running' | 'paused' | 'completed' | 'error'
    status = Column(String(20), nullable=False, default="idle")
    next_run_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    last_run_status = Column(String(20), nullable=True)
    last_result_preview = Column(Text, nullable=True)
    run_count = Column(Integer, nullable=False, default=0)

    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    runs = relationship(
        "TaskRun",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskRun.started_at.desc()",
    )


class TaskRun(Base):
    """Execution record for one invocation of a ScheduledTask."""

    __tablename__ = "task_runs"
    __table_args__ = (
        Index("idx_task_runs_task_started", "task_id", "started_at"),
        Index("idx_task_runs_user_started", "user_id", "started_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    task_id = Column(String(36), ForeignKey("scheduled_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trigger = Column(String(20), nullable=False, default="schedule")  # 'schedule' | 'manual' | 'chat'
    status = Column(String(20), nullable=False, default="running")  # 'running' | 'success' | 'error'
    model = Column(String(100), nullable=True)

    output_text = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    tool_invocations = Column(Text, nullable=True)
    search_results = Column(Text, nullable=True)
    generated_images = Column(Text, nullable=True)

    notified_channels = Column(Text, nullable=True)
    notify_errors = Column(Text, nullable=True)

    prompt_tokens = Column(Integer, nullable=False, default=0)
    completion_tokens = Column(Integer, nullable=False, default=0)
    total_tokens = Column(Integer, nullable=False, default=0)
    duration_ms = Column(Integer, nullable=False, default=0)

    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    task = relationship("ScheduledTask", back_populates="runs")


class Notification(Base):
    """In-app proactive notification produced by background task runs."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("idx_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(String(36), ForeignKey("scheduled_tasks.id", ondelete="SET NULL"), nullable=True, index=True)
    run_id = Column(String(36), ForeignKey("task_runs.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)
    level = Column(String(20), nullable=False, default="info")  # 'info' | 'success' | 'warning' | 'error'
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
