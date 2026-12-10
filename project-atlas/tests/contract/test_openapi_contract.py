"""Structural lint of contracts/openapi.yaml against architecture.md section 7."""
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text())

# Section 7 routes. Tag delete is on /api/tags/{id} (a collection-level DELETE has no target);
# the departure is recorded in docs/architecture.md section 7.
EXPECTED = {
    ("get", "/api/projects"), ("post", "/api/projects"),
    ("get", "/api/projects/{id}"), ("patch", "/api/projects/{id}"),
    ("delete", "/api/projects/{id}"),
    ("get", "/api/tasks"), ("post", "/api/tasks"),
    ("patch", "/api/tasks/{id}"), ("post", "/api/tasks/{id}/complete"),
    ("get", "/api/search"),
    ("get", "/api/tags"), ("post", "/api/tags"), ("delete", "/api/tags/{id}"),
    ("post", "/api/tags/{id}/merge"),
    ("post", "/api/todo/scan"),
    ("get", "/api/todo/conflicts"), ("post", "/api/todo/conflicts/{id}/resolve"),
    ("post", "/api/claude/runs"), ("get", "/api/claude/runs/{id}"),
    ("post", "/api/claude/runs/{id}/input"), ("post", "/api/claude/runs/{id}/cancel"),
    ("get", "/api/claude/suggestions"),
    ("get", "/api/tokens/status"), ("get", "/api/tokens/ledger"),
    ("post", "/api/tokens/ledger/correction"),
    ("get", "/api/prefs"), ("patch", "/api/prefs"),
    ("get", "/api/gamification/state"), ("get", "/api/gamification/achievements"),
    ("get", "/api/events/stream"),
    ("get", "/api/apps"),
    ("post", "/api/apps/new"), ("get", "/api/apps/new/jobs/{job_id}"),
    ("post", "/api/apps/{name}/actions/{action}"), ("get", "/api/apps/{name}/jobs/{job_id}"),
}
METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def operations():
    for path, item in SPEC["paths"].items():
        for method, op in item.items():
            if method in METHODS:
                yield method, path, op


def walk(node):
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def resolve(ref):
    assert ref.startswith("#/"), ref
    node = SPEC
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def test_spec_lints_clean_against_openapi_31_metaschema():
    from openapi_spec_validator import validate
    from openapi_spec_validator.readers import read_from_filename

    spec, url = read_from_filename(str(ROOT / "contracts" / "openapi.yaml"))
    validate(spec, base_uri=url)


ENTITY_FILES = ["project", "task", "event", "achievement", "token_ledger"]


@pytest.mark.parametrize("name", ENTITY_FILES)
def test_entity_schema_files_are_real_draft_2020_12_schemas(name):
    from jsonschema import Draft202012Validator

    schema = json.loads((ROOT / "contracts" / "schemas" / f"{name}.json").read_text())
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object" and schema["required"] and schema["properties"], name
    assert set(schema["required"]) <= set(schema["properties"]), name
    # A stub ($comment only) would accept anything; a real schema rejects a non-object.
    assert not Draft202012Validator(schema).is_valid("not an object")
    assert not Draft202012Validator(schema).is_valid({})


def test_entity_schemas_match_section6_fields():
    load = lambda n: json.loads((ROOT / "contracts" / "schemas" / f"{n}.json").read_text())
    assert {"id", "name", "slug", "status", "progress_override", "repo_url", "docs_url",
            "local_path", "created_at", "updated_at"} <= set(load("project")["properties"])
    assert {"id", "project_id", "title", "body", "status", "priority", "source", "source_ref",
            "completed_at", "created_at", "updated_at"} <= set(load("task")["properties"])
    assert {"id", "ts", "type", "subject_type", "subject_id", "payload"} == set(
        load("event")["properties"])
    assert {"id", "key", "unlocked_at", "event_id"} == set(load("achievement")["properties"])
    assert {"id", "ts", "run_id", "model", "input_tokens", "output_tokens", "source"} == set(
        load("token_ledger")["properties"])


def test_version_and_info():
    assert SPEC["openapi"].startswith("3.1")
    assert SPEC["info"]["title"] and SPEC["info"]["version"]


def test_every_section7_route_present_and_nothing_extra():
    assert {(m, p) for m, p, _ in operations()} == EXPECTED


def test_operation_ids_unique_and_present():
    ids = [op.get("operationId") for _, _, op in operations()]
    assert all(ids) and len(ids) == len(set(ids))


def test_path_templates_have_declared_parameters():
    for path, item in SPEC["paths"].items():
        names = {p["name"] for p in item.get("parameters", [])
                 if "name" in p and p.get("in") == "path"}
        names |= {resolve(p["$ref"])["name"] for p in item.get("parameters", []) if "$ref" in p}
        for seg in path.split("/"):
            if seg.startswith("{"):
                assert seg[1:-1] in names, (path, seg)


def test_local_refs_resolve_and_file_refs_exist():
    for node in walk(SPEC):
        if isinstance(node, dict) and isinstance(node.get("$ref"), str):
            ref = node["$ref"]
            if ref.startswith("#/"):
                resolve(ref)
            else:
                assert (ROOT / "contracts" / ref).is_file(), ref


@pytest.mark.parametrize("method,path,op", list(operations()))
def test_responses_reference_schemas(method, path, op):
    assert op["responses"], (method, path)
    for code, resp in op["responses"].items():
        if "$ref" in resp:
            resp = resolve(resp["$ref"])
        if code == "204":
            assert "content" not in resp
            continue
        media = resp["content"]
        assert media, (method, path, code)
        for mt, body in media.items():
            assert "schema" in body, (method, path, code, mt)
            if mt == "application/json":
                s = body["schema"]
                assert "$ref" in s or s.get("items", {}).get("$ref"), (method, path, code)


@pytest.mark.parametrize("method,path,op", list(operations()))
def test_errors_are_problem_json(method, path, op):
    errors = {c: r for c, r in op["responses"].items() if c[0] in "45" or c == "default"}
    assert errors, (method, path)
    for code, resp in errors.items():
        if "$ref" in resp:
            resp = resolve(resp["$ref"])
        assert set(resp["content"]) == {"application/problem+json"}, (method, path, code)


def test_problem_schema_and_special_errors():
    schemas = SPEC["components"]["schemas"]
    assert {"title", "status"} <= set(schemas["Problem"]["required"])
    assert "reset_eta" in schemas["OverBudgetProblem"]["allOf"][1]["required"]
    assert "conflict_ids" in schemas["ConflictProblem"]["allOf"][1]["properties"]
    for path, method in [("/api/claude/runs", "post"), ("/api/claude/suggestions", "get")]:
        assert "429" in SPEC["paths"][path][method]["responses"]
    assert "409" in SPEC["paths"]["/api/todo/scan"]["post"]["responses"]
