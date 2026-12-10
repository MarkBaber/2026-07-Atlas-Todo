import pytest
from fastapi.testclient import TestClient

from backend.core import database, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app
from backend.services.claude_client import ClaudeRunResult, ResultStatus


class Stub:
    def __init__(self, status=ResultStatus.DONE):
        self.status = status

    def run(self, req):
        return ClaudeRunResult(status=self.status, task_id=req.task_id, summary="s")


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'r.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    database.init_db()
    with session_scope() as s:
        s.add(models.Project(id=1, name="P", slug="p"))
        s.add(models.Task(id=1, project_id=1, title="t1"))

    def _make(client=None, **settings):
        app = create_app(Settings(SIM_MODE=True, _env_file=None, **settings))
        if client:
            app.state.claude_client = client
        return TestClient(app)

    yield _make
    database.reset_engine()


def test_submit_get_done(make):
    c = make(Stub())
    r = c.post("/api/claude/runs", json={"task_id": 1, "mode": "plan"})
    assert r.status_code == 202
    rid = r.json()["run_id"]
    got = c.get(f"/api/claude/runs/{rid}")
    assert got.status_code == 200
    assert got.json()["status"] == "done" and got.json()["task_id"] == 1


def test_validation_and_404(make):
    c = make(Stub())
    assert c.post("/api/claude/runs", json={"task_id": 1}).status_code == 422
    assert c.post("/api/claude/runs", json={"task_id": 99, "mode": "plan"}).status_code == 404
    assert c.get("/api/claude/runs/99").status_code == 404
    assert c.post("/api/claude/runs/99/cancel").status_code == 404
    assert c.post("/api/claude/runs/99/input", json={"answer": "x"}).status_code == 404


def test_input_resume_and_conflict(make):
    c = make(Stub(ResultStatus.NEEDS_CLARIFICATION))
    rid = c.post("/api/claude/runs", json={"task_id": 1, "mode": "plan"}).json()["run_id"]
    assert c.get(f"/api/claude/runs/{rid}").json()["status"] == "awaiting_input"
    c.app.state.claude_client.status = ResultStatus.DONE
    r = c.post(f"/api/claude/runs/{rid}/input", json={"answer": "yes"})
    assert r.status_code == 200 and r.json()["status"] == "done"
    r = c.post(f"/api/claude/runs/{rid}/input", json={"answer": "again"})
    assert r.status_code == 409
    assert r.headers["content-type"].startswith("application/problem+json")
    assert c.post(f"/api/claude/runs/{rid}/input", json={"answer": ""}).status_code == 422


def test_cancel(make):
    c = make(Stub(ResultStatus.NEEDS_CLARIFICATION))
    rid = c.post("/api/claude/runs", json={"task_id": 1, "mode": "plan"}).json()["run_id"]
    r = c.post(f"/api/claude/runs/{rid}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "failed"
    assert r.json()["error"] == "cancelled"
    assert c.post(f"/api/claude/runs/{rid}/cancel").status_code == 409


def test_queue_full_409(make):
    c = make(Stub())
    with session_scope() as s:
        s.add(models.ClaudeRun(task_id=1, status="queued", prompt_context={"mode": "plan", "answers": {}}))
    r = c.post("/api/claude/runs", json={"task_id": 1, "mode": "plan"})
    assert r.status_code == 409
    assert r.headers["content-type"].startswith("application/problem+json")


def test_over_budget_429(make):
    c = make(Stub(), TOKEN_WINDOW_BUDGET=100)
    from datetime import datetime, timezone
    with session_scope() as s:
        s.add(models.TokenLedger(ts=datetime.now(timezone.utc).replace(tzinfo=None),
                                 model="m", input_tokens=500, output_tokens=0, source="sim"))
    r = c.post("/api/claude/runs", json={"task_id": 1, "mode": "plan"})
    assert r.status_code == 429
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["status"] == 429 and body["reset_eta"]


def test_default_sim_client(make):
    c = make()
    r = c.post("/api/claude/runs", json={"task_id": 1, "mode": "plan"})
    assert r.status_code == 202
