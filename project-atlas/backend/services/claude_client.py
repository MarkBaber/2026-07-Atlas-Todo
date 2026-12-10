"""ClaudeClient protocol and structured run result (docs/claude.md section 4).

Result dataclasses serialise (``to_dict``) to the shape of
``contracts/schemas/claude_run_result.json``. Concrete clients (sim in
``backend/sim/``, real Anthropic later) implement ``ClaudeClient``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class RunMode(str, Enum):
    """Run modes (architecture.md: POST /api/claude/runs mode)."""

    PLAN = "plan"
    EXECUTE = "execute"


class ResultStatus(str, Enum):
    DONE = "done"
    FAILED = "failed"
    NEEDS_CLARIFICATION = "needs_clarification"


class ErrorCategory(str, Enum):
    RATE_LIMIT = "rate_limit"
    TIMEOUT = "timeout"
    BAD_REQUEST = "bad_request"
    BLOCKED_DEPENDENCY = "blocked_dependency"
    TEST_FAILURE = "test_failure"
    OTHER = "other"


class ChangeKind(str, Enum):
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"


@dataclass(frozen=True)
class Change:
    """A proposed (never applied) change."""

    path: str
    kind: ChangeKind
    diff: str


@dataclass(frozen=True)
class TestsReport:
    __test__ = False  # not a pytest class

    added: list[str]
    result: str  # "passed" | "failed"


@dataclass(frozen=True)
class Clarification:
    id: str
    question: str
    options: list[str] | None = None


@dataclass(frozen=True)
class RunError:
    category: ErrorCategory
    message: str


@dataclass(frozen=True)
class ClaudeRunResult:
    """Structured result of one run; see claude_run_result.json."""

    status: ResultStatus
    task_id: str
    summary: str
    changes: list[Change] | None = None
    tests: TestsReport | None = None
    clarifications: list[Clarification] | None = None
    error: RunError | None = None
    token_note: str | None = None
    followups: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-schema shaped dict (omitting unset optional fields)."""
        out: dict[str, Any] = {
            "status": self.status.value,
            "task_id": self.task_id,
            "summary": self.summary,
        }
        if self.changes is not None:
            out["changes"] = [
                {"path": c.path, "kind": c.kind.value, "diff": c.diff} for c in self.changes
            ]
        if self.tests is not None:
            out["tests"] = {"added": list(self.tests.added), "result": self.tests.result}
        if self.clarifications is not None:
            out["clarifications"] = [
                {k: v for k, v in
                 (("id", q.id), ("question", q.question), ("options", q.options))
                 if v is not None}
                for q in self.clarifications
            ]
        if self.error is not None:
            out["error"] = {"category": self.error.category.value, "message": self.error.message}
        if self.token_note is not None:
            out["token_note"] = self.token_note
        if self.followups is not None:
            out["followups"] = list(self.followups)
        return out


@dataclass(frozen=True)
class ClaudeRequest:
    """Input to a run."""

    task_id: str
    mode: RunMode
    prompt: str
    context: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class ClaudeClient(Protocol):
    """Boundary to Claude; sim and real implementations are swappable."""

    def run(self, request: ClaudeRequest) -> ClaudeRunResult:
        """Execute a plan/execute run and return the structured result."""
        ...
