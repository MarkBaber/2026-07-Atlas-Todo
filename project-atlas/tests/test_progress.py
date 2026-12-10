import pytest

from backend.core import database, models
from backend.core.database import session_scope
from backend.core.progress import progress_of, project_progress


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'p.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield
    database.reset_engine()


def _project(session, slug, override=None, statuses=()):
    p = models.Project(name=slug, slug=slug, progress_override=override)
    session.add(p)
    session.flush()
    for i, s in enumerate(statuses):
        session.add(models.Task(project_id=p.id, title=f"t{i}", status=s))
    session.flush()
    return p


def test_pure_function():
    assert progress_of(0, 0) == 0.0
    assert progress_of(1, 4) == 25.0
    assert progress_of(1, 3) == 33.33
    assert progress_of(1, 4, override=90) == 90.0
    assert progress_of(0, 0, override=0) == 0.0


def test_zero_task_project(db):
    with session_scope() as s:
        assert project_progress(s, _project(s, "empty")) == 0.0


def test_done_over_total_excludes_archived(db):
    with session_scope() as s:
        p = _project(s, "a", statuses=["done", "done", "todo", "doing", "archived"])
        assert project_progress(s, p) == 50.0


def test_override_honored(db):
    with session_scope() as s:
        p = _project(s, "b", override=75, statuses=["todo", "todo"])
        assert project_progress(s, p) == 75.0
        z = _project(s, "c", override=0, statuses=["done"])
        assert project_progress(s, z) == 0.0
