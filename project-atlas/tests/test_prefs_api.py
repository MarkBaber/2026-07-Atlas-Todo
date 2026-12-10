import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.core import database, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app

SD = Path(__file__).parent.parent / "contracts/schemas"
load = lambda n: json.loads((SD / n).read_text())


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'p.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def test_prefs_defaults_and_patch(client):
    r = client.get("/api/prefs")
    assert r.status_code == 200
    jsonschema.validate(r.json(), load("prefs.json"))
    assert r.json()["notifications"] == dict.fromkeys(
        ("streak_at_risk", "reset", "run_finished", "badge"), True
    )
    r = client.patch("/api/prefs", json={"notifications": {"badge": False}, "token_budget": 5})
    assert r.status_code == 200
    jsonschema.validate(r.json(), load("prefs.json"))
    client.patch("/api/prefs", json={"notifications": {"reset": False}, "scan_roots": ["/a"]})
    body = client.get("/api/prefs").json()
    assert body["notifications"]["badge"] is False and body["notifications"]["reset"] is False
    assert body["notifications"]["run_finished"] is True
    assert body["token_budget"] == 5 and body["scan_roots"] == ["/a"]
    with session_scope() as s:
        assert s.get(models.UserPrefs, 1).data["notifications"]["badge"] is False


@pytest.mark.parametrize(
    "bad",
    [{}, {"x": 1}, {"token_budget": 0}, {"notifications": {"x": True}}, {"gamification_enabled": "maybe"}],
)
def test_prefs_strict(client, bad):
    assert client.patch("/api/prefs", json=bad).status_code == 422


def test_correction_appends_audited_row(client):
    client.post("/api/tokens/ledger/correction", json={"delta": 50, "reason": "seed"})
    r = client.post("/api/tokens/ledger/correction", json={"delta": -30, "reason": "fix"})
    assert r.status_code == 201
    jsonschema.validate(r.json(), load("token_ledger.json"))
    assert r.json()["source"] == "correction" and r.json()["input_tokens"] == -30
    rows = client.get("/api/tokens/ledger").json()
    assert [x["input_tokens"] for x in rows] == [50, -30]
    assert [x["model"] for x in rows] == ["seed", "fix"]
    assert client.get("/api/tokens/status").json()["window_usage"] == 20


@pytest.mark.parametrize(
    "bad", [{"delta": 0, "reason": "r"}, {"delta": 1}, {"delta": 1, "reason": ""}, {"delta": 1, "reason": "r", "x": 1}]
)
def test_correction_strict(client, bad):
    assert client.post("/api/tokens/ledger/correction", json=bad).status_code == 422


def test_correction_schema():
    s = load("token_correction.json")
    jsonschema.validate({"delta": -1, "reason": "r"}, s)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"delta": 0, "reason": "r"}, s)
