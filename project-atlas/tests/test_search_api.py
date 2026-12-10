import pytest
from fastapi.testclient import TestClient

from backend.core import database, models
from backend.core.config import Settings
from backend.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'search.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def _project(c, name, **kw):
    return c.post("/api/projects", json={"name": name, **kw}).json()


def _task(c, pid, title, **kw):
    return c.post("/api/tasks", json={"project_id": pid, "title": title, **kw}).json()


def _ids(r, key):
    return [x["id"] for x in r.json()[key]]


def test_text_query(client):
    p = _project(client, "Garden planner", description="plant vegetables")
    other = _project(client, "Taxes")
    t = _task(client, p["id"], "Buy tomato seeds", body="from the nursery")
    _task(client, p["id"], "File return")
    r = client.get("/api/search", params={"q": "tomato"})
    assert r.status_code == 200
    assert _ids(r, "tasks") == [t["id"]] and _ids(r, "projects") == []
    assert _ids(client.get("/api/search", params={"q": "veget"}), "projects") == [p["id"]]
    assert _ids(client.get("/api/search", params={"q": "nursery"}), "tasks") == [t["id"]]
    assert other["id"] not in _ids(client.get("/api/search", params={"q": "garden"}), "projects")


def test_scope_and_punctuation(client):
    p = _project(client, "Alpha")
    _task(client, p["id"], "Alpha task")
    r = client.get("/api/search", params={"q": "alpha", "scope": "tasks"})
    assert r.json()["projects"] == [] and len(r.json()["tasks"]) == 1
    # FTS syntax characters must not raise.
    assert client.get("/api/search", params={"q": '"alpha" AND (*'}).status_code == 200
    assert client.get("/api/search", params={"q": "!!!"}).json() == {"projects": [], "tasks": []}
    assert client.get("/api/search", params={"scope": "bogus"}).status_code == 422


def test_tag_and_combined(client):
    p = _project(client, "Home", tags=["house"])
    a = _task(client, p["id"], "Fix roof", tags=["house", "urgent"])
    b = _task(client, p["id"], "Fix fence", tags=["house"])
    _task(client, p["id"], "Fix bike")
    assert set(_ids(client.get("/api/search", params={"tags": "house"}), "tasks")) == {
        a["id"],
        b["id"],
    }
    assert _ids(client.get("/api/search", params={"tags": "house,urgent"}), "tasks") == [a["id"]]
    assert _ids(client.get("/api/search", params={"tags": "house"}), "projects") == [p["id"]]
    r = client.get("/api/search", params={"q": "fix", "tags": "urgent"})
    assert _ids(r, "tasks") == [a["id"]]
    r = client.get("/api/search", params={"q": "bike", "tags": "urgent"})
    assert r.json()["tasks"] == []


def test_index_maintained_on_update_and_delete(client):
    p = _project(client, "Proj")
    t = _task(client, p["id"], "old title")
    assert _ids(client.get("/api/search", params={"q": "old"}), "tasks") == [t["id"]]
    client.patch(f"/api/tasks/{t['id']}", json={"title": "shiny new"})
    assert client.get("/api/search", params={"q": "old"}).json()["tasks"] == []
    assert _ids(client.get("/api/search", params={"q": "shiny"}), "tasks") == [t["id"]]
    client.patch(f"/api/projects/{p['id']}", json={"name": "Renamed"})
    assert _ids(client.get("/api/search", params={"q": "renamed"}), "projects") == [p["id"]]
    assert client.get("/api/search", params={"q": "proj"}).json()["projects"] == []
    client.delete(f"/api/projects/{p['id']}")
    assert client.get("/api/search", params={"q": "shiny"}).json() == {
        "projects": [],
        "tasks": [],
    }
    assert client.get("/api/search", params={"q": "renamed"}).json()["projects"] == []


def test_backfill_existing_rows(client):
    from backend.core.database import session_scope

    with session_scope() as s:
        s.execute(models.Project.__table__.insert().values(id=1, name="Legacy", slug="legacy",
                                                           description="", status="active",
                                                           created_at=models._now(),
                                                           updated_at=models._now()))
    assert _ids(client.get("/api/search", params={"q": "legacy"}), "projects") == [1]
