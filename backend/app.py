from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Integer, case, cast, func
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine, get_db
from models import Conversation, ConversationEvent, utcnow
from simulator import seed_initial_data, simulator_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db, days=30)
    finally:
        db.close()

    simulator_manager.start()
    yield
    simulator_manager.shutdown()


app = FastAPI(
    title="Yoma Conversation Analytics API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _parse_date_range(from_str: Optional[str], to_str: Optional[str]) -> tuple[date, date]:
    today = utcnow().date()
    default_from = today - timedelta(days=6)

    try:
        from_date = date.fromisoformat(from_str) if from_str else default_from
        to_date = date.fromisoformat(to_str) if to_str else today
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.") from exc

    if from_date > to_date:
        raise HTTPException(status_code=400, detail="'from' date must be on or before 'to' date.")

    return from_date, to_date


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/analytics")
def get_analytics(
    from_date_str: Optional[str] = Query(default=None, alias="from"),
    to_date_str: Optional[str] = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
):
    from_date, to_date = _parse_date_range(from_date_str, to_date_str)
    start_dt = datetime.combine(from_date, datetime.min.time())
    end_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time())

    # SQL aggregation for summary metrics
    summary_row = (
        db.query(
            func.count(Conversation.id).label("unique_conversations"),
            func.coalesce(func.sum(cast(Conversation.ai_participated, Integer)), 0).label("ai_conversations"),
            func.coalesce(func.sum(cast(Conversation.human_participated, Integer)), 0).label("human_conversations"),
            func.coalesce(
                func.sum(case((Conversation.channel_type == "ai_only", 1), else_=0)), 0
            ).label("ai_only_conversations"),
            func.coalesce(
                func.sum(case((Conversation.channel_type == "handed_over", 1), else_=0)), 0
            ).label("handed_over_conversations"),
            func.coalesce(
                func.sum(case((Conversation.channel_type == "human_only", 1), else_=0)), 0
            ).label("human_only_conversations"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Conversation.handed_over.is_(True)) & (Conversation.status == "resolved"),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("resolved_handoffs"),
            func.coalesce(
                func.sum(case((Conversation.status == "resolved", 1), else_=0)), 0
            ).label("resolved_conversations"),
        )
        .filter(Conversation.started_at >= start_dt, Conversation.started_at < end_dt)
        .one()
    )

    # SQL aggregation grouped by UTC date
    day_expr = func.date(Conversation.started_at)
    daily_rows = (
        db.query(
            day_expr.label("day"),
            func.coalesce(func.sum(cast(Conversation.ai_participated, Integer)), 0).label("ai"),
            func.coalesce(func.sum(cast(Conversation.human_participated, Integer)), 0).label("human"),
            func.count(Conversation.id).label("unique"),
            func.coalesce(
                func.sum(case((Conversation.channel_type == "handed_over", 1), else_=0)), 0
            ).label("handed_over"),
        )
        .filter(Conversation.started_at >= start_dt, Conversation.started_at < end_dt)
        .group_by(day_expr)
        .order_by(day_expr.asc())
        .all()
    )

    daily_map = {}
    for row in daily_rows:
        day_key = row.day.isoformat() if hasattr(row.day, "isoformat") else str(row.day)
        daily_map[day_key] = {
            "date": day_key,
            "ai": int(row.ai),
            "human": int(row.human),
            "unique": int(row.unique),
            "handed_over": int(row.handed_over),
        }

    # Fill full date range so missing days appear as 0 (matching Yoma chart gaps)
    daily = []
    cursor = from_date
    while cursor <= to_date:
        key = cursor.isoformat()
        daily.append(
            daily_map.get(
                key,
                {"date": key, "ai": 0, "human": 0, "unique": 0, "handed_over": 0},
            )
        )
        cursor += timedelta(days=1)

    return {
        "period": {
            "from": from_date.isoformat(),
            "to": to_date.isoformat(),
        },
        "summary": {
            "unique_conversations": int(summary_row.unique_conversations),
            "ai_conversations": int(summary_row.ai_conversations),
            "human_conversations": int(summary_row.human_conversations),
            "ai_only_conversations": int(summary_row.ai_only_conversations),
            "handed_over_conversations": int(summary_row.handed_over_conversations),
            "human_only_conversations": int(summary_row.human_only_conversations),
            "resolved_handoffs": int(summary_row.resolved_handoffs),
            "resolved_conversations": int(summary_row.resolved_conversations),
        },
        "daily": daily,
    }


@app.get("/api/conversations")
def get_recent_conversations(
    from_date_str: Optional[str] = Query(default=None, alias="from"),
    to_date_str: Optional[str] = Query(default=None, alias="to"),
    limit: int = Query(default=15, ge=1, le=100),
    db: Session = Depends(get_db),
):
    from_date, to_date = _parse_date_range(from_date_str, to_date_str)
    start_dt = datetime.combine(from_date, datetime.min.time())
    end_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time())

    rows = (
        db.query(Conversation)
        .filter(Conversation.started_at >= start_dt, Conversation.started_at < end_dt)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .all()
    )

    events = (
        db.query(ConversationEvent)
        .order_by(ConversationEvent.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "conversations": [
            {
                "id": c.id,
                "started_at": c.started_at.isoformat() + "Z",
                "updated_at": c.updated_at.isoformat() + "Z",
                "channel_type": c.channel_type,
                "status": c.status,
                "topic": c.topic,
                "message_count": c.message_count,
                "agent_name": c.agent_name,
            }
            for c in rows
        ],
        "recent_events": [
            {
                "id": e.id,
                "conversation_id": e.conversation_id,
                "event_type": e.event_type,
                "created_at": e.created_at.isoformat() + "Z",
                "details": e.details,
            }
            for e in events
        ],
    }


@app.get("/api/simulation/status")
def simulation_status():
    return simulator_manager.status()


@app.post("/api/simulation/toggle")
def simulation_toggle():
    running = simulator_manager.toggle()
    return {"running": running, **simulator_manager.status()}


@app.post("/api/simulation/step")
def simulation_step():
    actions = simulator_manager.trigger_once()
    return {"actions": actions, **simulator_manager.status()}
