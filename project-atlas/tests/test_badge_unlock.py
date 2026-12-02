from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from backend.core import database, events, models
from backend.core.database import session_scope
from backend.services.gamification import unlock_badge

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'gm.db'}")
    database.reset_engine()
    database.init_db()
    models.Base.metadata.create_all(database.get_engine())
    yield
    database.reset_engine()


def _count(s):
    return s.scalar(select(func.count()).select_from(models.Achievement))


def test_unlock_inserts_and_emits(db):
    with session_scope() as s:
        a = unlock_badge(s, "first_blood", ts=T0)
        assert a is not None and a.key == "first_blood"
    with session_scope() as s:
        evs = events.query(s, "badge_unlocked")
        assert len(evs) == 1
        assert evs[0].payload["key"] == "first_blood"
        assert evs[0].payload["achievement_id"] == a.id


def test_replaying_unlocks_twice_is_idempotent(db):
    keys = ["first_blood", "decathlon", "first_blood"]
    for _ in range(2):
        with session_scope() as s:
            for k in keys:
                unlock_badge(s, k, ts=T0)
    with session_scope() as s:
        assert _count(s) == 2
        assert [e.payload["key"] for e in events.query(s, "badge_unlocked")] == [
            "first_blood",
            "decathlon",
        ]


def test_second_unlock_returns_none(db):
    with session_scope() as s:
        assert unlock_badge(s, "monk", ts=T0) is not None
        assert unlock_badge(s, "monk", ts=T0) is None
