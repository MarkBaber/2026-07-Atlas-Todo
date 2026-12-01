import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.core import database, models
from backend.core.config import Settings
from backend.core.database import session_scope
from backend.main import create_app
from backend.services import token_tracker as tt

SCHEMA = json.loads(
    (Path(__file__).parent.parent / "contracts/schemas/token_ledger.json").read_text()
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'api.db'}")
    database.reset_engine()
    models.Base.metadata.create_all(database.get_engine())
    yield TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    database.reset_engine()


def _seed():
    now = datetime.now(timezone.utc)
    with session_scope() as s:
        tt.record(s, "m", 10, 5, ts=now - timedelta(hours=1))
        tt.record(s, "m", 20, 5, ts=now - timedelta(minutes=10), source="sim")
        tt.record(s, "m", 999, 1, ts=now - timedelta(hours=9))
    return now


def test_status_empty(client):
    r = client.get("/api/tokens/status")
    assert r.status_code == 200
    body = r.json()
    assert body["window_usage"] == 0
    assert body["reset_eta"] is None
    assert body["remaining"] == body["budget"]
    assert r.headers["X-Atlas-Estimate"] == "true"


def test_status_window_math(client):
    _seed()
    body = client.get("/api/tokens/status").json()
    assert set(body) == {"window_usage", "budget", "remaining", "reset_eta", "burn_rate"}
    assert body["window_usage"] == 40  # 9h-old row is outside the window
    assert body["remaining"] == body["budget"] - 40
    assert body["reset_eta"] is not None and body["burn_rate"] > 0


def test_ledger_rows_match_contract_schema(client):
    _seed()
    r = client.get("/api/tokens/ledger")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 3
    for row in rows:
        jsonschema.validate(row, SCHEMA)
    assert [x["ts"] for x in rows] == sorted(x["ts"] for x in rows)
    assert r.headers["X-Atlas-Estimate"] == "true"


def test_ledger_since_filter_and_validation(client):
    now = _seed()
    since = (now - timedelta(hours=2)).isoformat()
    rows = client.get("/api/tokens/ledger", params={"since": since}).json()
    assert len(rows) == 2
    r = client.get("/api/tokens/ledger", params={"since": "garbage"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


def test_estimate_semantics_documented(client):
    spec = client.get("/openapi.json").json()["paths"]
    for p in ("/api/tokens/status", "/api/tokens/ledger"):
        assert "estimated" in spec[p]["get"]["description"]
