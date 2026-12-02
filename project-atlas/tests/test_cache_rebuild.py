from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from backend.core import database, models
from backend.core.database import session_scope
from backend.services.gamification import rebuild_cache, refresh

T0 = datetime(2026, 1, 1, 12)  # naive UTC


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'gm.db'}")
    database.reset_engine()
    database.init_db()
    models.Base.metadata.create_all(database.get_engine())
    yield
    database.reset_engine()


def _stream():
    out = []
    for i in range(12):
        out.append(("task_completed", {"priority": ["low", "med", "high"][i % 3]}, T0 + timedelta(days=i)))
    out.append(("claude_run", {"status": "done"}, T0 + timedelta(days=12)))
    out.append(("todo_synced", {"new_file": True}, T0 + timedelta(days=12, hours=1)))
    return out


def _snapshot(s):
    r = s.get(models.XpState, 1)
    keys = sorted(s.scalars(select(models.Achievement.key)))
    return (r.total_xp, r.level, r.current_streak, r.longest_streak, r.last_active_date, keys)


def _run_incremental():
    """Live path: append each event, then refresh the cache."""
    snapshots = []
    for i, (t, p, ts) in enumerate(_stream()):
        with session_scope() as s:
            s.add(models.Event(ts=ts, type=t, subject_type="task", subject_id=i + 1, payload=p))
            s.flush()
            refresh(s)
            snapshots.append(_snapshot(s))
    return snapshots


def test_rebuild_equals_incremental_state(db):
    incremental = _run_incremental()[-1]
    assert incremental[0] > 0 and incremental[5]  # fixture really produced xp + badges
    with session_scope() as s:
        s.get(models.XpState, 1).total_xp = 999999  # corrupt the cache
        s.query(models.Achievement).delete()  # and lose the achievements
    with session_scope() as s:
        rebuild_cache(s)
    with session_scope() as s:
        assert _snapshot(s) == incremental


def test_rebuild_is_repeatable(db):
    incremental = _run_incremental()[-1]
    for _ in range(2):
        with session_scope() as s:
            rebuild_cache(s)
        with session_scope() as s:
            assert _snapshot(s) == incremental
