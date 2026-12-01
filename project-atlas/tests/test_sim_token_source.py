from sqlalchemy import select

from backend.core import database, models
from backend.core.database import session_scope
from backend.sim import sim_token_source as sts


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sim.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())


def test_enabled_emits_sim_rows(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    with session_scope() as s:
        rows = sts.emit(s, 3, enabled=True, seed=1)
        assert len(rows) == 3
    with session_scope() as s:
        got = s.execute(select(models.TokenLedger)).scalars().all()
        assert len(got) == 3
        assert {r.source for r in got} == {"sim"}
    database.reset_engine()


def test_disabled_has_no_effect(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    with session_scope() as s:
        assert sts.emit(s, 3, enabled=False) == []
    with session_scope() as s:
        assert s.execute(select(models.TokenLedger)).scalars().all() == []
    database.reset_engine()


def test_defaults_to_sim_mode_setting(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    monkeypatch.setenv("SIM_MODE", "false")
    with session_scope() as s:
        assert sts.emit(s, 2) == []
    database.reset_engine()
