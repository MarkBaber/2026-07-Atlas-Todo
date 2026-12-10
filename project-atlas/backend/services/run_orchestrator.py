"""Run orchestrator (CL-03): queued -> running -> awaiting_input -> done/failed.

Persists ``ClaudeRun`` rows and emits a ``claude_run`` event on every status
change. Queue depth is 1: at most one run waits in ``queued`` (runs executing
or awaiting input do not count); further submits raise ``QueueFull``.
Execution is synchronous: ``process_next`` runs the oldest queued run.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import events
from backend.core.models import ClaudeRun, Task
from backend.services.claude_client import (
    ClaudeClient, ClaudeRequest, ResultStatus, RunMode,
)

QUEUE_DEPTH = 1


class QueueFull(Exception):
    """A run is already queued (queue depth 1)."""


class InvalidTransition(Exception):
    """Operation not valid for the run's current status."""


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class RunOrchestrator:
    def __init__(self, client: ClaudeClient) -> None:
        self.client = client

    def _set(self, s: Session, run: ClaudeRun, status: str, **extra: Any) -> None:
        run.status = status
        events.emit(s, "claude_run", "claude_run", run.id,
                    {"status": status, "task_id": run.task_id, **extra})

    def submit(self, s: Session, task_id: int, mode: RunMode = RunMode.PLAN) -> ClaudeRun:
        if s.get(Task, task_id) is None:
            raise LookupError(f"task {task_id} not found")
        queued = s.scalars(select(ClaudeRun).where(ClaudeRun.status == "queued")).all()
        if len(queued) >= QUEUE_DEPTH:
            raise QueueFull("a run is already queued")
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
        if result.status is ResultStatus.NEEDS_CLARIFICATION:
            self._set(s, run, "awaiting_input")
            return run
        if result.status is ResultStatus.FAILED:
            return self._finish(s, run, "failed",
                                error=result.error.message if result.error else result.summary)
        return self._finish(s, run, "done")

    def _finish(self, s: Session, run: ClaudeRun, status: str,
                error: Optional[str] = None) -> ClaudeRun:
        run.error = error
        run.finished_at = _now()
        self._set(s, run, status)
        return run
