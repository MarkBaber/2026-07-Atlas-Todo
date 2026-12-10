"""Contract tests: contracts/schemas/*.json are valid draft 2020-12 and match architecture.md s6."""
import json
from pathlib import Path

import pytest

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "contracts" / "schemas"
NAMES = ["task", "project", "event", "achievement", "token_ledger"]
TS = "2026-01-01T00:00:00Z"

VALID = {
    "task": {
        "id": 1, "project_id": 1, "title": "t", "status": "todo", "priority": "med",
        "source": "manual", "created_at": TS, "updated_at": TS,
    },
    "project": {
        "id": 1, "name": "n", "slug": "n", "description": "", "status": "active",
        "created_at": TS, "updated_at": TS,
    },
    "event": {
        "id": 1, "ts": TS, "type": "task_completed", "subject_type": "task",
        "subject_id": 1, "payload": {},
    },
    "achievement": {"id": 1, "key": "first_task", "unlocked_at": TS, "event_id": 1},
    "token_ledger": {
        "id": 1, "ts": TS, "model": "m", "input_tokens": 0, "output_tokens": 0, "source": "sim",
    },
}

INVALID = {
    "task": [
        {"status": "blocked"}, {"priority": "urgent"}, {"source": "other"},
        {"title": ""}, {"extra": 1},
    ],
    "project": [{"status": "archived"}, {"progress_override": 101}, {"name": ""}, {"extra": 1}],
    "event": [{"payload": []}, {"type": ""}, {"extra": 1}],
    "achievement": [{"key": ""}, {"event_id": None}, {"extra": 1}],
    "token_ledger": [{"source": "other"}, {"input_tokens": -1}, {"output_tokens": 1.5}],
}

REQUIRED = {
    "task": ["id", "project_id", "title", "status", "priority", "source", "created_at", "updated_at"],
    "project": ["id", "name", "slug", "description", "status", "created_at", "updated_at"],
    "event": ["id", "ts", "type", "subject_type", "subject_id", "payload"],
    "achievement": ["id", "key", "unlocked_at", "event_id"],
    "token_ledger": ["id", "ts", "model", "input_tokens", "output_tokens", "source"],
}


def load(name: str) -> dict:
    """Load a schema file by entity name."""
    return json.loads((SCHEMA_DIR / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def validator_cls():
    """Draft 2020-12 validator class; tests skip when jsonschema is not installed."""
    return pytest.importorskip("jsonschema").Draft202012Validator


@pytest.mark.parametrize("name", NAMES)
def test_schema_declares_draft_2020_12(name: str) -> None:
    assert load(name)["$schema"] == "https://json-schema.org/draft/2020-12/schema"


@pytest.mark.parametrize("name", NAMES)
def test_required_list_matches_section_6(name: str) -> None:
    assert sorted(load(name)["required"]) == sorted(REQUIRED[name])


@pytest.mark.parametrize("name", NAMES)
def test_schema_is_valid_draft_2020_12(name: str, validator_cls) -> None:
    validator_cls.check_schema(load(name))


@pytest.mark.parametrize("name", NAMES)
def test_valid_instance_passes(name: str, validator_cls) -> None:
    validator_cls(load(name)).validate(VALID[name])


@pytest.mark.parametrize("name", NAMES)
def test_missing_required_field_rejected(name: str, validator_cls) -> None:
    validator = validator_cls(load(name))
    for field in REQUIRED[name]:
        instance = {k: v for k, v in VALID[name].items() if k != field}
        assert not validator.is_valid(instance), field


@pytest.mark.parametrize("name", NAMES)
def test_invalid_instances_rejected(name: str, validator_cls) -> None:
    validator = validator_cls(load(name))
    for patch in INVALID[name]:
        assert not validator.is_valid({**VALID[name], **patch}), patch


def test_optional_fields_accept_null_or_absent(validator_cls) -> None:
    task = validator_cls(load("task"))
    for field in ["body", "source_ref", "completed_at"]:
        assert task.is_valid({**VALID["task"], field: None})
    project = validator_cls(load("project"))
    for field in ["progress_override", "repo_url", "docs_url", "local_path"]:
        assert project.is_valid({**VALID["project"], field: None})
    ledger = validator_cls(load("token_ledger"))
    assert ledger.is_valid({**VALID["token_ledger"], "run_id": None})


def test_enums_match_section_6() -> None:
    assert load("task")["properties"]["status"]["enum"] == ["todo", "doing", "done", "archived"]
    assert load("task")["properties"]["priority"]["enum"] == ["low", "med", "high"]
    assert load("task")["properties"]["source"]["enum"] == ["manual", "todo_md"]
    assert load("project")["properties"]["status"]["enum"] == ["active", "paused", "done"]
    assert load("token_ledger")["properties"]["source"]["enum"] == ["real", "sim", "correction"]
