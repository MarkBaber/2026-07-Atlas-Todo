import time

import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient

from backend.core import database, models
from backend.core.config import Settings
from backend.main import create_app
from tests.test_todo_scan_api import OPENAPI, ROOT  # noqa: F401

CONFLICT = OPENAPI["components"]["schemas"]["Conflict"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'c.db'}")
    database.reset_engine()
    database.init_db()
    models.Base.metadata.create_all(database.get_engine())
    repo = tmp_path / "repo"
    repo.mkdir()
    client = TestClient(
        create_app(Settings(SIM_MODE=True, TODO_SCAN_ROOTS=str(tmp_path), _env_file=None))
    )
    client.post("/api/projects", json={"name": "P", "local_path": str(repo)})
    f = repo / "TODO.md"
    f.write_text("- [ ] a\n  file v1\n")
    client.post("/api/todo/scan")
    tid = client.get("/api/tasks").json()[0]["id"]
    time.sleep(0.01)
    assert client.patch(f"/api/tasks/{tid}", json={"body": "local edit"}).status_code == 200
    time.sleep(0.01)
    f.write_text("- [ ] a\n  file v2\n")
    yield client, tid
    database.reset_engine()


def _body(client, tid):
    return next(t for t in client.get("/api/tasks").json() if t["id"] == tid)["body"]


def test_file_vs_local_edit_yields_conflict(env):
    client, tid = env
    from backend.core.database import session_scope
    from sqlalchemy import select

    with session_scope() as s:
        path = s.scalar(select(models.TodoFile.path))
    scan = client.post("/api/todo/scan", params={"path": path})
    assert scan.status_code == 409
    assert scan.headers["content-type"].startswith("application/problem+json")
    assert len(scan.json()["conflict_ids"]) == 1
    assert _body(client, tid) == "local edit"  # not silently overwritten
    r = client.get("/api/todo/conflicts")
    assert r.status_code == 200 and len(r.json()) == 1
    c = r.json()[0]
    jsonschema.validate(c, CONFLICT)
    assert c["task_id"] == tid and not c["resolved"]
    assert "file v2" in c["file_text"] and "local edit" in c["local_text"]


@pytest.mark.parametrize("keep,expected", [("file", "file v2"), ("local", "local edit")])
def test_resolve_keep(env, keep, expected):
    client, tid = env
    from backend.core.database import session_scope
    from sqlalchemy import select

    with session_scope() as s:
        path = s.scalar(select(models.TodoFile.path))
    client.post("/api/todo/scan", params={"path": path})
    cid = client.get("/api/todo/conflicts").json()[0]["id"]
    r = client.post(f"/api/todo/conflicts/{cid}/resolve", json={"keep": keep})
    assert r.status_code == 200 and r.json()["resolved"] is True
    jsonschema.validate(r.json(), CONFLICT)
    assert _body(client, tid) == expected


def _scan(client):
    from backend.core.database import session_scope
    from sqlalchemy import select

    with session_scope() as s:
        path = s.scalar(select(models.TodoFile.path))
    return client.post("/api/todo/scan", params={"path": path})


def test_rescan_after_conflict_does_not_overwrite(env):
    client, tid = env
    assert _scan(client).status_code == 409
    time.sleep(0.01)
    assert _scan(client).status_code == 409
    assert _body(client, tid) == "local edit"
    assert len(client.get("/api/todo/conflicts").json()) == 1


def test_keep_local_survives_rescan(env):
    client, tid = env
    _scan(client)
    cid = client.get("/api/todo/conflicts").json()[0]["id"]
    time.sleep(0.01)
    client.post(f"/api/todo/conflicts/{cid}/resolve", json={"keep": "local"})
    time.sleep(0.01)
    for _ in range(3):
        _scan(client)
        time.sleep(0.01)
        assert _body(client, tid) == "local edit"


def test_resolve_errors(env):
    client, _ = env
    assert client.post("/api/todo/conflicts/999/resolve", json={"keep": "file"}).status_code == 404
    assert client.post("/api/todo/conflicts/1/resolve", json={"keep": "both"}).status_code == 422
