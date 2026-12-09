from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import app
from database import Base, get_db
from models import Conversation
from simulator import _create_conversation, seed_initial_data, simulate_step


def _make_test_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSessionLocal


def test_logical_consistency_of_summary_metrics():
    client, Session = _make_test_client()
    db = Session()
    try:
        day = datetime(2026, 12, 5, 10, 0, 0)
        # 2 AI-only, 1 handed-over (resolved), 1 human-only
        _create_conversation(db, started_at=day, is_ai_start=True, handed_over=False, resolved=True)
        _create_conversation(db, started_at=day, is_ai_start=True, handed_over=False, resolved=False)
        _create_conversation(db, started_at=day, is_ai_start=True, handed_over=True, resolved=True)
        _create_conversation(db, started_at=day, is_ai_start=False, handed_over=False, resolved=False)
        db.commit()
    finally:
        db.close()

    res = client.get("/api/analytics?from=2026-12-05&to=2026-12-05")
    assert res.status_code == 200
    data = res.json()
    s = data["summary"]

    assert s["unique_conversations"] == 4
    assert s["ai_only_conversations"] == 2
    assert s["handed_over_conversations"] == 1
    assert s["human_only_conversations"] == 1
    assert s["ai_conversations"] == 3  # 2 ai_only + 1 handed_over
    assert s["human_conversations"] == 2  # 1 human_only + 1 handed_over
    assert s["resolved_handoffs"] == 1
    assert s["resolved_conversations"] == 2

    # Invariant checks
    assert s["unique_conversations"] == (
        s["ai_only_conversations"] + s["human_only_conversations"] + s["handed_over_conversations"]
    )
    assert s["ai_conversations"] == s["ai_only_conversations"] + s["handed_over_conversations"]
    assert s["human_conversations"] == s["human_only_conversations"] + s["handed_over_conversations"]
    assert s["resolved_handoffs"] <= s["handed_over_conversations"]

    app.dependency_overrides.clear()


def test_date_range_filtering_and_daily_fill():
    client, Session = _make_test_client()
    db = Session()
    try:
        _create_conversation(db, started_at=datetime(2026, 12, 1, 9, 0, 0), is_ai_start=True)
        _create_conversation(db, started_at=datetime(2026, 12, 3, 14, 0, 0), is_ai_start=False)
        db.commit()
    finally:
        db.close()

    res = client.get("/api/analytics?from=2026-12-01&to=2026-12-03")
    assert res.status_code == 200
    daily = res.json()["daily"]
    assert len(daily) == 3
    assert daily[0] == {"date": "2026-12-01", "ai": 1, "human": 0, "unique": 1, "handed_over": 0}
    assert daily[1] == {"date": "2026-12-02", "ai": 0, "human": 0, "unique": 0, "handed_over": 0}
    assert daily[2] == {"date": "2026-12-03", "ai": 0, "human": 1, "unique": 1, "handed_over": 0}

    app.dependency_overrides.clear()


def test_simulator_step_preserves_invariants():
    _, Session = _make_test_client()
    db = Session()
    try:
        seed_initial_data(db, days=7)
        for _ in range(10):
            simulate_step(db)

        convs = db.query(Conversation).all()
        assert len(convs) > 0
        for c in convs:
            if c.channel_type == "ai_only":
                assert c.ai_participated is True and c.human_participated is False and c.handed_over is False
            elif c.channel_type == "human_only":
                assert c.ai_participated is False and c.human_participated is True and c.handed_over is False
            elif c.channel_type == "handed_over":
                assert c.ai_participated is True and c.human_participated is True and c.handed_over is True
    finally:
        db.close()
    app.dependency_overrides.clear()
