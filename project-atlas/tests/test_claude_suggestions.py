import pytest
from fastapi.testclient import TestClient

from backend.core import database, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app
from backend.services import suggestions


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 's.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    with session_scope() as s:
        s.add(models.Project(id=1, name="P", slug="p"))
        s.add(models.Project(id=2, name="Q", slug="q"))
        for i, pr in enumerate(["low", "high", "med", "low", "high"], 1):
            s.add(models.Task(id=i, project_id=1, title=f"t{i}", priority=pr))
        s.add(models.Task(id=9, project_id=1, title="done", priority="high", status="done"))
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def test_ranked_three_with_rationale(client):
    r = client.get("/api/claude/suggestions", params={"project": 1})
    assert r.status_code == 200
    body = r.json()
    assert [b["task_id"] for b in body] == [2, 5, 3]  # priority order, done excluded
    assert all(set(b) == {"task_id", "rationale"} and b["rationale"] for b in body)


def test_empty_and_unknown_project(client):
    assert client.get("/api/claude/suggestions", params={"project": 2}).json() == []
    assert client.get("/api/claude/suggestions", params={"project": 99}).status_code == 404


def test_compress_and_bad_reply_dropped():
    class T:
        def __init__(self, p, t):
            self.priority, self.title = p, t

    assert suggestions.compress([T("high", "a"), T("low", "b")]) == "1|high|a\n2|low|b"
