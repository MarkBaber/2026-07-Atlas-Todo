from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
APPS_JS = (FRONTEND / "static" / "js" / "apps.js").read_text(encoding="utf-8")


@pytest.fixture
def client():
    settings = Settings(SIM_MODE=True, ANTHROPIC_API_KEY="", _env_file=None)
    # Entering the client runs startup, which mounts the frontend.
    with TestClient(create_app(settings), raise_server_exceptions=False) as c:
        yield c


def test_root_falls_back_to_legacy_apps_page_without_spa_build(client, monkeypatch, tmp_path):
    monkeypatch.setattr("backend.main.SPA_DIR", tmp_path / "missing")
    r = client.get("/", follow_redirects=True)
    assert r.status_code == 200
    assert "static/js/apps.js" in r.text
    assert r.url.path == "/apps.html"


def test_root_redirects_to_spa_when_built(monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>spa</title>")
    monkeypatch.setattr("backend.main.SPA_DIR", dist)
    settings = Settings(SIM_MODE=True, ANTHROPIC_API_KEY="", _env_file=None)
    with TestClient(create_app(settings), raise_server_exceptions=False) as c:
        r = c.get("/", follow_redirects=False)
        assert r.status_code in (302, 307)
        assert r.headers["location"] == "/app/"
        assert "spa" in c.get("/app/").text
        # legacy pages stay reachable under their own URLs
        assert "static/js/apps.js" in c.get("/apps.html").text
        assert c.get("/index.html").status_code == 200


def test_page_script_and_index_are_served(client):
    c = client
    assert c.get("/static/js/apps.js").status_code == 200
    assert c.get("/index.html").status_code == 200


def test_api_keeps_precedence_and_problem_json(client):
    c = client
    assert c.get("/api/apps").status_code == 200
    r = c.get("/api/nope")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")


def test_apps_js_calls_api_and_polls_jobs():
    assert "/api/apps'" in APPS_JS
    assert "/actions/" in APPS_JS
    assert "/jobs/" in APPS_JS
    assert "JOB_POLL_MS = 3000" in APPS_JS
    assert "APPS_REFRESH_MS = 30000" in APPS_JS
    assert "window.confirm" in APPS_JS
