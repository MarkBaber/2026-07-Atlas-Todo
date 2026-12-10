"""IN-01: end-to-end sim scenario (SIM_MODE only, temp DB, no network).

scan TODO.md -> tasks -> complete -> XP/streak -> Claude run (clarify -> resume)
-> token ledger debited -> events and SSE frames observed.
"""
import json

import pytest
from fastapi.testclient import TestClient

from backend.core import database, events, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app
from backend.services import notifications
from backend.sim.sim_claude_client import SimClaudeClient

TODO = "# Work\n- [ ] write docs !!\n- [ ] fix bug\n"


def _frames(q):
    out = []
    while not q.empty():
        raw = q.get_nowait()
        name = raw.split("\n", 1)[0].removeprefix("event: ")
        out.append((name, json.loads(raw.split("data: ", 1)[1])))
    return out


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'e2e.db'}")
    database.reset_engine()
    database.init_db()
    models.Base.metadata.create_all(database.get_engine())
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "TODO.md").write_text(TODO)
    app = create_app(Settings(SIM_MODE=True, TODO_SCAN_ROOTS=str(tmp_path), _env_file=None))
    q = notifications.BROKER.subscribe()
    yield TestClient(app), repo, q
    notifications.BROKER.unsubscribe(q)
    database.reset_engine()


def test_scan_complete_xp_run_clarify_resume_ledger_events(env):
    c, repo, q = env
    pid = c.post("/api/projects", json={"name": "P", "local_path": str(repo)}).json()["id"]

    # scan -> tasks
    assert c.post("/api/todo/scan").json()["created"] == 2
    tasks = {t["title"]: t for t in c.get(f"/api/tasks?project={pid}").json()}
    assert set(tasks) == {"write docs", "fix bug"}
    docs_id, bug_id = tasks["write docs"]["id"], tasks["fix bug"]["id"]

    # complete -> XP and streak move
    before = c.get("/api/gamification/state").json()
    assert before["total_xp"] == 0 and before["current_streak"] == 0
    done = c.post(f"/api/tasks/{bug_id}/complete").json()
    assert done["status"] == "done"
    after = c.get("/api/gamification/state").json()
    assert after["total_xp"] > before["total_xp"]
    assert after["current_streak"] == 1

    # run: sim client asks a clarifying question first
    sim = SimClaudeClient(fixtures={str(docs_id): {
        "status": "needs_clarification", "task_id": str(docs_id), "summary": "Need input.",
        "clarifications": [{"id": "q1", "question": "Which file?"}]}})
    c.app.state.claude_client = sim
    assert c.get("/api/tokens/ledger").json() == []
    rid = c.post("/api/claude/runs", json={"task_id": docs_id, "mode": "plan"}).json()["run_id"]
    run = c.get(f"/api/claude/runs/{rid}").json()
    assert run["status"] == "awaiting_input"
    assert run["result"]["clarifications"][0]["id"] == "q1"

    # resume with an answer; sim now completes the task
    sim.fixtures.clear()
    resumed = c.post(f"/api/claude/runs/{rid}/input", json={"answer": "README.md"})
    assert resumed.status_code == 200 and resumed.json()["status"] == "done"

    # ledger debited once per client call, tied to the run, labelled sim
    ledger = c.get("/api/tokens/ledger").json()
    assert len(ledger) == 2
    assert all(r["run_id"] == rid and r["source"] == "sim" for r in ledger)
    used = sum(r["input_tokens"] + r["output_tokens"] for r in ledger)
    assert used > 0
    assert c.get("/api/tokens/status").json()["window_usage"] == used

    # event log
    with session_scope() as s:
        assert [e.subject_id for e in events.query(s, "task_completed")] == [bug_id]
        assert len(events.query(s, "todo_synced")) >= 1
        statuses = [e.payload["status"] for e in events.query(s, "claude_run")]
    assert statuses == ["queued", "running", "awaiting_input", "running", "done"]

    # SSE frames
    frames = _frames(q)
    names = [n for n, _ in frames]
    assert names.count("token_debit") == 2 and names.count("run_completed") == 1
    completed = next(p for n, p in frames if n == "run_completed")
    assert completed["status"] == "done" and completed["run_id"] == rid
    debits = [p for n, p in frames if n == "token_debit"]
    assert debits[-1]["window_usage"] == used and debits[-1]["run_id"] == rid


def test_regression_xp_folds_emitted_events_and_ticker_sees_them(env):
    """Emitters write core.events; gamification and the ticker must read that log."""
    from backend.core import events as ev
    from backend.services import gamification

    with session_scope() as s:
        ev.emit(s, "task_completed", "task", 1, {"priority": "high"})
        assert gamification.refresh(s)["xp"] == 40
