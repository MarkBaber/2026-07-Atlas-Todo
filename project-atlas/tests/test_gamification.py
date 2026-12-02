from datetime import datetime, timedelta, timezone

import pytest

from backend.services.gamification import fold, level_for_xp

T0 = datetime(2026, 1, 1, 12, 0)


def ev(type_, ts=T0, **payload):
    return {"type": type_, "ts": ts, "payload": payload, "id": 0}


def task(prio="low", ts=T0):
    return ev("task_completed", ts, priority=prio)


def test_empty():
    r = fold([])
    assert r == {
        "xp": 0,
        "level": 0,
        "streaks": {"current": 0, "longest": 0, "last_active_date": None},
        "badges": [],
    }


def test_xp_rules():
    events = [
        task("low"),
        task("med"),
        task("high"),
        ev("claude_run", status="done"),
        ev("claude_run", status="failed"),
        ev("todo_synced", new_file=True),
        ev("todo_synced", new_file=False),
        ev("task_created"),
    ]
    assert fold(events)["xp"] == 10 + 20 + 40 + 5 + 5


def test_unknown_priority_defaults_low():
    assert fold([task("weird")])["xp"] == 10


@pytest.mark.parametrize(
    "xp,level", [(0, 0), (99, 0), (100, 1), (399, 1), (400, 2), (899, 2), (900, 3), (10000, 10)]
)
def test_level(xp, level):
    assert level_for_xp(xp) == level


def test_level_in_fold():
    assert fold([task("high")] * 3)["level"] == 1  # 120 xp


def test_deterministic_and_order_independent():
    events = [task("med", T0 + timedelta(days=i)) for i in range(5)]
    assert fold(events) == fold(list(reversed(events))) == fold(events)


def test_streak_consecutive_gap_and_longest():
    days = [0, 1, 2, 4, 5]
    r = fold([task(ts=T0 + timedelta(days=d)) for d in days])
    assert r["streaks"] == {"current": 2, "longest": 3, "last_active_date": "2026-01-06"}


def test_same_day_events_count_once():
    r = fold([task(ts=T0), task(ts=T0 + timedelta(hours=1))])
    assert r["streaks"]["current"] == 1


def test_non_qualifying_events_do_not_extend_streak():
    r = fold([task(ts=T0), ev("claude_run", T0 + timedelta(days=1), status="failed")])
    assert r["streaks"]["current"] == 1


def test_tz_day_boundary():
    # 23:30 UTC and 00:30 UTC next day: two UTC days, one day in UTC-5 ... check both.
    a = datetime(2026, 3, 1, 23, 30, tzinfo=timezone.utc)
    b = datetime(2026, 3, 2, 0, 30, tzinfo=timezone.utc)
    assert fold([task(ts=a), task(ts=b)], tz="UTC")["streaks"]["current"] == 2
    # New York (UTC-5): 18:30 and 19:30 on Mar 1 -> same local day.
    r = fold([task(ts=a), task(ts=b)], tz="America/New_York")
    assert r["streaks"]["current"] == 1
    assert r["streaks"]["last_active_date"] == "2026-03-01"


def test_tz_ahead_of_utc_shifts_day_forward():
    a = datetime(2026, 3, 1, 23, 30)  # naive == UTC
    r = fold([task(ts=a)], tz="Asia/Tokyo")  # 08:30 Mar 2
    assert r["streaks"]["last_active_date"] == "2026-03-02"


def test_dst_transition_keeps_consecutive_days():
    # US DST starts 2026-03-08. Local noon on 7, 8, 9 must be 3 consecutive days.
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    ts = [datetime(2026, 3, d, 23, 30, tzinfo=ny) for d in (7, 8, 9)]
    r = fold([task(ts=t) for t in ts], tz="America/New_York")
    assert r["streaks"]["longest"] == 3


def test_aware_and_naive_equivalent():
    aware = datetime(2026, 5, 5, 3, 0, tzinfo=timezone.utc)
    assert fold([task(ts=aware)]) == fold([task(ts=aware.replace(tzinfo=None))])


def test_attribute_style_events():
    class E:
        id = 1
        ts = T0
        type = "task_completed"
        payload = {"priority": "high"}

    assert fold([E()])["xp"] == 40


@pytest.mark.parametrize("n,badge", [(1, "first_blood"), (10, "decathlon"), (50, "half_century"), (200, "double_century")])
def test_task_count_badges(n, badge):
    assert badge in fold([task()] * n)["badges"]
    if n > 1:
        assert badge not in fold([task()] * (n - 1))["badges"]


def test_streak_badges():
    def run(n):
        return fold([task(ts=T0 + timedelta(days=i)) for i in range(n)])["badges"]

    assert "week_streak" not in run(6) and "week_streak" in run(7)
    assert "monk" not in run(29) and "monk" in run(30)


def test_streak_badge_persists_after_reset():
    events = [task(ts=T0 + timedelta(days=i)) for i in range(7)]
    events.append(task(ts=T0 + timedelta(days=20)))
    r = fold(events)
    assert r["streaks"]["current"] == 1 and "week_streak" in r["badges"]


def test_delegator_counts_only_done():
    done = [ev("claude_run", status="done")] * 10
    assert "delegator" in fold(done)["badges"]
    assert "delegator" not in fold(done[:9] + [ev("claude_run", status="failed")])["badges"]


def test_finisher_and_archivist():
    assert "finisher" in fold([ev("project_completed")])["badges"]
    assert "archivist" in fold([ev("todo_synced", new_file=False)])["badges"]
    assert fold([ev("task_created")])["badges"] == []
