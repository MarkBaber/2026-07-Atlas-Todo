"""Local token ledger: record usage, rolling-window aggregation, remaining, reset ETA, burn rate.

Window math (architecture.md): a row counts iff ts > now - window (strict lower bound,
so a row exactly `window` old has already expired). reset_eta = oldest in-window ts + window.
Rows with ts in the future relative to `now` are ignored.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.config import Settings
from backend.core.models import TokenLedger


def _utc(ts: datetime) -> datetime:
    """Normalise to aware UTC (SQLite returns naive datetimes; treat naive as UTC)."""
    if ts.tzinfo is None:
        return ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


Row = tuple[datetime, int]  # (ts, total tokens)


def in_window(rows: Iterable[Row], now: datetime, window: timedelta) -> list[Row]:
    now = _utc(now)
    start = now - window
    return sorted(((_utc(t), n) for t, n in rows if start < _utc(t) <= now), key=lambda r: r[0])


def window_usage(rows: Iterable[Row], now: datetime, window: timedelta) -> int:
    return sum(n for _, n in in_window(rows, now, window))


def remaining(rows: Iterable[Row], now: datetime, window: timedelta, budget: int) -> int:
    return budget - window_usage(rows, now, window)


def reset_eta(rows: Iterable[Row], now: datetime, window: timedelta) -> Optional[datetime]:
    inw = in_window(rows, now, window)
    return inw[0][0] + window if inw else None


def burn_rate(rows: Iterable[Row], now: datetime, window: timedelta) -> float:
    """Tokens per hour, over the span from the oldest in-window row to now (capped at window)."""
    inw = in_window(rows, now, window)
    if not inw:
        return 0.0
    span = min(_utc(now) - inw[0][0], window).total_seconds() / 3600
    total = sum(n for _, n in inw)
    # Avoid blow-up for a single very recent row: use a minimum span of one minute.
    return total / max(span, 1 / 60)


def _window(settings: Optional[Settings]) -> tuple[timedelta, int]:
    s = settings or Settings()
    return timedelta(hours=s.TOKEN_WINDOW_HOURS), s.TOKEN_WINDOW_BUDGET


def record(
    session: Session,
    model: str,
    input_tokens: int,
    output_tokens: int,
    *,
    run_id: Optional[int] = None,
    source: str = "real",
    ts: Optional[datetime] = None,
) -> TokenLedger:
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("token counts must be non-negative")
    row = TokenLedger(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        run_id=run_id,
        source=source,
    )
    if ts is not None:
        row.ts = ts
    session.add(row)
    session.flush()
    return row


def _rows(session: Session, now: datetime, window: timedelta) -> list[Row]:
    start = _utc(now) - window
    q = select(TokenLedger.ts, TokenLedger.input_tokens, TokenLedger.output_tokens)
    return [
        (t, i + o) for t, i, o in session.execute(q) if _utc(t) > start
    ]


def aggregate(
    session: Session, now: Optional[datetime] = None, settings: Optional[Settings] = None
) -> int:
    window, _ = _window(settings)
    now = now or datetime.now(timezone.utc)
    return window_usage(_rows(session, now, window), now, window)


def status(
    session: Session, now: Optional[datetime] = None, settings: Optional[Settings] = None
) -> dict:
    """Shape of GET /api/tokens/status (contracts TokenStatus)."""
    window, budget = _window(settings)
    now = now or datetime.now(timezone.utc)
    rows = _rows(session, now, window)
    usage = window_usage(rows, now, window)
    return {
        "window_usage": usage,
        "budget": budget,
        "remaining": budget - usage,
        "reset_eta": reset_eta(rows, now, window),
        "burn_rate": burn_rate(rows, now, window),
    }


def check_window_reset(
    session: Session,
    state: dict,
    now: Optional[datetime] = None,
    settings: Optional[Settings] = None,
) -> bool:
    """Publish `token_window_reset` once the reset ETA seen on an earlier tick has passed.

    `state` is caller-owned ({"eta": datetime|None}); call periodically.
    """
    from backend.services import notifications

    now = now or datetime.now(timezone.utc)
    prev = state.get("eta")
    state["eta"] = status(session, now, settings)["reset_eta"]
    if prev is None or _utc(now) < _utc(prev):
        return False
    window, budget = _window(settings)
    return notifications.BROKER.publish(
        session,
        "token_window_reset",
        {"window_hours": int(window.total_seconds() // 3600), "budget": budget,
         "ts": _utc(now).isoformat()},
    )
