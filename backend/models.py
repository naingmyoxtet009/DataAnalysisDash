from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from database import Base


def utcnow() -> datetime:
    """Return naive UTC datetime for consistent database storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Conversation(Base):
    """Represents a single unique customer/employee conversation."""

    __tablename__ = "conversations"

    id = Column(String(32), primary_key=True, index=True)
    started_at = Column(DateTime, nullable=False, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow)
    resolved_at = Column(DateTime, nullable=True)

    # Logical classification: 'ai_only', 'human_only', or 'handed_over'
    channel_type = Column(String(20), nullable=False, index=True)
    ai_participated = Column(Boolean, nullable=False, default=True)
    human_participated = Column(Boolean, nullable=False, default=False)
    handed_over = Column(Boolean, nullable=False, default=False)

    # Lifecycle status: 'active_ai', 'waiting_human', 'active_human', 'resolved'
    status = Column(String(20), nullable=False, index=True)
    topic = Column(String(64), nullable=False)
    message_count = Column(Integer, nullable=False, default=1)
    agent_name = Column(String(64), nullable=True)

    events = relationship(
        "ConversationEvent",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ConversationEvent.created_at.desc()",
    )


class ConversationEvent(Base):
    """Audit log of lifecycle transitions for live activity feed."""

    __tablename__ = "conversation_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(
        String(32),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type = Column(String(32), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    details = Column(String(255), nullable=False)

    conversation = relationship("Conversation", back_populates="events")
