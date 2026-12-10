from datetime import datetime, timezone

from backend.services.gamification import streak_status


class SimClock:
    def __init__(self, now):
        self._now = now

    def now(self):
        return self._now


def task(ts):
    return {"type": "task_completed", "ts": ts, "payload": {"priority": "low"}, "id": 1}


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


EVENTS = [task(utc(2026, 1, 1, 10)), task(utc(2026, 1, 2, 10))]


def test_no_events():
    r = streak_status([], SimClock(utc(2026, 1, 3, 12)))
    assert r["state"] == "none" and not r["at_risk"] and r["current"] == 0


def test_safe_when_active_today():
    r = streak_status(EVENTS, SimClock(utc(2026, 1, 2, 23, 59, 59)))
    assert r["state"] == "safe" and r["current"] == 2 and r["seconds_left"] is None


def test_at_risk_next_day_before_midnight():
    r = streak_status(EVENTS, SimClock(utc(2026, 1, 3, 23, 59, 59)))
    assert r["at_risk"] and r["current"] == 2 and r["seconds_left"] == 1


def test_just_after_midnight_is_at_risk_from_new_day():
    r = streak_status(EVENTS, SimClock(utc(2026, 1, 3, 0, 0, 0)))
    assert r["at_risk"] and r["seconds_left"] == 86400


def test_broken_after_missed_day():
    r = streak_status(EVENTS, SimClock(utc(2026, 1, 4, 0, 0, 0)))
    assert r["state"] == "broken" and r["current"] == 0 and not r["at_risk"]


def test_timezone_midnight_boundary():
    # 2026-01-03 03:00 UTC is still Jan 2 in New York -> safe there, at risk in UTC.
    clock = SimClock(utc(2026, 1, 3, 3, 0))
    assert streak_status(EVENTS, clock, "UTC")["at_risk"]
    assert streak_status(EVENTS, clock, "America/New_York")["state"] == "safe"


def test_pure_and_order_independent():
    clock = SimClock(utc(2026, 1, 3, 12))
    assert streak_status(EVENTS, clock) == streak_status(list(reversed(EVENTS)), clock)
