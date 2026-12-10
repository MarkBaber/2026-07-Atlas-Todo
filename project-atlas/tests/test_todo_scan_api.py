import json
from pathlib import Path

import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient

from backend.core import database, events, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app

ROOT = Path(__file__).parent.parent
OPENAPI = yaml.safe_load((ROOT / "contracts/openapi.yaml").read_text())
RESULT_SCHEMA = OPENAPI["components"]["schemas"]["TodoScanResult"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    database.reset_engine()
    database.init_db()
    models.Base.metadata.create_all(database.get_engine())
    repo = tmp_path / "repo"
    repo.mkdir()
    client = TestClient(
        create_app(Settings(SIM_MODE=True, TODO_SCAN_ROOTS=str(tmp_path), _env_file=None))
    )
    pid = client.post("/api/projects", json={"name": "P", "local_path": str(repo)}).json()["id"]
    yield client, repo, pid
    database.reset_engine()


def _synced():
    with session_scope() as s:
        return [(e.subject_type, e.payload) for e in events.query(s, "todo_synced")]


def _tasks(client):
    return {t["title"]: t for t in client.get("/api/tasks").json()}


def test_scan_creates_completes_archives_and_emits(env):
    client, repo, pid = env
    f = repo / "TODO.md"
    f.write_text("# Work\n- [ ] one @a !\n- [x] two\n- [ ] three\n")
    r = client.post("/api/todo/scan")
    assert r.status_code == 200
    jsonschema.validate(r.json(), RESULT_SCHEMA)
    assert r.json() == {"files_scanned": 1, "created": 3, "completed": 0, "updated": 0, "archived": 0}
    tasks = _tasks(client)
    assert tasks["two"]["status"] == "done" and tasks["one"]["priority"] == "med"
    assert tasks["one"]["source"] == "todo_md"

    f.write_text("# Work\n- [x] one @a !\n- [x] two\n")
    r = client.post("/api/todo/scan").json()
    assert (r["completed"], r["archived"], r["created"]) == (1, 1, 0)
    tasks = _tasks(client)
    assert tasks["one"]["status"] == "done" and tasks["three"]["status"] == "archived"
    synced = _synced()
    assert len(synced) == 2
    assert synced[1][1] == {
        "project_id": pid,
        "path": str(f),
        "created": 0,
        "completed": 1,
        "updated": 0,
        "archived": 1,
        "conflict_ids": [],
    }


def test_unchanged_file_is_skipped(env):
    client, repo, _ = env
    (repo / "TODO.md").write_text("- [ ] a\n")
    assert client.post("/api/todo/scan").json()["files_scanned"] == 1
    assert client.post("/api/todo/scan").json()["files_scanned"] == 0
    assert len(_synced()) == 1
    assert len(client.get("/api/tasks").json()) == 1


def test_single_path_mode_syncs_only_that_file(env, tmp_path):
    client, repo, _ = env
    (repo / "TODO.md").write_text("- [ ] a\n")
    sub = repo / "sub"
    sub.mkdir()
    (sub / "TODO.md").write_text("- [ ] b\n")
    r = client.post("/api/todo/scan", params={"path": str(sub / "TODO.md")})
    assert r.status_code == 200 and r.json()["created"] == 1
    assert list(_tasks(client)) == ["b"]
    # single-path mode re-syncs even when unchanged
    assert client.post("/api/todo/scan", params={"path": str(sub / "TODO.md")}).json()["files_scanned"] == 1


def test_single_path_missing_or_unmapped_404(env, tmp_path):
    client, repo, _ = env
    r = client.post("/api/todo/scan", params={"path": str(repo / "nope.md")})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    other = tmp_path / "other.md"
    other.write_text("- [ ] x\n")
    assert client.post("/api/todo/scan", params={"path": str(other)}).status_code == 404


def test_event_payload_matches_event_schema(env):
    client, repo, _ = env
    (repo / "TODO.md").write_text("- [ ] a\n")
    client.post("/api/todo/scan")
    schema = json.loads((ROOT / "contracts/schemas/event.json").read_text())
    assert "todo_synced" in json.dumps(schema)
    payload = _synced()[0][1]
    assert set(payload) == {
        "project_id", "path", "created", "completed", "updated", "archived", "conflict_ids"
    }
