import pytest
from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.models import (
    Achievement,
    Base,
    ClaudeRun,
    Event,
    Project,
    Tag,
    Task,
    TodoFile,
    TokenLedger,
    UserPrefs,
    XpState,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def _project(slug="p"):
    return Project(name="P", slug=slug)


def test_tables_and_indexes(session):
    insp = inspect(session.bind)
    assert {
        "project", "tag", "project_tag", "task_tag", "task", "todo_file",
        "conflict", "event", "achievement", "xp_state", "claude_run",
        "token_ledger", "user_prefs",
    } <= set(insp.get_table_names())
    idx = {i["name"] for t in ("task", "event", "token_ledger", "project")
           for i in insp.get_indexes(t)}
    assert {"ix_task_project_status", "ix_task_source_ref", "ix_event_type_ts",
            "ix_token_ledger_ts", "ix_project_slug", "ix_project_status"} <= idx


def test_round_trip_and_cascade(session):
    p = _project()
    t = Task(title="t", project=p)
    r = ClaudeRun(task=t, prompt_context={"a": 1}, result={"ok": True})
    session.add_all([p, t, r])
    session.commit()
    session.add(TokenLedger(run_id=r.id, model="m", input_tokens=1, output_tokens=2))
    session.commit()
    got = session.scalars(select(ClaudeRun)).one()
    assert got.status == "queued" and got.result == {"ok": True}
    assert got.task.project.slug == "p"
    session.delete(p)
    session.commit()
    for model in (Task, ClaudeRun, TokenLedger):
        assert session.scalars(select(model)).first() is None


def test_unique_keys(session):
    session.add_all([_project("a"), _project("a")])
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    session.add_all([Tag(name="x"), Tag(name="x")])
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    session.add(Event(type="e"))
    session.flush()
    session.add_all([Achievement(key="k"), Achievement(key="k")])
    with pytest.raises(IntegrityError):
        session.commit()


def test_todo_file_path_unique(session):
    p = _project()
    session.add(p)
    session.flush()
    session.add_all([TodoFile(project_id=p.id, path="/a", content_hash="h"),
                     TodoFile(project_id=p.id, path="/a", content_hash="h")])
    with pytest.raises(IntegrityError):
        session.commit()


def test_invalid_status_rejected(session):
    session.add(Project(name="P", slug="s", status="bogus"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_singletons_and_event_payload(session):
    session.add_all([XpState(), UserPrefs(data={"theme": "dark"}),
                     Event(type="task_created", payload={"x": [1]})])
    session.commit()
    assert session.get(XpState, 1).total_xp == 0
    assert session.get(UserPrefs, 1).data == {"theme": "dark"}
    assert session.scalars(select(Event)).one().payload == {"x": [1]}
    session.add(XpState(id=2))
    with pytest.raises(IntegrityError):
        session.commit()
