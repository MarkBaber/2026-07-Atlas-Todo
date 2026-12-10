import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.core import database, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'tags.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def _tag(client, name, color=""):
    return client.post("/api/tags", json={"name": name, "color": color}).json()


def test_create_list_delete(client):
    r = client.post("/api/tags", json={"name": "a", "color": "red"})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"id", "name", "color"} and body["color"] == "red"
    assert [t["id"] for t in client.get("/api/tags").json()] == [body["id"]]
    assert client.delete(f"/api/tags/{body['id']}").status_code == 204
    assert client.get("/api/tags").json() == []
    assert client.delete(f"/api/tags/{body['id']}").status_code == 404


def test_create_duplicate_and_invalid(client):
    _tag(client, "a")
    r = client.post("/api/tags", json={"name": "a"})
    assert r.status_code == 409
    assert r.headers["content-type"].startswith("application/problem+json")
    assert client.post("/api/tags", json={"name": ""}).status_code == 422


def test_merge_repoints_and_deletes_source(client):
    src, dst = _tag(client, "src"), _tag(client, "dst")
    p1 = client.post("/api/projects", json={"name": "P1", "tags": ["src"]}).json()["id"]
    p2 = client.post("/api/projects", json={"name": "P2", "tags": ["src", "dst"]}).json()["id"]
    t1 = client.post("/api/tasks", json={"project_id": p1, "title": "t"}).json()["id"]
    with session_scope() as s:
        s.add(models.TaskTag(task_id=t1, tag_id=src["id"]))
        s.add(models.TaskTag(task_id=t1, tag_id=dst["id"]))

    r = client.post(f"/api/tags/{src['id']}/merge", json={"into_id": dst["id"]})
    assert r.status_code == 200
    assert r.json() == dst
    assert [t["id"] for t in client.get("/api/tags").json()] == [dst["id"]]
    with session_scope() as s:
        pts = {(x.project_id, x.tag_id) for x in s.scalars(select(models.ProjectTag))}
        tts = {(x.task_id, x.tag_id) for x in s.scalars(select(models.TaskTag))}
    assert pts == {(p1, dst["id"]), (p2, dst["id"])}
    assert tts == {(t1, dst["id"])}


def test_merge_errors_leave_data_untouched(client):
    a, b = _tag(client, "a"), _tag(client, "b")
    assert client.post(f"/api/tags/{a['id']}/merge", json={"into_id": a["id"]}).status_code == 422
    assert client.post(f"/api/tags/{a['id']}/merge", json={"into_id": 999}).status_code == 404
    assert client.post("/api/tags/999/merge", json={"into_id": b["id"]}).status_code == 404
    assert client.post(f"/api/tags/{a['id']}/merge", json={}).status_code == 422
    assert len(client.get("/api/tags").json()) == 2


def test_merge_is_transactional(client, monkeypatch):
    src, dst = _tag(client, "src"), _tag(client, "dst")
    pid = client.post("/api/projects", json={"name": "P", "tags": ["src"]}).json()["id"]

    from sqlalchemy.orm import Session

    def boom(self, instance, *a, **k):
        raise RuntimeError("fail on delete")

    monkeypatch.setattr(Session, "delete", boom)
    c = TestClient(client.app, raise_server_exceptions=False)
    assert c.post(f"/api/tags/{src['id']}/merge", json={"into_id": dst["id"]}).status_code == 500
    monkeypatch.undo()
    with session_scope() as s:
        links = {(x.project_id, x.tag_id) for x in s.scalars(select(models.ProjectTag))}
    assert links == {(pid, src["id"])}
    assert len(client.get("/api/tags").json()) == 2
