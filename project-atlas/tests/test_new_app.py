import re
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app
from backend.services.homelab import SimGitLab

APPS_JS = (Path(__file__).resolve().parents[1] / "frontend" / "static" / "js" / "apps.js"
           ).read_text(encoding="utf-8")
TOML = """
[host]
domain = "lab.example"

[apps.alpha]
title = "Alpha"
gitlab = "grp/alpha"
port = 1
"""


def make(tmp_path, gitlab):
    toml = tmp_path / "apps.toml"
    toml.write_text(TOML)
    settings = Settings(HOMELAB_APPS_TOML=str(toml), HOMELAB_STATE_DIR=str(tmp_path),
                        GITLAB_TOKEN="", _env_file=None)
    app = create_app(settings)
    app.state.gitlab = gitlab
    return TestClient(app)


@pytest.mark.parametrize("name", ["", "a", "Bad", "1abc", "has_underscore", "x" * 32, "a b"])
def test_invalid_name_is_422(tmp_path, name):
    gl = SimGitLab()
    assert make(tmp_path, gl).post("/api/apps/new", json={"name": name}).status_code == 422
    assert not any(c[0] == "create_pipeline" for c in gl.calls)


def test_invalid_port_and_long_brief_are_422(tmp_path):
    c = make(tmp_path, SimGitLab())
    assert c.post("/api/apps/new", json={"name": "beta", "port": 0}).status_code == 422
    assert c.post("/api/apps/new", json={"name": "beta", "port": 70000}).status_code == 422
    assert c.post("/api/apps/new", json={"name": "beta", "brief": "x" * 8001}).status_code == 422
    assert c.post("/api/apps/new", json={"name": "beta", "brief": "x" * 8000}).status_code == 200


def test_existing_app_is_409(tmp_path):
    gl = SimGitLab()
    assert make(tmp_path, gl).post("/api/apps/new", json={"name": "alpha"}).status_code == 409
    assert not any(c[0] == "create_pipeline" for c in gl.calls)


def test_creates_pipeline_with_four_variables_and_plays_job(tmp_path):
    gl = SimGitLab()
    brief = "line one\n$(rm -rf /); `x` \"q\""
    r = make(tmp_path, gl).post("/api/apps/new", json={
        "name": "beta", "title": "Beta App", "port": 8123, "brief": brief})
    assert r.status_code == 200
    assert r.json() == {"pipeline_id": 99, "job_id": 20}
    assert ("create_pipeline", "catana/homelab", "main",
            {"APP_NAME": "beta", "APP_TITLE": "Beta App", "APP_PORT": "8123",
             "APP_BRIEF": brief}) in gl.calls
    assert ("play", "catana/homelab", 20) in gl.calls


def test_optional_fields_default_to_empty_variables(tmp_path):
    gl = SimGitLab()
    make(tmp_path, gl).post("/api/apps/new", json={"name": "beta"})
    call = next(c for c in gl.calls if c[0] == "create_pipeline")
    assert call[3] == {"APP_NAME": "beta", "APP_TITLE": "", "APP_PORT": "", "APP_BRIEF": ""}


def test_missing_job_is_409_and_gitlab_error_is_502(tmp_path):
    gl = SimGitLab(jobs=[{"id": 1, "name": "test", "status": "success"}])
    assert make(tmp_path, gl).post("/api/apps/new", json={"name": "beta"}).status_code == 409

    class Boom(SimGitLab):
        def create_pipeline(self, *a):
            raise httpx.ConnectError("down")

    assert make(tmp_path, Boom()).post("/api/apps/new", json={"name": "beta"}).status_code == 502


def test_job_endpoint_reads_homelab_project(tmp_path):
    gl = SimGitLab(trace="\x1b[0mhello\nworld")
    r = make(tmp_path, gl).get("/api/apps/new/jobs/20")
    assert r.status_code == 200
    assert r.json()["log"] == "hello\nworld"
    assert ("get_job", "catana/homelab", 20) in gl.calls
    assert make(tmp_path, SimGitLab()).get("/api/apps/new/jobs/999").status_code == 404


def test_apps_js_posts_new_app_and_polls_jobs():
    assert "fetch('/api/apps/new'" in APPS_JS
    assert "method: 'POST'" in APPS_JS
    assert re.search(r"/api/apps/new'.*\n?.*'/jobs/'", APPS_JS) or "'/jobs/'" in APPS_JS
    assert "pollJob(null, job.job_id)" in APPS_JS
    assert "innerHTML" not in APPS_JS


def test_reserved_name_new_is_422(tmp_path):
    gl = SimGitLab()
    assert make(tmp_path, gl).post("/api/apps/new", json={"name": "new"}).status_code == 422
