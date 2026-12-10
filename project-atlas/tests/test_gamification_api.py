import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.core import database, events, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app

SCHEMA = json.loads(
    (Path(__file__).parent.parent / "contracts/schemas/achievement.json").read_text()
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'gm.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    database.init_db()  # the emitted-event log (`events`) lives on database.Base
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def test_empty(client):
    r = client.get("/api/gamification/state")
    assert r.status_code == 200
    assert r.json() == {
        "total_xp": 0,
        "level": 0,
        "current_streak": 0,
        "longest_streak": 0,
        "last_active_date": None,
    }
    assert client.get("/api/gamification/achievements").json() == []


def test_state_and_achievements_idempotent(client):
    with session_scope() as s:
        s.add(models.Event(type="task_completed", payload={"priority": "high"}))
    st = client.get("/api/gamification/state").json()
    assert st["total_xp"] == 40
    assert st["current_streak"] == 1
    for _ in range(2):
        a = client.get("/api/gamification/achievements").json()
        assert [x["key"] for x in a] == ["first_blood"]
        jsonschema.validate(a[0], SCHEMA)
