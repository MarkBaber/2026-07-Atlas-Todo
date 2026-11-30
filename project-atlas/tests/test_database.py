import pytest
from sqlalchemy import Column, Integer, String, inspect, select

from backend.core import database
from backend.core.database import Base, init_db, session_scope


class Thing(Base):
    __tablename__ = "test_things"
    id = Column(Integer, primary_key=True)
    name = Column(String)


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    database.reset_engine()
    yield url
    database.reset_engine()


def test_database_url_respected(tmp_db):
    assert database.get_database_url() == tmp_db
    assert str(database.get_engine().url) == tmp_db


def test_create_all_bootstrap(tmp_db):
    init_db()
    assert "test_things" in inspect(database.get_engine()).get_table_names()


def test_session_commits(tmp_db):
    init_db()
    with session_scope() as s:
        s.add(Thing(name="a"))
    with session_scope() as s:
        assert s.scalars(select(Thing.name)).all() == ["a"]


def test_session_rolls_back_on_error(tmp_db):
    init_db()
    with pytest.raises(RuntimeError):
        with session_scope() as s:
            s.add(Thing(name="b"))
            s.flush()
            raise RuntimeError
    with session_scope() as s:
        assert s.scalars(select(Thing)).all() == []
