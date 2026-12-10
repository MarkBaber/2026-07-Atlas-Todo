# Homelab inventory: apps.toml + deploy records + live health + GitLab facts.
import json
import re
import tomllib
from pathlib import Path
from typing import Optional, Protocol
from urllib.parse import quote

import httpx

from backend.core.config import Settings

HEALTH_TIMEOUT = 3.0
HISTORY_LIMIT = 5
LOG_LINES = 200

# action -> hl:* job name
ACTION_JOBS = {
    "promote": "hl:deploy",
    "rollback": "hl:rollback",
    "backup": "hl:backup",
    "logs": "hl:logs",
}
ACTIVE_JOB = {"created", "pending", "running", "preparing", "waiting_for_resource", "scheduled"}
ACTIVE_PIPELINE = ACTIVE_JOB

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_SECTION = re.compile(r"section_(?:start|end):\d+:[\w.\-]+(?:\[[^\]]*\])?\r?")


class HomelabError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


class GitLab(Protocol):
    def latest_pipeline(self, project: str) -> Optional[dict]: ...

    def commits_ahead(self, project: str, deployed_sha: str) -> Optional[int]: ...

    def pipeline_jobs(self, project: str, pipeline_id: int) -> list[dict]: ...

    def play_job(self, project: str, job_id: int) -> dict: ...

    def retry_job(self, project: str, job_id: int) -> dict: ...

    def get_job(self, project: str, job_id: int) -> Optional[dict]: ...

    def job_trace(self, project: str, job_id: int) -> str: ...


class SimGitLab:
    """Canned answers used when no GITLAB_TOKEN is configured; records calls."""

    def __init__(
        self,
        pipeline: Optional[dict] = None,
        jobs: Optional[list[dict]] = None,
        trace: str = "",
    ):
        self.pipeline = pipeline if pipeline is not None else {
            "id": 1, "status": "success", "sha": "0" * 40}
        self.jobs = jobs if jobs is not None else [
            {"id": 10 + i, "name": n, "status": "manual" if n != "hl:rollback" else "success",
             "web_url": f"http://gitlab.sim/jobs/{10 + i}"}
            for i, n in enumerate(ACTION_JOBS.values())
        ]
        self.trace = trace
        self.calls: list[tuple] = []

    def pipeline_jobs(self, project: str, pipeline_id: int) -> list[dict]:
        self.calls.append(("pipeline_jobs", project, pipeline_id))
        return [dict(j) for j in self.jobs]

    def _find(self, job_id: int) -> Optional[dict]:
        return next((j for j in self.jobs if j["id"] == job_id), None)

    def play_job(self, project: str, job_id: int) -> dict:
        self.calls.append(("play", project, job_id))
        return {**(self._find(job_id) or {"id": job_id}), "status": "pending"}

    def retry_job(self, project: str, job_id: int) -> dict:
        self.calls.append(("retry", project, job_id))
        return {**(self._find(job_id) or {"id": job_id}), "id": job_id + 1000, "status": "pending"}

    def get_job(self, project: str, job_id: int) -> Optional[dict]:
        self.calls.append(("get_job", project, job_id))
        return self._find(job_id)

    def job_trace(self, project: str, job_id: int) -> str:
        self.calls.append(("trace", project, job_id))
        return self.trace

    def latest_pipeline(self, project: str) -> Optional[dict]:
        return dict(self.pipeline)

    def commits_ahead(self, project: str, deployed_sha: str) -> Optional[int]:
        return 2


class HttpGitLab:
    def __init__(self, base_url: str, token: str, client: Optional[httpx.Client] = None):
        self.base = base_url.rstrip("/") + "/api/v4"
        self.client = client or httpx.Client(
            headers={"PRIVATE-TOKEN": token}, timeout=HEALTH_TIMEOUT
        )

    @staticmethod
    def _pid(project: str) -> str:
        return quote(project, safe="")

    def latest_pipeline(self, project: str) -> Optional[dict]:
        try:
            r = self.client.get(
                f"{self.base}/projects/{self._pid(project)}/pipelines",
                params={"ref": "main", "per_page": 1},
            )
            r.raise_for_status()
            rows = r.json()
            if not rows:
                return None
            p = rows[0]
            return {"id": p.get("id"), "status": p.get("status"), "sha": p.get("sha")}
        except Exception:
            return None

    def commits_ahead(self, project: str, deployed_sha: str) -> Optional[int]:
        try:
            r = self.client.get(
                f"{self.base}/projects/{self._pid(project)}/repository/compare",
                params={"from": deployed_sha, "to": "main"},
            )
            r.raise_for_status()
            return len(r.json().get("commits", []))
        except Exception:
            return None

    def pipeline_jobs(self, project: str, pipeline_id: int) -> list[dict]:
        r = self.client.get(
            f"{self.base}/projects/{self._pid(project)}/pipelines/{pipeline_id}/jobs",
            params={"per_page": 100},
        )
        r.raise_for_status()
        return r.json()

    def play_job(self, project: str, job_id: int) -> dict:
        r = self.client.post(f"{self.base}/projects/{self._pid(project)}/jobs/{job_id}/play")
        r.raise_for_status()
        return r.json()

    def retry_job(self, project: str, job_id: int) -> dict:
        r = self.client.post(f"{self.base}/projects/{self._pid(project)}/jobs/{job_id}/retry")
        r.raise_for_status()
        return r.json()

    def get_job(self, project: str, job_id: int) -> Optional[dict]:
        r = self.client.get(f"{self.base}/projects/{self._pid(project)}/jobs/{job_id}")
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def job_trace(self, project: str, job_id: int) -> str:
        r = self.client.get(f"{self.base}/projects/{self._pid(project)}/jobs/{job_id}/trace")
        r.raise_for_status()
        return r.text


def make_gitlab(settings: Settings) -> GitLab:
    if settings.GITLAB_TOKEN:
        return HttpGitLab(settings.GITLAB_URL, settings.GITLAB_TOKEN)
    return SimGitLab()


def probe_health(port: int) -> str:
    try:
        r = httpx.get(
            f"http://127.0.0.1:{port}/", timeout=HEALTH_TIMEOUT, follow_redirects=False
        )
    except Exception:
        return "down"
    return "error" if r.status_code >= 500 else "up"


def _read_record(state_dir: str, name: str) -> dict:
    try:
        data = json.loads((Path(state_dir) / f"{name}.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def list_apps(settings: Settings, gitlab: Optional[GitLab] = None) -> list[dict]:
    try:
        with open(settings.HOMELAB_APPS_TOML, "rb") as f:
            cfg = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return []
    gitlab = gitlab or make_gitlab(settings)
    domain = cfg.get("host", {}).get("domain", "")
    out = []
    for name, app in cfg.get("apps", {}).items():
        rec = _read_record(settings.HOMELAB_STATE_DIR, name)
        history = rec.get("history") or []
        current = rec.get("current")
        deployed_at = None
        for h in reversed(history):
            if h.get("sha") == current and h.get("result", "ok") != "failed":
                deployed_at = h.get("at")
                break
        project = app.get("gitlab")
        pipeline = gitlab.latest_pipeline(project) if project else None
        behind = gitlab.commits_ahead(project, current) if project and current else None
        out.append(
            {
                "name": name,
                "title": app.get("title", name),
                "description": app.get("description", ""),
                "url": f"https://{name}.{domain}",
                "public_url": app.get("public_url"),
                "health": probe_health(app["port"]) if "port" in app else "down",
                "deployed": {
                    "sha": current,
                    "previous": rec.get("previous"),
                    "at": deployed_at,
                },
                "main": {
                    "sha": (pipeline or {}).get("sha"),
                    "behind": behind,
                    "pipeline_id": (pipeline or {}).get("id"),
                    "pipeline_status": (pipeline or {}).get("status"),
                },
                "history": history[-HISTORY_LIMIT:],
            }
        )
    return out


def _app_project(settings: Settings, name: str) -> str:
    try:
        with open(settings.HOMELAB_APPS_TOML, "rb") as f:
            cfg = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        cfg = {}
    app = cfg.get("apps", {}).get(name)
    if app is None or not app.get("gitlab"):
        raise HomelabError(404, f"App '{name}' not found.")
    return app["gitlab"]


def _job_view(job: dict) -> dict:
    return {
        "job_id": job.get("id"),
        "name": job.get("name"),
        "status": job.get("status"),
        "web_url": job.get("web_url"),
    }


def run_action(
    settings: Settings, name: str, action: str, gitlab: Optional[GitLab] = None
) -> dict:
    job_name = ACTION_JOBS.get(action)
    if job_name is None:
        raise HomelabError(404, f"Unknown action '{action}'.")
    project = _app_project(settings, name)
    gitlab = gitlab or make_gitlab(settings)
    try:
        pipeline = gitlab.latest_pipeline(project)
        if not pipeline:
            raise HomelabError(409, "No pipeline found on main.")
        if action == "promote" and pipeline.get("status") in ACTIVE_PIPELINE:
            raise HomelabError(409, "The latest main pipeline is still running.")
        jobs = [j for j in gitlab.pipeline_jobs(project, pipeline["id"]) if j.get("name") == job_name]
        job = jobs[0] if jobs else None
        if job is None:
            raise HomelabError(409, f"{job_name} is missing from the latest main pipeline.")
        if action == "promote" and job.get("status") == "skipped":
            raise HomelabError(409, f"{job_name} was skipped (the pipeline's tests failed).")
        if job.get("status") in ACTIVE_JOB:
            raise HomelabError(409, f"{job_name} is already {job.get('status')}.")
        if job.get("status") == "manual":
            result = gitlab.play_job(project, job["id"])
        else:
            result = gitlab.retry_job(project, job["id"])
    except httpx.HTTPError as e:
        raise HomelabError(502, f"GitLab request failed: {e}") from e
    return _job_view(result)


def clean_log(text: str, limit: int = LOG_LINES) -> str:
    lines = []
    for raw in text.splitlines():
        line = _ANSI.sub("", _SECTION.sub("", raw))
        if raw.strip() and not line.strip():
            continue  # a pure section-marker line
        lines.append(line)
    return "\n".join(lines[-limit:])


def job_status(
    settings: Settings, name: str, job_id: int, gitlab: Optional[GitLab] = None
) -> dict:
    project = _app_project(settings, name)
    gitlab = gitlab or make_gitlab(settings)
    try:
        job = gitlab.get_job(project, job_id)
        if job is None:
            raise HomelabError(404, f"Job {job_id} not found.")
        trace = gitlab.job_trace(project, job_id)
    except httpx.HTTPError as e:
        raise HomelabError(502, f"GitLab request failed: {e}") from e
    return {"status": job.get("status"), "web_url": job.get("web_url"), "log": clean_log(trace)}
