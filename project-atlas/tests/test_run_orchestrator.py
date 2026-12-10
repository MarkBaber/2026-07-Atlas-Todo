"""CL-03: run orchestrator lifecycle, persistence, events, queue depth 1."""
import pytest

from backend.core import database, events, models
from backend.core.database import session_scope
from backend.core.models import Project, Task
from backend.services.claude_client import ClaudeRunResult, ResultStatus
from backend.services.run_orchestrator import (
    InvalidTransition, QueueFull, RunOrchestrator,
)
from backend.sim.sim_claude_client import SimClaudeClient


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'run.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    database.init_db()
    with session_scope() as s:
        p = Project(name="p", slug="p")
        s.add(p)
        s.flush()
        s.add(Task(project_id=p.id, title="t"))
    yield
    database.reset_engine()


def _statuses(s):
    return [e.payload["status"] for e in events.query(s, "claude_run")]


def test_done_lifecycle(db):
    orch = RunOrchestrator(SimClaudeClient())
    with session_scope() as s:
        run = orch.submit(s, 1)
        assert run.status == "queued"
        orch.process_next(s)
        assert run.status == "done" and run.result["status"] == "done"
        assert run.started_at and run.finished_at
        assert _statuses(s) == ["queued", "running", "done"]
        assert orch.process_next(s) is None


def test_queue_depth_one(db):
    orch = RunOrchestrator(SimClaudeClient())
    with session_scope() as s:
        orch.submit(s, 1)
        with pytest.raises(QueueFull):
            orch.submit(s, 1)
        orch.process_next(s)
        orch.submit(s, 1)  # slot freed


def test_awaiting_input_then_resume(db):
    class Clarify:
        def __init__(self):
            self.calls = []

        def run(self, req):
            self.calls.append(req)
            if not req.context["answers"]:
                return SimClaudeClient().run(req.__class__("SIM-CLARIFY", req.mode, req.prompt))
            return ClaudeRunResult(ResultStatus.DONE, req.task_id, "ok")

    client = Clarify()
    orch = RunOrchestrator(client)
    with session_scope() as s:
        run = orch.submit(s, 1)
        orch.process_next(s)
        assert run.status == "awaiting_input" and run.finished_at is None
        orch.submit(s, 1)  # awaiting run does not occupy the queue
        orch.resume(s, run.id, {"q1": "yes"})
        assert run.status == "done"
        assert client.calls[-1].context["answers"] == {"q1": "yes"}
        with pytest.raises(InvalidTransition):
            orch.resume(s, run.id, {})
        assert _statuses(s)[:5] == ["queued", "running", "awaiting_input", "queued", "running"]


def test_failed_result_and_client_exception(db):
    with session_scope() as s:
        orch = RunOrchestrator(SimClaudeClient(error_rate=1.0))
        run = orch.submit(s, 1)
        orch.process_next(s)
        assert run.status == "failed" and run.error == "simulated error"

        class Boom:
            def run(self, req):
                raise RuntimeError("boom")

        run2 = RunOrchestrator(Boom()).submit(s, 1)
        RunOrchestrator(Boom()).process_next(s)
        assert run2.status == "failed" and run2.error == "boom"
        assert _statuses(s)[-1] == "failed"


# --- TK-03: budget precheck ---
from backend.core.config import Settings
from backend.services import token_tracker
from backend.services.run_orchestrator import OverBudget


def _orch():
    return RunOrchestrator(SimClaudeClient(), Settings(TOKEN_WINDOW_BUDGET=1000, TOKEN_WINDOW_HOURS=5))


def _use(s, n):
    token_tracker.record(s, "m", n, 0)


def test_below_80_no_warning(db):
    with session_scope() as s:
        _use(s, 799)
        _orch().submit(s, 1)
        assert events.query(s, "budget_warning") == []


def test_warn_at_80(db):
    with session_scope() as s:
        _use(s, 800)
        assert _orch().submit(s, 1).status == "queued"
        (e,) = events.query(s, "budget_warning")
        assert e.payload["percent"] == 80 and e.payload["override"] is False


def test_block_at_100_with_reset_eta(db):
    with session_scope() as s:
        _use(s, 1000)
        with pytest.raises(OverBudget) as ei:
            _orch().submit(s, 1)
        assert ei.value.reset_eta is not None
        assert events.query(s, "claude_run") == []


def test_override_allows_at_100(db):
    with session_scope() as s:
        _use(s, 1000)
        assert _orch().submit(s, 1, override=True).status == "queued"
        assert events.query(s, "budget_warning")[0].payload["override"] is True
