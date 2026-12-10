import asyncio
import json
from datetime import datetime, timezone

import pytest

from backend.core import database, models
from backend.services import notifications as n


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    with database.session_scope() as s:
        yield s
    database.reset_engine()


class Clock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_defaults_on_and_unknown_off(session):
    assert all(n.is_enabled(session, e) for e in n.TOGGLES)
    assert not n.is_enabled(session, "todo_synced")


@pytest.mark.parametrize("event", list(n.TOGGLES))
def test_each_toggle_gates_only_its_event(session, event):
    broker = n.Broker()
    q = broker.subscribe()
    n.set_toggle(session, event, False)
    for other in n.TOGGLES:
        assert broker.publish(session, other, {}) is (other != event)
    assert q.qsize() == len(n.TOGGLES) - 1
    n.set_toggle(session, event, True)
    assert broker.publish(session, event, {})


def test_frame_format_and_stream(session):
    broker = n.Broker()

    async def run():
        gen = n.frames(broker)
        assert await gen.__anext__() == ": connected\n\n"
        broker.publish(session, "badge_unlocked", {"key": "first_blood"})
        frame = await gen.__anext__()
        await gen.aclose()
        return frame

    frame = asyncio.run(run())
    head, data, _ = frame.split("\n", 2)
    assert head == "event: badge_unlocked"
    body = json.loads(data[len("data: "):])
    assert body["key"] == "first_blood" and "ts" in body
    assert not broker._subs


def _task(ts):
    return {"type": "task_completed", "ts": ts, "payload": {"priority": "low"}, "id": 1}


EVENTS = [_task(utc(2026, 1, 1, 10)), _task(utc(2026, 1, 2, 10))]


def test_streak_at_risk_evening_dedupe_and_gating(session):
    broker = n.Broker()
    q = broker.subscribe()
    seen: set = set()
    # morning: not yet
    assert not n.check_streak_at_risk(session, broker, EVENTS, Clock(utc(2026, 1, 3, 9)), notified=seen)
    evening = Clock(utc(2026, 1, 3, 20))
    assert n.check_streak_at_risk(session, broker, EVENTS, evening, notified=seen)
    assert not n.check_streak_at_risk(session, broker, EVENTS, evening, notified=seen)
    payload = json.loads(q.get_nowait().split("data: ")[1])
    assert payload["current_streak"] == 2 and payload["date"] == "2026-01-03"
    # toggled off: nothing sent, not marked notified
    n.set_toggle(session, "streak_at_risk", False)
    assert not n.check_streak_at_risk(session, broker, EVENTS, Clock(utc(2026, 1, 3, 21)), notified=set())
    assert q.empty()


def test_not_at_risk_when_active_today(session):
    broker = n.Broker()
    ev = EVENTS + [_task(utc(2026, 1, 3, 8))]
    assert not n.check_streak_at_risk(session, broker, ev, Clock(utc(2026, 1, 3, 20)))
