"""CL-02: SimClaudeClient fixtures, latency, errors, tokens, determinism."""
import json
from pathlib import Path

import jsonschema

from backend.services.claude_client import (
    ClaudeClient, ClaudeRequest, ErrorCategory, ResultStatus, RunMode,
)
from backend.sim.sim_claude_client import SimClaudeClient

SCHEMA = json.loads(
    (Path(__file__).parents[2] / "contracts" / "schemas" / "claude_run_result.json").read_text()
)


def _req(tid: str = "X-1") -> ClaudeRequest:
    return ClaudeRequest(tid, RunMode.PLAN, "p")


def test_protocol_and_fixture_results_match_schema() -> None:
    c = SimClaudeClient()
    assert isinstance(c, ClaudeClient)
    for tid in ("SIM-DONE", "SIM-CLARIFY", "unknown"):
        r = c.run(_req(tid))
        assert r.task_id == tid
        jsonschema.validate(r.to_dict(), SCHEMA)
    assert c.run(_req("SIM-CLARIFY")).status is ResultStatus.NEEDS_CLARIFICATION
    assert c.run(_req("SIM-DONE")).changes[0].path == "a.py"


def test_errors_and_category() -> None:
    c = SimClaudeClient(error_rate=1.0, error_category=ErrorCategory.RATE_LIMIT)
    r = c.run(_req())
    assert r.status is ResultStatus.FAILED and r.error.category is ErrorCategory.RATE_LIMIT
    jsonschema.validate(r.to_dict(), SCHEMA)
    assert SimClaudeClient(error_rate=0.0).run(_req()).status is ResultStatus.DONE


def test_latency_and_tokens_configurable() -> None:
    slept: list[float] = []
    c = SimClaudeClient(latency=(0.5, 0.5), token_range=(7, 7), sleep=slept.append)
    r = c.run(_req())
    assert slept == [0.5]
    assert c.last_tokens == (7, 7) and "in=7 out=7" in r.token_note


def test_deterministic_under_seed() -> None:
    def runs(seed: int):
        c = SimClaudeClient(seed=seed, error_rate=0.5, sleep=lambda _s: None)
        return [c.run(_req()).to_dict() for _ in range(10)]
    assert runs(3) == runs(3)
    assert runs(3) != runs(4)
