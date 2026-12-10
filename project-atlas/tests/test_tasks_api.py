import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.core import database, events, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app

SCHEMA = json.loads(
    (Path(__file__).parent.parent / "contracts/schemas/task.json").read_text()
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    database.reset_engine()
    database.init_db()
    models.Base.metadata.create_all(database.get_engine())
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


@pytest.fixture
def pid(client):
    return client.post("/api/projects", json={"name": "P"}).json()["id"]


def _events():
    with session_scope() as s:
        return events.query(s, "task_completed")


def test_create_matches_schema_with_defaults(client, pid):
    r = client.post("/api/tasks", json={"project_id": pid, "title": "T", "tags": ["x"]})
    assert r.status_code == 201
    body = r.json()
    jsonschema.validate(body, SCHEMA)
    assert body["status"] == "todo" and body["priority"] == "low"
    assert body["source"] == "manual" and body["completed_at"] is None


def test_create_unknown_project_404_and_validation_422(client):
    r = client.post("/api/tasks", json={"project_id": 99, "title": "T"})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    assert client.post("/api/tasks", json={"project_id": 1, "title": ""}).status_code == 422


def test_list_filters(client, pid):
    a = client.post("/api/tasks", json={"project_id": pid, "title": "A", "tags": ["x"]}).json()
    b = client.post("/api/tasks", json={"project_id": pid, "title": "B"}).json()
    client.post(f"/api/tasks/{b['id']}/complete")
    ids = lambda q: [t["id"] for t in client.get("/api/tasks", params=q).json()]  # noqa: E731
    assert ids({}) == [a["id"], b["id"]]
    assert ids({"project": pid, "status": "done"}) == [b["id"]]
    assert ids({"tag": "x"}) == [a["id"]]
    assert ids({"project": pid + 1}) == []
    assert client.get("/api/tasks", params={"status": "bogus"}).status_code == 422


def test_patch(client, pid):
    t = client.post("/api/tasks", json={"project_id": pid, "title": "A"}).json()
    r = client.patch(f"/api/tasks/{t['id']}", json={"title": "B", "priority": "high", "status": "doing"})
    assert r.status_code == 200
    jsonschema.validate(r.json(), SCHEMA)
    assert (r.json()["title"], r.json()["priority"], r.json()["status"]) == ("B", "high", "doing")
    assert client.patch(f"/api/tasks/{t['id']}", json={}).status_code == 422
    assert client.patch("/api/tasks/999", json={"title": "x"}).status_code == 404


def test_complete_emits_once_and_is_idempotent(client, pid):
    t = client.post("/api/tasks", json={"project_id": pid, "title": "A", "priority": "high"}).json()
    r1 = client.post(f"/api/tasks/{t['id']}/complete")
    assert r1.status_code == 200
    jsonschema.validate(r1.json(), SCHEMA)
    assert r1.json()["status"] == "done" and r1.json()["completed_at"]
    r2 = client.post(f"/api/tasks/{t['id']}/complete")
    assert r2.json() == r1.json()
    evs = _events()
    assert len(evs) == 1
    assert (evs[0].subject_type, evs[0].subject_id) == ("task", t["id"])
    assert evs[0].payload["priority"] == "high"


def test_patch_status_done_goes_through_completion(client, pid):
    t = client.post("/api/tasks", json={"project_id": pid, "title": "A"}).json()
    client.patch(f"/api/tasks/{t['id']}", json={"status": "done"})
    client.patch(f"/api/tasks/{t['id']}", json={"status": "done"})
    client.post(f"/api/tasks/{t['id']}/complete")
    assert len(_events()) == 1


def test_complete_missing_404_emits_nothing(client):
    assert client.post("/api/tasks/999/complete").status_code == 404
    assert _events() == []
