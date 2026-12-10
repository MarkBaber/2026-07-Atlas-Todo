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
    database.init_db()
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


# --- IN-06 wiring: producers publish through the broker, gated by toggles -----------

def _capture():
    q = n.BROKER.subscribe()
    return q


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    n.BROKER.unsubscribe(q)
    return out


def test_badge_publishes_only_after_commit_and_gated(session):
    from backend.services import gamification

    q = _capture()
    gamification.unlock_badge(session, "first_blood")
    assert q.empty()  # not committed yet
    session.commit()
    n.set_toggle(session, "badge_unlocked", False)
    gamification.unlock_badge(session, "decathlon")
    session.commit()
    frames_ = _drain(q)
    assert len(frames_) == 1 and frames_[0].startswith("event: badge_unlocked")
    assert '"key":"first_blood"' in frames_[0]


def test_badge_dropped_on_rollback(session):
    from backend.services import gamification

    q = _capture()
    gamification.unlock_badge(session, "first_blood")
    session.rollback()
    session.commit()
    assert _drain(q) == []


def _run_done(session, toggle):
    from backend.core.models import Project, Task
    from backend.services.run_orchestrator import RunOrchestrator
    from backend.sim.sim_claude_client import SimClaudeClient

    if not toggle:
        n.set_toggle(session, "run_completed", False)
    p = Project(name="p", slug="p")
    session.add(p)
    session.flush()
    t = Task(project_id=p.id, title="t")
    session.add(t)
    session.flush()
    orch = RunOrchestrator(SimClaudeClient())
    orch.submit(session, t.id)
    orch.process_next(session)
    session.commit()


@pytest.mark.parametrize("enabled", [True, False])
def test_run_finished_publishes_when_enabled(session, enabled):
    q = _capture()
    _run_done(session, enabled)
    got = [f for f in _drain(q) if f.startswith("event: run_completed")]
    assert len(got) == (1 if enabled else 0)
    if enabled:
        assert got[0].startswith("event: run_completed") and '"status":"done"' in got[0]


def test_window_reset_fires_after_eta_and_is_gated(session):
    from datetime import timedelta

    from backend.core.config import Settings
    from backend.services import token_tracker as tt

    st = Settings(TOKEN_WINDOW_HOURS=1, _env_file=None)
    t0 = utc(2026, 1, 1, 12)
    tt.record(session, "m", 1, 1, ts=t0.replace(tzinfo=None))
    state: dict = {}
    q = _capture()
    assert not tt.check_window_reset(session, state, t0, st)  # first tick only arms
    assert not tt.check_window_reset(session, state, t0 + timedelta(minutes=30), st)
    assert tt.check_window_reset(session, state, t0 + timedelta(hours=2), st)
    got = _drain(q)
    assert len(got) == 1 and '"window_hours":1' in got[0]
    tt.record(session, "m", 1, 1, ts=(t0 + timedelta(hours=3)).replace(tzinfo=None))
    n.set_toggle(session, "token_window_reset", False)
    tt.check_window_reset(session, state, t0 + timedelta(hours=3), st)
    assert not tt.check_window_reset(session, state, t0 + timedelta(hours=5), st)


def test_ticker_tick_runs(session):
    from backend.services import events_ticker

    events_ticker.tick(session, {}, set(), Clock(utc(2026, 1, 1, 20)))
