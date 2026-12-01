"""Simulated token usage generator for UI/dev without live API spend.

Emits ledger rows with source="sim". Toggleable via `enabled` (defaults to the
SIM_MODE setting); when disabled, nothing is written.
"""
from __future__ import annotations

import random
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.core.config import Settings
from backend.core.models import TokenLedger
from backend.services import token_tracker


def emit(
    session: Session,
    count: int = 1,
    *,
    enabled: Optional[bool] = None,
    settings: Optional[Settings] = None,
    seed: Optional[int] = None,
    ts: Optional[datetime] = None,
    model: Optional[str] = None,
) -> list[TokenLedger]:
    """Record `count` simulated usage rows; return [] and touch nothing if disabled."""
    if enabled is None:
        enabled = (settings or Settings()).SIM_MODE
    if not enabled or count <= 0:
        return []
    s = settings or Settings()
    rng = random.Random(seed)
    return [
        token_tracker.record(
            session,
            model or s.CLAUDE_MODEL,
            rng.randint(100, 5000),
            rng.randint(50, 2000),
            source="sim",
            ts=ts,
        )
        for _ in range(count)
    ]
