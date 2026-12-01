import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Integer, Boolean, Index
from sqlalchemy.orm import relationship
from app.core.database import Base


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("idx_conversations_user_active", "user_id", "is_deleted", "updated_at"),
        Index("idx_conversations_user_pin", "user_id", "is_deleted", "is_pinned", "pin_order"),
        Index("idx_conversations_user_last_msg", "user_id", "is_deleted", "last_message_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False, default="新建对话")
    model = Column(String(100), nullable=False, default="gpt-4o-mini")
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    is_pinned = Column(Boolean, default=False, nullable=False, index=True)
    pin_order = Column(Integer, default=0, nullable=False)
    last_message_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("idx_messages_conv_created", "conversation_id", "created_at"),
        Index("idx_messages_role_created", "role", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()), index=True)
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # system, user, assistant, tool
    content = Column(Text, nullable=False)
    model = Column(String(100), nullable=True)
    token_usage = Column(Integer, nullable=True, default=0)
    prompt_tokens = Column(Integer, nullable=True, default=0)
    completion_tokens = Column(Integer, nullable=True, default=0)
    duration_ms = Column(Integer, nullable=True, default=0)
    search_results = Column(Text, nullable=True)
    # JSON array of {url, prompt, provider, model}; url may be a base64 data URI
    # so that generated art survives conversation reloads.
    generated_images = Column(Text, nullable=True)
    # JSON array of {id, path, ext, bytes, prompt, provider, model} for generated videos.
    generated_videos = Column(Text, nullable=True)
    # JSON array of {id, path, ext, bytes, name} for uploaded attachments.
    user_attachments = Column(Text, nullable=True)
    # JSON array of tool invocations, so the tool-call cards survive a reload.
    tool_invocations = Column(Text, nullable=True)
    # JSON array of memory strings extracted/updated during this turn.
    memory_updated = Column(Text, nullable=True)
    # Time to first token in ms; kept separately from duration_ms so the UI can
    # show how long the model "thought" before answering.
    thinking_duration_ms = Column(Integer, nullable=True, default=0)
    # Why the reply ended: 'stop' | 'abort' (user stopped) | 'error'
    finish_reason = Column(String(20), nullable=True, default="stop")
    # The query that was actually sent to the web search provider
    search_query = Column(String(255), nullable=True)
    parent_id = Column(String(36), ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    # Relationships
    conversation = relationship("Conversation", back_populates="messages")


class MediaAsset(Base):
    """Direct index for uploaded/generated media files to avoid full-table message scans."""

    __tablename__ = "media_assets"
    __table_args__ = (
        Index("idx_media_assets_user_conv", "user_id", "conversation_id"),
    )

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=True, index=True)
    message_id = Column(String(36), ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, index=True)
    kind = Column(String(16), nullable=False, default="image")  # image | video
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
