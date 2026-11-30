import random
from datetime import datetime, timedelta, timezone

import pytest

from backend.core import database, models  # noqa: F401  (registers tables)
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.services import token_tracker as tt

NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
W = timedelta(hours=5)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'tk.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield
    database.reset_engine()


def test_boundary_exactly_window_old_is_excluded():
    rows = [(NOW - W, 100), (NOW - W + timedelta(microseconds=1), 7)]
    assert tt.window_usage(rows, NOW, W) == 7
    assert tt.reset_eta(rows, NOW, W) == NOW - W + timedelta(microseconds=1) + W


def test_boundary_row_at_now_included_future_excluded():
    rows = [(NOW, 5), (NOW + timedelta(seconds=1), 50)]
    assert tt.window_usage(rows, NOW, W) == 5


def test_empty_window():
    assert tt.window_usage([], NOW, W) == 0
    assert tt.reset_eta([], NOW, W) is None
    assert tt.burn_rate([], NOW, W) == 0.0
    assert tt.remaining([], NOW, W, 1000) == 1000


def test_burn_rate_tokens_per_hour():
    rows = [(NOW - timedelta(hours=2), 100), (NOW - timedelta(hours=1), 100)]
    assert tt.burn_rate(rows, NOW, W) == pytest.approx(100.0)


def test_naive_timestamps_treated_as_utc():
    rows = [(datetime(2026, 1, 1, 11), 3)]
    assert tt.window_usage(rows, NOW, W) == 3


def test_property_window_math():
    rng = random.Random(1234)
    for _ in range(300):
        rows = [
            (NOW + timedelta(seconds=rng.randint(-7 * 3600, 3600)), rng.randint(0, 1000))
            for _ in range(rng.randint(0, 15))
        ]
        # Plant rows on the exact boundaries.
        rows += [(NOW - W, 11), (NOW - W + timedelta(seconds=1), 13), (NOW, 17)]
        budget = rng.randint(0, 5000)
        expected = [(t, n) for t, n in rows if NOW - W < t <= NOW]
        usage = tt.window_usage(rows, NOW, W)
        assert usage == sum(n for _, n in expected)
        assert tt.remaining(rows, NOW, W, budget) == budget - usage
        eta = tt.reset_eta(rows, NOW, W)
        assert eta == min(t for t, _ in expected) + W
        assert eta > NOW
        assert tt.burn_rate(rows, NOW, W) >= 0
        # Sliding to the ETA drops the oldest row: usage never increases, and eta moves on.
        later = tt.window_usage(rows, eta, W)
        assert later <= usage + sum(n for t, n in rows if NOW < t <= eta)


def test_record_aggregate_status(db):
    with session_scope() as s:
        tt.record(s, "m", 10, 5, ts=NOW - timedelta(hours=6))  # expired
        tt.record(s, "m", 100, 50, ts=NOW - timedelta(hours=2), source="sim")
        tt.record(s, "m", 20, 30, ts=NOW - timedelta(hours=1))
    cfg = Settings(TOKEN_WINDOW_HOURS=5, TOKEN_WINDOW_BUDGET=1000)
    with session_scope() as s:
        assert tt.aggregate(s, NOW, cfg) == 200
        st = tt.status(s, NOW, cfg)
    assert st["window_usage"] == 200
    assert st["budget"] == 1000
    assert st["remaining"] == 800
    assert st["reset_eta"] == NOW - timedelta(hours=2) + W
    assert st["burn_rate"] == pytest.approx(100.0)


def test_record_rejects_negative(db):
    with session_scope() as s:
        with pytest.raises(ValueError):
            tt.record(s, "m", -1, 0)
