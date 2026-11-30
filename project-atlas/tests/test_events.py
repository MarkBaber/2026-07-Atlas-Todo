from datetime import datetime, timedelta, timezone

import pytest

from backend.core import database, events
from backend.core.database import init_db, session_scope


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'ev.db'}")
    database.reset_engine()
    init_db()
    yield
    database.reset_engine()


T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_emit_and_query_by_type(db):
    with session_scope() as s:
        e = events.emit(s, "task_created", "task", 1, {"a": 1}, ts=T0)
        events.emit(s, "claude_run", "task", 1, ts=T0)
        assert e.id == 1
    with session_scope() as s:
        got = events.query(s, "task_created")
        assert [(g.type, g.payload) for g in got] == [("task_created", {"a": 1})]
        assert len(events.query(s)) == 2


def test_query_since_inclusive(db):
    with session_scope() as s:
        for i in range(3):
            events.emit(s, "t", "task", 1, ts=T0 + timedelta(days=i))
    with session_scope() as s:
        got = events.query(s, "t", since=T0 + timedelta(days=1))
        assert [g.ts.day for g in got] == [2, 3]


def test_ordering_by_ts_then_id(db):
    with session_scope() as s:
        events.emit(s, "t", "task", 3, ts=T0 + timedelta(days=2))
        events.emit(s, "t", "task", 1, ts=T0)
        events.emit(s, "t", "task", 2, ts=T0)
    with session_scope() as s:
        assert [g.subject_id for g in events.query(s, "t")] == [1, 2, 3]


def test_no_update_or_delete_api():
    public = {n for n in dir(events) if not n.startswith("_")}
    assert not {n for n in public if n.startswith(("update", "delete", "remove"))}
