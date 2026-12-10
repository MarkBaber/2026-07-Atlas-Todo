"""Simulated ClaudeClient: fixture-driven results with configurable latency, errors, tokens.

Fixtures map ``task_id`` -> a ``claude_run_result.json``-shaped dict (optionally loaded
from ``fixtures/claude_results.json``). Unknown tasks get a generic ``done`` result.
All randomness comes from a seeded ``random.Random``, so runs are deterministic.
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any, Callable, Optional

from backend.services.claude_client import (
    Change, ChangeKind, ClaudeRequest, ClaudeRunResult, Clarification, ErrorCategory,
    ResultStatus, RunError, TestsReport,
)

FIXTURE_FILE = Path(__file__).parent / "fixtures" / "claude_results.json"


class SimClaudeClient:
    def __init__(
        self,
        fixtures: Optional[dict[str, dict[str, Any]]] = None,
        *,
        seed: Optional[int] = 0,
        latency: tuple[float, float] = (0.0, 0.0),
        error_rate: float = 0.0,
        error_category: ErrorCategory = ErrorCategory.OTHER,
        token_range: tuple[int, int] = (100, 5000),
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if fixtures is None:
            fixtures = json.loads(FIXTURE_FILE.read_text()) if FIXTURE_FILE.exists() else {}
        self.fixtures = fixtures
        self._rng = random.Random(seed)
        self.latency = latency
        self.error_rate = error_rate
        self.error_category = error_category
        self.token_range = token_range
        self._sleep = sleep
        self.last_tokens: Optional[tuple[int, int]] = None  # (input, output) of last run

    def run(self, request: ClaudeRequest) -> ClaudeRunResult:
        delay = self._rng.uniform(*self.latency)
        if delay > 0:
            self._sleep(delay)
        tokens_in = self._rng.randint(*self.token_range)
        tokens_out = self._rng.randint(*self.token_range)
        self.last_tokens = (tokens_in, tokens_out)
        note = f"sim tokens in={tokens_in} out={tokens_out}"
        if self._rng.random() < self.error_rate:
            return ClaudeRunResult(
                ResultStatus.FAILED, request.task_id, "Simulated failure.",
                error=RunError(self.error_category, "simulated error"), token_note=note,
            )
        fx = self.fixtures.get(request.task_id)
        if fx is None:
            return ClaudeRunResult(
                ResultStatus.DONE, request.task_id, f"Simulated {request.mode.value} run.",
                changes=[], tests=TestsReport([], "passed"), token_note=note,
            )
        return _from_dict(fx, request.task_id, note)


def _from_dict(d: dict[str, Any], task_id: str, note: str) -> ClaudeRunResult:
    err = d.get("error")
    tests = d.get("tests")
    return ClaudeRunResult(
        status=ResultStatus(d["status"]),
        task_id=task_id,
        summary=d["summary"],
        changes=[Change(c["path"], ChangeKind(c["kind"]), c["diff"]) for c in d["changes"]]
        if "changes" in d else None,
        tests=TestsReport(tests["added"], tests["result"]) if tests else None,
        clarifications=[Clarification(q["id"], q["question"], q.get("options"))
                        for q in d["clarifications"]] if "clarifications" in d else None,
        error=RunError(ErrorCategory(err["category"]), err["message"]) if err else None,
        token_note=d.get("token_note", note),
        followups=d.get("followups"),
    )
