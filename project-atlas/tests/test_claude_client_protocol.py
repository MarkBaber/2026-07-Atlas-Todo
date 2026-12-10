"""CL-01: ClaudeClient protocol and result dataclasses vs claude_run_result.json."""
import json
from pathlib import Path

import jsonschema
import pytest

from backend.services.claude_client import (
    Change, ChangeKind, ClaudeClient, ClaudeRequest, ClaudeRunResult, Clarification,
    ErrorCategory, ResultStatus, RunError, RunMode, TestsReport,
)

SCHEMA = json.loads(
    (Path(__file__).parents[1] / "contracts" / "schemas" / "claude_run_result.json").read_text()
)
VALIDATOR = jsonschema.Draft202012Validator(SCHEMA)


def _done() -> ClaudeRunResult:
    return ClaudeRunResult(
        ResultStatus.DONE, "BE-04", "ok",
        changes=[Change("a.py", ChangeKind.MODIFIED, "--- a\n+++ b")],
        tests=TestsReport(["tests/t.py::x"], "passed"), followups=["more"], token_note="n",
    )


def test_valid_variants_match_schema() -> None:
    failed = ClaudeRunResult(ResultStatus.FAILED, "T", "s",
                             error=RunError(ErrorCategory.TIMEOUT, "slow"))
    clar = ClaudeRunResult(ResultStatus.NEEDS_CLARIFICATION, "T", "s",
                           clarifications=[Clarification("q1", "?", ["a"]), Clarification("q2", "?")])
    plan = ClaudeRunResult(ResultStatus.DONE, "T", "plan", changes=[],
                           tests=TestsReport([], "passed"))
    for r in (_done(), failed, clar, plan):
        VALIDATOR.validate(r.to_dict())


def test_invalid_combination_rejected_by_schema() -> None:
    bad = ClaudeRunResult(ResultStatus.FAILED, "T", "s")  # failed requires error
    with pytest.raises(jsonschema.ValidationError):
        VALIDATOR.validate(bad.to_dict())


def test_protocol_runtime_checkable() -> None:
    class Fake:
        def run(self, request: ClaudeRequest) -> ClaudeRunResult:
            return _done()

    assert isinstance(Fake(), ClaudeClient)
    assert not isinstance(object(), ClaudeClient)
    assert {m.value for m in RunMode} == {"plan", "execute"}
    out = Fake().run(ClaudeRequest("BE-04", RunMode.PLAN, "p"))
    VALIDATOR.validate(out.to_dict())
