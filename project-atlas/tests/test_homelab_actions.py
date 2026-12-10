import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app
from backend.services.homelab import SimGitLab

TOML = """
[host]
domain = "lab.example"

[apps.alpha]
title = "Alpha"
gitlab = "grp/alpha"
port = 1
"""


def job(i, name, status):
    return {"id": i, "name": name, "status": status, "web_url": f"http://gl/jobs/{i}"}


def make(tmp_path, gitlab):
    toml = tmp_path / "apps.toml"
    toml.write_text(TOML)
    settings = Settings(
        HOMELAB_APPS_TOML=str(toml), HOMELAB_STATE_DIR=str(tmp_path), GITLAB_TOKEN="",
        _env_file=None,
    )
    app = create_app(settings)
    app.state.gitlab = gitlab
    return TestClient(app)


def test_promote_plays_manual_deploy(tmp_path):
    gl = SimGitLab(jobs=[job(5, "hl:deploy", "manual"), job(6, "test", "success")])
    r = make(tmp_path, gl).post("/api/apps/alpha/actions/promote")
    assert r.status_code == 200
    assert r.json() == {"job_id": 5, "name": "hl:deploy", "status": "pending",
                        "web_url": "http://gl/jobs/5"}
    assert ("play", "grp/alpha", 5) in gl.calls
    assert not any(c[0] == "retry" for c in gl.calls)


def test_rollback_retries_finished_job(tmp_path):
    gl = SimGitLab(jobs=[job(7, "hl:rollback", "success")])
    r = make(tmp_path, gl).post("/api/apps/alpha/actions/rollback")
    assert r.status_code == 200
    assert r.json()["job_id"] == 1007
    assert ("retry", "grp/alpha", 7) in gl.calls
    assert not any(c[0] == "play" for c in gl.calls)


def test_promote_409_when_skipped_missing_or_pipeline_running(tmp_path):
    for gl in (
        SimGitLab(jobs=[job(5, "hl:deploy", "skipped")]),
        SimGitLab(jobs=[job(6, "test", "failed")]),
        SimGitLab(pipeline={"id": 1, "status": "running", "sha": "a"},
                  jobs=[job(5, "hl:deploy", "manual")]),
    ):
        r = make(tmp_path, gl).post("/api/apps/alpha/actions/promote")
        assert r.status_code == 409
        assert r.json()["detail"]
        assert not any(c[0] in ("play", "retry") for c in gl.calls)


def test_running_job_of_same_name_is_409(tmp_path):
    gl = SimGitLab(jobs=[job(8, "hl:backup", "running")])
    assert make(tmp_path, gl).post("/api/apps/alpha/actions/backup").status_code == 409


def test_unknown_app_or_action_is_404(tmp_path):
    c = make(tmp_path, SimGitLab())
    assert c.post("/api/apps/nope/actions/promote").status_code == 404
    assert c.post("/api/apps/alpha/actions/explode").status_code == 404
    assert c.get("/api/apps/nope/jobs/1").status_code == 404
    assert c.get("/api/apps/alpha/jobs/999").status_code == 404


def test_job_endpoint_returns_status_and_last_200_clean_lines(tmp_path):
    lines = [f"line {i}" for i in range(250)]
    lines[249] = "\x1b[32;1mgreen\x1b[0m done"
    lines.insert(100, "section_start:1700000000:step_script\r\x1b[0K")
    lines.append("section_end:1700000001:step_script\r\x1b[0Kafter")
    gl = SimGitLab(jobs=[job(9, "hl:logs", "success")], trace="\n".join(lines))
    r = make(tmp_path, gl).get("/api/apps/alpha/jobs/9")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success" and body["web_url"] == "http://gl/jobs/9"
    out = body["log"].split("\n")
    assert len(out) == 200
    assert out[-1] == "after" and out[-2] == "green done"
    assert "\x1b" not in body["log"] and "section_" not in body["log"]
