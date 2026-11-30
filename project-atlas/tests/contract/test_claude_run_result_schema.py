"""Contract tests for contracts/schemas/claude_run_result.json (docs/claude.md section 4)."""
import json
from pathlib import Path

import pytest

try:
    import jsonschema
except ImportError:  # validation tests below are skipped; structural tests still run
    jsonschema = None

SCHEMA = json.loads(
    (Path(__file__).parents[2] / "contracts" / "schemas" / "claude_run_result.json").read_text()
)
CATEGORIES = ["rate_limit", "timeout", "bad_request", "blocked_dependency", "test_failure", "other"]

needs_jsonschema = pytest.mark.skipif(jsonschema is None, reason="jsonschema not installed")


def test_structure_covers_variants_and_error_categories() -> None:
    props = SCHEMA["properties"]
    assert props["status"]["enum"] == ["done", "failed", "needs_clarification"]
    assert props["error"]["properties"]["category"]["enum"] == CATEGORIES
    assert set(SCHEMA["required"]) == {"status", "task_id", "summary"}
    then_required = {
        branch["if"]["properties"]["status"]["const"]: set(branch["then"]["required"])
        for branch in SCHEMA["allOf"]
    }
    assert then_required == {
        "done": {"changes", "tests"},
        "failed": {"error"},
        "needs_clarification": {"clarifications"},
    }
    assert props["clarifications"]["maxItems"] == 3


def _valid(doc: dict) -> bool:
    return jsonschema.Draft202012Validator(SCHEMA).is_valid(doc)


def _done() -> dict:
    return {
        "status": "done",
        "task_id": "BE-04",
        "summary": "Added tag filter.",
        "changes": [{"path": "backend/services/search.py", "kind": "modified", "diff": "@@"}],
        "tests": {"added": ["tests/test_search.py::test_tag_filter"], "result": "passed"},
    }


@needs_jsonschema
def test_schema_is_valid() -> None:
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


@needs_jsonschema
def test_done_variant() -> None:
    assert _valid(_done())


@needs_jsonschema
def test_done_requires_changes_and_tests() -> None:
    for key in ("changes", "tests"):
        doc = _done()
        del doc[key]
        assert not _valid(doc)


@needs_jsonschema
@pytest.mark.parametrize("category", CATEGORIES)
def test_failed_variant_categories(category: str) -> None:
    doc = {
        "status": "failed",
        "task_id": "BE-04",
        "summary": "Run failed.",
        "error": {"category": category, "message": "boom"},
    }
    assert _valid(doc)


@needs_jsonschema
def test_failed_rejects_unknown_category_and_missing_error() -> None:
    doc = {"status": "failed", "task_id": "BE-04", "summary": "x"}
    assert not _valid(doc)
    doc["error"] = {"category": "nope", "message": "boom"}
    assert not _valid(doc)


@needs_jsonschema
def test_needs_clarification_variant() -> None:
    doc = {
        "status": "needs_clarification",
        "task_id": "BE-04",
        "summary": "Need input.",
        "clarifications": [{"id": "q1", "question": "Which?", "options": ["a", "b"]}],
    }
    assert _valid(doc)
    doc["clarifications"] = []
    assert not _valid(doc)
    del doc["clarifications"]
    assert not _valid(doc)


@needs_jsonschema
def test_needs_clarification_max_three_questions() -> None:
    qs = [{"id": f"q{i}", "question": "?"} for i in range(4)]
    doc = {"status": "needs_clarification", "task_id": "T", "summary": "s", "clarifications": qs}
    assert not _valid(doc)
    doc["clarifications"] = qs[:3]
    assert _valid(doc)


@needs_jsonschema
def test_rejects_unknown_status_and_extra_keys() -> None:
    doc = _done()
    doc["status"] = "queued"
    assert not _valid(doc)
    doc = _done()
    doc["extra"] = 1
    assert not _valid(doc)
