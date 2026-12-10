import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.core import database, models
from backend.core.database import session_scope
from backend.core.config import Settings
from backend.main import create_app

SCHEMA = json.loads(
    (Path(__file__).parent.parent / "contracts/schemas/project.json").read_text()
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def test_create_matches_schema_and_slugifies(client):
    r = client.post("/api/projects", json={"name": "My Cool App", "tags": ["a", "b"]})
    assert r.status_code == 201
    body = r.json()
    jsonschema.validate(body, SCHEMA)
    assert body["slug"] == "my-cool-app"
    assert body["status"] == "active"


def test_list_and_get(client):
    pid = client.post("/api/projects", json={"name": "A"}).json()["id"]
    lst = client.get("/api/projects").json()
    assert [p["id"] for p in lst] == [pid]
    jsonschema.validate(client.get(f"/api/projects/{pid}").json(), SCHEMA)


def test_duplicate_slug_conflict(client):
    client.post("/api/projects", json={"name": "A", "slug": "x"})
    r = client.post("/api/projects", json={"name": "B", "slug": "x"})
    assert r.status_code == 409
    assert r.headers["content-type"].startswith("application/problem+json")


def test_validation_errors(client):
    assert client.post("/api/projects", json={}).status_code == 422
    assert client.post("/api/projects", json={"name": ""}).status_code == 422
    assert client.post("/api/projects", json={"name": "a", "bogus": 1}).status_code == 422
    assert (
        client.post("/api/projects", json={"name": "a", "progress_override": 101}).status_code
        == 422
    )


def test_patch(client):
    pid = client.post("/api/projects", json={"name": "A"}).json()["id"]
    client.post("/api/projects", json={"name": "B", "slug": "taken"})
    r = client.patch(f"/api/projects/{pid}", json={"status": "paused", "repo_url": "u"})
    assert r.status_code == 200
    jsonschema.validate(r.json(), SCHEMA)
    assert r.json()["status"] == "paused" and r.json()["repo_url"] == "u"
    assert client.patch(f"/api/projects/{pid}", json={}).status_code == 422
    assert client.patch(f"/api/projects/{pid}", json={"slug": "taken"}).status_code == 409
    assert client.patch(f"/api/projects/{pid}", json={"slug": "a"}).status_code == 200
    assert client.patch("/api/projects/999", json={"name": "z"}).status_code == 404


def test_patch_rejects_empty_slug(client):
    pid = client.post("/api/projects", json={"name": "A"}).json()["id"]
    assert client.patch(f"/api/projects/{pid}", json={"slug": ""}).status_code == 422
    assert client.get(f"/api/projects/{pid}").json()["slug"] == "a"


def _tag_names(project_id):
    with session_scope() as s:
        p = s.get(models.Project, project_id)
        return sorted(t.name for t in p.tags)


def test_tags_round_trip(client):
    pid = client.post("/api/projects", json={"name": "A", "tags": ["x", "y", "x"]}).json()["id"]
    assert _tag_names(pid) == ["x", "y"]
    client.patch(f"/api/projects/{pid}", json={"tags": ["y", "z"]})
    assert _tag_names(pid) == ["y", "z"]
    client.patch(f"/api/projects/{pid}", json={"name": "B"})  # tags untouched
    assert _tag_names(pid) == ["y", "z"]
    client.patch(f"/api/projects/{pid}", json={"tags": []})
    assert _tag_names(pid) == []


def test_delete_cascades_to_tasks_runs_tags(client):
    pid = client.post("/api/projects", json={"name": "A", "tags": ["x"]}).json()["id"]
    other = client.post("/api/projects", json={"name": "Keep"}).json()["id"]
    with session_scope() as s:
        t = models.Task(project_id=pid, title="t")
        keep = models.Task(project_id=other, title="k")
        s.add_all([t, keep])
        s.flush()
        s.add(models.ClaudeRun(task_id=t.id))
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    with session_scope() as s:
        titles = [x.title for x in s.scalars(select(models.Task))]
        assert titles == ["k"]
        assert s.scalars(select(models.ClaudeRun)).first() is None
        assert s.scalars(select(models.ProjectTag)).first() is None


def test_delete_and_404(client):
    pid = client.post("/api/projects", json={"name": "A"}).json()["id"]
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404
    assert client.delete(f"/api/projects/{pid}").status_code == 404
