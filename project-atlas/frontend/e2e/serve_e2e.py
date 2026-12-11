"""Live server for the Playwright tests: SIM_MODE, seeded DB, sim GitLab, canned homelab inventory.

Run from project-atlas/:  uv run --no-project --with-requirements requirements.txt \
    python frontend/e2e/serve_e2e.py --port 8100 [--workdir DIR]
Not a pytest module (name does not start with test_).
"""
import argparse
import json
import os
import socket
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def build(workdir: Path, port: int):
    from backend.core.config import Settings

    closed = socket.socket()
    closed.bind(("127.0.0.1", 0))
    dead_port = closed.getsockname()[1]
    closed.close()

    state = workdir / "state"
    state.mkdir(parents=True, exist_ok=True)
    (workdir / "apps.toml").write_text(
        f"""
[host]
domain = "lab.example"
tailnet_ip = "100.1.2.3"
gitlab_url = "http://gl"

[apps.atlas]
title = "Atlas"
description = "Homelab front door"
gitlab = "catana/atlas"
port = {port}
public_url = "https://atlas.example.org"

[apps.cradle]
title = "CRADLE"
description = "Newborn tracker"
gitlab = "catana/cradle"
port = {dead_port}

[apps.foundry]
title = "Foundry"
description = "A build farm with no catalogue entry, so its hero is generated."
gitlab = "catana/foundry"
port = {port}
"""
    )
    hist = [
        {"at": f"2026-12-0{i}T09:00:00Z", "action": "deploy", "sha": f"{i}{SHA[1:]}", "result": "ok"} for i in range(1, 5)
    ]
    for name in ("atlas", "cradle", "foundry"):
        (state / f"{name}.json").write_text(
            json.dumps({"current": hist[-1]["sha"], "previous": hist[-2]["sha"], "history": hist})
        )
    return Settings(
        SIM_MODE=True,
        ANTHROPIC_API_KEY="",
        DATABASE_URL=f"sqlite:///{workdir}/atlas-e2e.db",
        HOMELAB_APPS_TOML=str(workdir / "apps.toml"),
        HOMELAB_STATE_DIR=str(state),
        GITLAB_TOKEN="",
        _env_file=None,
    )


def make_clients(app):
    from backend.services.claude_client import ClaudeRunResult, Clarification, ResultStatus, TestsReport
    from backend.services.homelab import SimGitLab
    from backend.sim.sim_claude_client import SimClaudeClient

    class ClarifyThenDone(SimClaudeClient):
        """First run asks a question; once an answer is in the request it finishes."""

        def run(self, request):
            note = "sim"
            self.last_tokens = (1200, 800)
            if "answer" not in (request.context or {}).get("answers", {}):
                return ClaudeRunResult(
                    ResultStatus.NEEDS_CLARIFICATION, request.task_id, "Need input.",
                    clarifications=[Clarification("q1", "Which environment should the plan target?", ["staging", "production"])],
                    token_note=note,
                )
            ans = request.context["answers"]["answer"]
            return ClaudeRunResult(
                ResultStatus.DONE, request.task_id, f"Plan ready for {ans}.", changes=[],
                tests=TestsReport([], "passed"), token_note=note,
            )

    class FinishingGitLab(SimGitLab):
        """Played or retried jobs finish successfully, so the UI can follow them to completion."""

        def play_job(self, project, job_id):
            job = self._find(job_id)
            if job:
                job["status"] = "success"
            return super().play_job(project, job_id)

        def retry_job(self, project, job_id):
            old = self._find(job_id) or {"id": job_id, "name": "hl:action"}
            new = {**old, "id": job_id + 1000, "status": "success", "web_url": f"http://gitlab.sim/jobs/{job_id + 1000}"}
            self.jobs.append(new)
            return super().retry_job(project, job_id)

    gl = FinishingGitLab(trace="Running hl:action\nDeploying...\nDone.")
    app.state.gitlab = gl
    app.state.claude_client = ClarifyThenDone()


def seed(settings):
    from fastapi.testclient import TestClient
    from backend.main import create_app

    with TestClient(create_app(settings)) as c:
        if c.get("/api/projects").json():
            return
        p1 = c.post("/api/projects", json={"name": "Home Lab Tooling", "slug": "home-lab-tooling"}).json()
        p2 = c.post("/api/projects", json={"name": "Garden Planner", "slug": "garden-planner"}).json()
        c.post("/api/projects", json={"name": "Read the Backlog", "slug": "read-the-backlog", "progress_override": 40})
        ids = []
        for title, prio in [("Write the migration plan", "high"), ("Wire up backups", "med"), ("Tidy the compose files", "low"), ("Document the runbook", "low")]:
            ids.append(c.post("/api/tasks", json={"project_id": p1["id"], "title": title, "priority": prio}).json()["id"])
        for title in ("Order seeds", "Build raised beds"):
            tid = c.post("/api/tasks", json={"project_id": p2["id"], "title": title}).json()["id"]
            c.post(f"/api/tasks/{tid}/complete")
        c.post(f"/api/tasks/{ids[3]}/complete")
        # Warm the XP row: two concurrent first refreshes (state + achievements) race on
        # xp_state.id in the backend (pre-existing); not this task's concern.
        c.get("/api/gamification/state")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--workdir", default="")
    a = ap.parse_args()
    workdir = Path(a.workdir) if a.workdir else Path(tempfile.mkdtemp(prefix="atlas-e2e-"))
    workdir.mkdir(parents=True, exist_ok=True)
    db = workdir / "atlas-e2e.db"
    if db.exists():
        db.unlink()
    settings = build(workdir, a.port)
    os.environ["DATABASE_URL"] = settings.DATABASE_URL
    seed(settings)

    import uvicorn
    from backend.main import create_app

    app = create_app(settings)
    make_clients(app)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
