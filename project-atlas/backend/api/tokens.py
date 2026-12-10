# API router: /api/tokens — credit ledger, rolling-window usage, reset timer.
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Request, Response
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from backend.core.database import session_scope
from backend.core.models import TokenLedger
from backend.services import token_tracker

router = APIRouter(prefix="/api/tokens", tags=["tokens"])

# Estimated-label semantics: every figure is computed from this app's own local ledger,
# not from a provider balance, so clients must label it "estimated".
ESTIMATE_HEADER = "X-Atlas-Estimate"
ESTIMATE_NOTE = (
    "Local estimate computed from this app's own ledger over the rolling window; "
    "it is not a real provider balance. Clients must label it 'estimated'."
)


@router.get(
    "/status",
    summary="Rolling-window token budget status (local estimate)",
    description=ESTIMATE_NOTE,
)
def token_status(request: Request, response: Response) -> dict:
    response.headers[ESTIMATE_HEADER] = "true"
    with session_scope() as session:
        return token_tracker.status(session, settings=request.app.state.settings)


@router.get(
    "/ledger",
    summary="Token ledger rows",
    description=ESTIMATE_NOTE + " Rows are ordered oldest first; `since` is an inclusive lower bound.",
)
def token_ledger(response: Response, since: Optional[datetime] = None) -> list[dict]:
    response.headers[ESTIMATE_HEADER] = "true"
    with session_scope() as session:
        q = select(TokenLedger).order_by(TokenLedger.ts, TokenLedger.id)
        out = []
        for r in session.scalars(q):
            ts = token_tracker._utc(r.ts)
            if since is not None and ts < token_tracker._utc(since):
                continue
            out.append(
                {
                    "id": r.id,
                    "ts": ts.isoformat(),
                    "run_id": r.run_id,
                    "model": r.model,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "source": r.source,
                }
            )
        return out


class CorrectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    delta: int
    reason: str = Field(min_length=1, max_length=80)


@router.post(
    "/ledger/correction",
    status_code=201,
    summary="Append an audited ledger correction (signed delta)",
    description="Appends a new row (source 'correction', delta in input_tokens, reason in model); never edits existing rows.",
)
def token_correction(body: CorrectionIn, response: Response) -> dict:
    if body.delta == 0:
        raise HTTPException(422, "delta must be non-zero")
    response.headers[ESTIMATE_HEADER] = "true"
    with session_scope() as session:
        row = TokenLedger(
            model=body.reason,
            input_tokens=body.delta,
            output_tokens=0,
            source="correction",
        )
        session.add(row)
        session.flush()
        return {
            "id": row.id,
            "ts": token_tracker._utc(row.ts).isoformat(),
            "run_id": None,
            "model": row.model,
            "input_tokens": row.input_tokens,
            "output_tokens": row.output_tokens,
            "source": row.source,
        }
