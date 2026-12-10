"""Run orchestrator (CL-03): queued -> running -> awaiting_input -> done/failed.

Persists ``ClaudeRun`` rows and emits a ``claude_run`` event on every status
change. Queue depth is 1: at most one run waits in ``queued`` (runs executing
or awaiting input do not count); further submits raise ``QueueFull``.
Execution is synchronous: ``process_next`` runs the oldest queued run.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import events
from backend.core.config import Settings
from backend.core.models import ClaudeRun, Task
from backend.services import notifications, token_tracker
from backend.services.claude_client import (
    ClaudeClient, ClaudeRequest, ResultStatus, RunMode,
)

QUEUE_DEPTH = 1
WARN_PCT = 80

# error_category values allowed by contracts/sse-events.md; others are omitted.
CONTRACT_ERROR_CATEGORIES = {"rate_limit", "overloaded", "auth", "bad_request", "timeout"}


class QueueFull(Exception):
    """A run is already queued (queue depth 1)."""


class InvalidTransition(Exception):
    """Operation not valid for the run's current status."""


class OverBudget(Exception):
    """Token window exhausted (TK-03); the API maps this to 429 with ``reset_eta``."""

    def __init__(self, reset_eta: datetime) -> None:
        super().__init__("token window budget exhausted")
        self.reset_eta = reset_eta


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RunOrchestrator:
    def __init__(self, client: ClaudeClient, settings: Optional[Settings] = None) -> None:
        self.client = client
        self.settings = settings

    def _precheck(self, s: Session, task_id: int, override: bool) -> None:
        """Warn event at >=80 pct of budget; OverBudget at >=100 pct unless overridden."""
        st = token_tracker.status(s, settings=self.settings)
        usage, budget = st["window_usage"], st["budget"]
        if usage >= budget and not override:
            eta = st["reset_eta"] or (
                datetime.now(timezone.utc)
                + timedelta(hours=(self.settings or Settings()).TOKEN_WINDOW_HOURS))
            raise OverBudget(eta)
        if usage * 100 >= WARN_PCT * budget:
            events.emit(s, "budget_warning", "task", task_id, {
                "window_usage": usage, "budget": budget,
                "percent": round(usage * 100 / budget) if budget else 100,
                "reset_eta": st["reset_eta"].isoformat() if st["reset_eta"] else None,
                "override": override and usage >= budget})

    def _set(self, s: Session, run: ClaudeRun, status: str, **extra: Any) -> None:
        run.status = status
        events.emit(s, "claude_run", "claude_run", run.id,
                    {"status": status, "task_id": run.task_id, **extra})

    def submit(self, s: Session, task_id: int, mode: RunMode = RunMode.PLAN,
               override: bool = False) -> ClaudeRun:
        if s.get(Task, task_id) is None:
            raise LookupError(f"task {task_id} not found")
        queued = s.scalars(select(ClaudeRun).where(ClaudeRun.status == "queued")).all()
        if len(queued) >= QUEUE_DEPTH:
            raise QueueFull("a run is already queued")
        self._precheck(s, task_id, override)
        run = ClaudeRun(task_id=task_id, status="queued",
                        prompt_context={"mode": mode.value, "answers": {}})
        s.add(run)
        s.flush()
        self._set(s, run, "queued")
        return run

    def process_next(self, s: Session) -> Optional[ClaudeRun]:
        """Run the oldest queued run to its next state; None if nothing queued."""
        run = s.scalars(select(ClaudeRun).where(ClaudeRun.status == "queued")
                        .order_by(ClaudeRun.id)).first()
        return self._execute(s, run) if run else None

    def resume(self, s: Session, run_id: int, answers: dict[str, str]) -> ClaudeRun:
        run = s.get(ClaudeRun, run_id)
        if run is None:
            raise LookupError(f"run {run_id} not found")
        if run.status != "awaiting_input":
            raise InvalidTransition(f"run is {run.status}, not awaiting_input")
        run.prompt_context = {**run.prompt_context,
                              "answers": {**run.prompt_context["answers"], **answers}}
        return self._execute(s, run)

    def cancel(self, s: Session, run_id: int) -> ClaudeRun:
        """Cancel a non-terminal run. No ``cancelled`` status exists in the contract,
        so the run ends as ``failed`` with error ``cancelled``."""
        run = s.get(ClaudeRun, run_id)
        if run is None:
            raise LookupError(f"run {run_id} not found")
        if run.status in ("done", "failed"):
            raise InvalidTransition(f"run is already {run.status}")
        return self._finish(s, run, "failed", error="cancelled")

    def _execute(self, s: Session, run: ClaudeRun) -> ClaudeRun:
        ctx = run.prompt_context
        run.started_at = run.started_at or _now()
        self._set(s, run, "running")
        task = run.task
        req = ClaudeRequest(str(run.task_id), RunMode(ctx["mode"]), task.title,
                            {"body": task.body, "answers": ctx["answers"]})
        try:
            result = self.client.run(req)
        except Exception as exc:  # client boundary: any error fails the run
            return self._finish(s, run, "failed", error=str(exc))
        run.result = result.to_dict()
        self._debit(s, run)
        if result.status is ResultStatus.NEEDS_CLARIFICATION:
            self._set(s, run, "awaiting_input")
            return run
        if result.status is ResultStatus.FAILED:
            return self._finish(s, run, "failed",
                                error=result.error.message if result.error else result.summary)
        return self._finish(s, run, "done")

    def _debit(self, s: Session, run: ClaudeRun) -> None:
        """Ledger row + `token_debit` for the usage a client reports via `last_tokens`."""
        usage = getattr(self.client, "last_tokens", None)
        if not usage:
            return
        cfg = self.settings or Settings()
        source = "sim" if cfg.SIM_MODE else "real"
        row = token_tracker.record(s, cfg.CLAUDE_MODEL, usage[0], usage[1],
                                   run_id=run.id, source=source)
        st = token_tracker.status(s, settings=self.settings)
        # Not a toggleable notification: queued directly, delivered after commit.
        s.info.setdefault("pending_notifications", []).append(("token_debit", {
            "ledger_id": row.id, "run_id": run.id, "model": cfg.CLAUDE_MODEL,
            "input_tokens": usage[0], "output_tokens": usage[1], "source": source,
            "window_usage": st["window_usage"], "remaining": st["remaining"],
            "reset_eta": st["reset_eta"].isoformat() if st["reset_eta"] else None}))

    def _finish(self, s: Session, run: ClaudeRun, status: str,
                error: Optional[str] = None) -> ClaudeRun:
        run.error = error
        run.finished_at = _now()
        self._set(s, run, status)
        payload = {"run_id": run.id, "task_id": run.task_id, "status": status,
                   "mode": (run.prompt_context or {}).get("mode", "plan")}
        category = ((run.result or {}).get("error") or {}).get("category")
        if status == "failed" and category in CONTRACT_ERROR_CATEGORIES:
            payload["error_category"] = category
        notifications.publish_after_commit(s, "run_completed", payload)
        return run
