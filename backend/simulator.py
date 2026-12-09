import random
import threading
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import SessionLocal
from models import Conversation, ConversationEvent, utcnow

TOPICS = [
    "Account Inquiry",
    "Loan Application",
    "Card Support",
    "Mobile Banking",
    "Transfer Issue",
    "General FAQ",
    "KYC Verification",
]

AGENTS = [
    "Kyaw Zin",
    "Su Myat",
    "Htet Aung",
    "May Thu",
    "Nyi Nyi",
]


def _make_conv_id() -> str:
    return f"CONV-{uuid.uuid4().hex[:8].upper()}"


def _create_conversation(
    db: Session,
    started_at: datetime,
    is_ai_start: bool = True,
    handed_over: bool = False,
    resolved: bool = False,
) -> Conversation:
    """Create a logically consistent conversation and its lifecycle events."""
    conv_id = _make_conv_id()
    topic = random.choice(TOPICS)

    if is_ai_start and handed_over:
        channel_type = "handed_over"
        ai_participated = True
        human_participated = True
        agent_name = random.choice(AGENTS)
        status = "resolved" if resolved else "active_human"
        msg_count = random.randint(5, 14)
    elif is_ai_start:
        channel_type = "ai_only"
        ai_participated = True
        human_participated = False
        agent_name = None
        status = "resolved" if resolved else "active_ai"
        msg_count = random.randint(2, 8)
    else:
        channel_type = "human_only"
        ai_participated = False
        human_participated = True
        agent_name = random.choice(AGENTS)
        status = "resolved" if resolved else "active_human"
        msg_count = random.randint(3, 12)

    updated_at = started_at + timedelta(minutes=random.randint(2, 45))
    resolved_at = updated_at if resolved else None

    conv = Conversation(
        id=conv_id,
        started_at=started_at,
        updated_at=updated_at,
        resolved_at=resolved_at,
        channel_type=channel_type,
        ai_participated=ai_participated,
        human_participated=human_participated,
        handed_over=handed_over,
        status=status,
        topic=topic,
        message_count=msg_count,
        agent_name=agent_name,
    )
    db.add(conv)

    start_event_type = "created_ai" if is_ai_start else "created_human"
    start_details = (
        f"Started with AI Assistant ({topic})"
        if is_ai_start
        else f"Started directly with {agent_name} ({topic})"
    )
    db.add(
        ConversationEvent(
            conversation_id=conv_id,
            event_type=start_event_type,
            created_at=started_at,
            details=start_details,
        )
    )

    if handed_over:
        handover_time = started_at + timedelta(minutes=random.randint(1, 15))
        db.add(
            ConversationEvent(
                conversation_id=conv_id,
                event_type="handed_over",
                created_at=handover_time,
                details=f"Handed over from AI to {agent_name}",
            )
        )

    if resolved:
        db.add(
            ConversationEvent(
                conversation_id=conv_id,
                event_type="resolved",
                created_at=updated_at,
                details=f"Conversation resolved ({channel_type.replace('_', ' ')})",
            )
        )

    return conv


def seed_initial_data(db: Session, days: int = 30) -> int:
    """Seed realistic historical conversations if the database is empty."""
    existing_count = db.query(func.count(Conversation.id)).scalar() or 0
    if existing_count > 0:
        return 0

    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    created = 0

    for offset in range(days - 1, -1, -1):
        day_start = today - timedelta(days=offset)
        # Vary daily volume realistically; keep recent 7 days consistently active
        if offset > 7 and random.random() < 0.15:
            daily_count = 0
        elif offset <= 7:
            daily_count = random.randint(8, 18)
        else:
            daily_count = random.randint(2, 14)

        for _ in range(daily_count):
            max_hour = now.hour if offset == 0 else 23
            hour = random.randint(0, max(0, max_hour))
            minute = random.randint(0, 59)
            started_at = day_start + timedelta(hours=hour, minutes=minute)

            roll = random.random()
            if roll < 0.72:
                is_ai_start, handed_over = True, False
            elif roll < 0.88:
                is_ai_start, handed_over = True, True
            else:
                is_ai_start, handed_over = False, False

            # Older conversations are mostly resolved; today has more active ones
            resolved_prob = 0.92 if offset > 0 else 0.55
            resolved = random.random() < resolved_prob

            _create_conversation(
                db,
                started_at=started_at,
                is_ai_start=is_ai_start,
                handed_over=handed_over,
                resolved=resolved,
            )
            created += 1

    db.commit()
    return created


def simulate_step(db: Session) -> List[Dict[str, str]]:
    """
    Execute one realistic simulation tick:
    - Creates 1-2 new conversations (AI or Human)
    - Optionally hands over an active AI conversation to a human agent
    - Optionally resolves an active conversation
    - Increments message count on an active conversation
    """
    now = utcnow()
    actions: List[Dict[str, str]] = []

    # 1. Create 1 new conversation (80% AI start, 20% Human-only start)
    is_ai_start = random.random() < 0.80
    conv = _create_conversation(
        db,
        started_at=now,
        is_ai_start=is_ai_start,
        handed_over=False,
        resolved=False,
    )
    actions.append({"action": "created", "id": conv.id, "channel": conv.channel_type})

    # 2. Hand over an active AI conversation to a human (~45% chance per tick)
    if random.random() < 0.45:
        active_ai = (
            db.query(Conversation)
            .filter(Conversation.status == "active_ai")
            .order_by(Conversation.started_at.asc())
            .first()
        )
        if active_ai:
            agent = random.choice(AGENTS)
            active_ai.channel_type = "handed_over"
            active_ai.human_participated = True
            active_ai.handed_over = True
            active_ai.status = "active_human"
            active_ai.agent_name = agent
            active_ai.updated_at = now
            active_ai.message_count += random.randint(1, 3)

            db.add(
                ConversationEvent(
                    conversation_id=active_ai.id,
                    event_type="handed_over",
                    created_at=now,
                    details=f"Handed over from AI to {agent}",
                )
            )
            actions.append({"action": "handed_over", "id": active_ai.id, "agent": agent})

    # 3. Resolve an active conversation (~60% chance per tick)
    if random.random() < 0.60:
        active_conv = (
            db.query(Conversation)
            .filter(Conversation.status.in_(["active_ai", "active_human"]))
            .order_by(Conversation.updated_at.asc())
            .first()
        )
        if active_conv:
            active_conv.status = "resolved"
            active_conv.resolved_at = now
            active_conv.updated_at = now
            active_conv.message_count += 1

            db.add(
                ConversationEvent(
                    conversation_id=active_conv.id,
                    event_type="resolved",
                    created_at=now,
                    details=f"Conversation resolved ({active_conv.channel_type.replace('_', ' ')})",
                )
            )
            actions.append({"action": "resolved", "id": active_conv.id})

    # 4. Ongoing message activity on a random active conversation
    ongoing = (
        db.query(Conversation)
        .filter(Conversation.status.in_(["active_ai", "active_human"]))
        .first()
    )
    if ongoing:
        ongoing.message_count += random.randint(1, 2)
        ongoing.updated_at = now

    db.commit()
    return actions


class SimulationManager:
    """Manages the APScheduler background job for continuous DB simulation."""

    def __init__(self, interval_seconds: int = 5):
        self.interval_seconds = interval_seconds
        self.scheduler = BackgroundScheduler()
        self.running = False
        self.total_ticks = 0
        self.last_tick_at: Optional[datetime] = None
        self.last_actions: List[Dict[str, str]] = []
        self._lock = threading.Lock()

    def _job(self):
        with self._lock:
            db = SessionLocal()
            try:
                actions = simulate_step(db)
                self.total_ticks += 1
                self.last_tick_at = utcnow()
                self.last_actions = actions
            finally:
                db.close()

    def start(self):
        if not self.scheduler.running:
            self.scheduler.add_job(
                self._job,
                "interval",
                seconds=self.interval_seconds,
                id="conversation_simulator",
                replace_existing=True,
            )
            self.scheduler.start()
        else:
            self.scheduler.resume_job("conversation_simulator")
        self.running = True

    def pause(self):
        if self.scheduler.running:
            self.scheduler.pause_job("conversation_simulator")
        self.running = False

    def toggle(self) -> bool:
        if self.running:
            self.pause()
        else:
            self.start()
        return self.running

    def trigger_once(self) -> List[Dict[str, str]]:
        self._job()
        return self.last_actions

    def shutdown(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
        self.running = False

    def status(self) -> Dict:
        return {
            "running": self.running,
            "interval_seconds": self.interval_seconds,
            "total_ticks": self.total_ticks,
            "last_tick_at": self.last_tick_at.isoformat() + "Z" if self.last_tick_at else None,
            "last_actions": self.last_actions,
        }


simulator_manager = SimulationManager(interval_seconds=5)
