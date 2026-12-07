from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

ScheduleType = Literal["interval", "daily", "weekly", "once"]
NotifyChannel = Literal["in_app", "email", "webhook", "telegram", "bark"]


class NotifyTargetConfig(BaseModel):
    email: Optional[str] = Field(default=None, max_length=255)
    webhook_url: Optional[str] = Field(default=None, max_length=1000)
    telegram_bot_token: Optional[str] = Field(default=None, max_length=255)
    telegram_chat_id: Optional[str] = Field(default=None, max_length=100)
    bark_url: Optional[str] = Field(default=None, max_length=1000)


class ScheduledTaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    prompt: str = Field(min_length=1, max_length=8000)
    schedule_type: ScheduleType = "daily"
    interval_minutes: Optional[int] = Field(default=60, ge=5, le=43200)
    schedule_time: Optional[str] = Field(default="08:00", max_length=8)
    schedule_weekdays: Optional[List[int]] = Field(default=None)
    run_at: Optional[datetime] = None  # Only used when schedule_type == 'once'
    timezone: str = Field(default="Asia/Shanghai", max_length=64)
    model: Optional[str] = Field(default=None, max_length=100)
    web_search_enabled: bool = True
    browser_enabled: bool = True
    notify_channels: List[NotifyChannel] = Field(default_factory=lambda: ["in_app"])
    notify_target: Optional[NotifyTargetConfig] = None
    notify_on_change_only: bool = False
    enabled: bool = True


class ScheduledTaskUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    prompt: Optional[str] = Field(default=None, min_length=1, max_length=8000)
    schedule_type: Optional[ScheduleType] = None
    interval_minutes: Optional[int] = Field(default=None, ge=5, le=43200)
    schedule_time: Optional[str] = Field(default=None, max_length=8)
    schedule_weekdays: Optional[List[int]] = None
    run_at: Optional[datetime] = None
    timezone: Optional[str] = Field(default=None, max_length=64)
    model: Optional[str] = Field(default=None, max_length=100)
    web_search_enabled: Optional[bool] = None
    browser_enabled: Optional[bool] = None
    notify_channels: Optional[List[NotifyChannel]] = None
    notify_target: Optional[NotifyTargetConfig] = None
    notify_on_change_only: Optional[bool] = None
    enabled: Optional[bool] = None


class ScheduledTaskResponse(BaseModel):
    id: str
    name: str
    prompt: str
    schedule_type: str
    interval_minutes: Optional[int] = None
    schedule_time: Optional[str] = None
    schedule_weekdays: List[int] = Field(default_factory=list)
    timezone: str
    model: Optional[str] = None
    web_search_enabled: bool
    browser_enabled: bool
    notify_channels: List[str] = Field(default_factory=list)
    notify_target: Dict[str, Any] = Field(default_factory=dict)
    notify_on_change_only: bool
    enabled: bool
    status: str
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    last_run_status: Optional[str] = None
    last_result_preview: Optional[str] = None
    run_count: int
    conversation_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class TaskRunResponse(BaseModel):
    id: str
    task_id: str
    trigger: str
    status: str
    model: Optional[str] = None
    output_text: Optional[str] = None
    error_message: Optional[str] = None
    tool_invocations: List[Dict[str, Any]] = Field(default_factory=list)
    search_results: List[Dict[str, Any]] = Field(default_factory=list)
    generated_images: List[Dict[str, Any]] = Field(default_factory=list)
    notified_channels: List[str] = Field(default_factory=list)
    notify_errors: Dict[str, str] = Field(default_factory=dict)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    duration_ms: int = 0
    started_at: datetime
    finished_at: Optional[datetime] = None


class NotificationResponse(BaseModel):
    id: str
    task_id: Optional[str] = None
    run_id: Optional[str] = None
    title: str
    body: str
    level: str
    is_read: bool
    created_at: datetime


class NotificationListResponse(BaseModel):
    unread_count: int
    items: List[NotificationResponse]
