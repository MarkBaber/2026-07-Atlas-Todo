# Homelab inventory: apps.toml + deploy records + live health + GitLab facts.
import json
import re
import time
import tomllib
from pathlib import Path
from typing import Optional, Protocol
from urllib.parse import quote

import httpx

from backend.core.config import Settings

HEALTH_TIMEOUT = 3.0
HISTORY_LIMIT = 5
LOG_LINES = 200
WORK_TTL = 60.0
WORK_STATUSES = ("todo", "doing", "review", "blocked", "done")
NEXT_LIMIT = 3
MR_LIMIT = 20

# action -> hl:* job name
ACTION_JOBS = {
    "promote": "hl:deploy",
    "rollback": "hl:rollback",
    "backup": "hl:backup",
    "logs": "hl:logs",
}
HOMELAB_PROJECT = "catana/homelab"
HOMELAB_REF = "main"
NEW_APP_JOB = "hl:new-app"
NAME_RE = re.compile(r"[a-z][a-z0-9-]{1,30}")
BRIEF_MAX = 8000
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

    def create_pipeline(self, project: str, ref: str, variables: dict[str, str]) -> dict: ...

    def retry_job(self, project: str, job_id: int) -> dict: ...

    def get_job(self, project: str, job_id: int) -> Optional[dict]: ...

    def job_trace(self, project: str, job_id: int) -> str: ...

    def open_merge_requests(self, project: str) -> list[dict]: ...

    def raw_file(self, project: str, path: str, ref: str = "main") -> Optional[str]: ...

    def tree_files(self, project: str, path: str, ref: str = "main") -> list[dict]: ...


SIM_MRS = [
    {"iid": 7, "title": "[HL][HL-05] Oversight on the Apps page",
     "web_url": "http://gitlab.sim/mr/7", "source_branch": "task/HL-05-oversight",
     "head_pipeline": {"status": "running"}},
    {"iid": 8, "title": "Tidy the README",
     "web_url": "http://gitlab.sim/mr/8", "source_branch": "docs/readme",
     "head_pipeline": None},
]
SIM_MANIFEST = """
[[task]]
id = "T-01"
title = "First"
status = "done"

[[task]]
id = "T-02"
title = "Second"
status = "review"
depends = ["T-01"]

[[task]]
id = "T-03"
title = "Third"
status = "todo"
depends = ["T-01"]

[[task]]
id = "T-04"
title = "Fourth"
status = "todo"
depends = ["T-02"]
"""


class SimGitLab:
    """Canned answers used when no GITLAB_TOKEN is configured; records calls."""

    def __init__(
        self,
        pipeline: Optional[dict] = None,
        jobs: Optional[list[dict]] = None,
        trace: str = "",
        mrs: Optional[list[dict]] = None,
        manifest: Optional[str] = SIM_MANIFEST,
    ):
        self.mrs = mrs if mrs is not None else [dict(m) for m in SIM_MRS]
        self.manifest = manifest
        self.pipeline = pipeline if pipeline is not None else {
            "id": 1, "status": "success", "sha": "0" * 40}
        self.jobs = jobs if jobs is not None else [
            {"id": 10 + i, "name": n, "status": "manual" if n != "hl:rollback" else "success",
             "web_url": f"http://gitlab.sim/jobs/{10 + i}"}
            for i, n in enumerate(ACTION_JOBS.values())
        ] + [{"id": 20, "name": NEW_APP_JOB, "status": "manual",
              "web_url": "http://gitlab.sim/jobs/20"}]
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

    def create_pipeline(self, project: str, ref: str, variables: dict[str, str]) -> dict:
        self.calls.append(("create_pipeline", project, ref, dict(variables)))
        return {"id": 99, "status": "created", "ref": ref}

    def retry_job(self, project: str, job_id: int) -> dict:
        self.calls.append(("retry", project, job_id))
        return {**(self._find(job_id) or {"id": job_id}), "id": job_id + 1000, "status": "pending"}

    def get_job(self, project: str, job_id: int) -> Optional[dict]:
        self.calls.append(("get_job", project, job_id))
        return self._find(job_id)

    def job_trace(self, project: str, job_id: int) -> str:
        self.calls.append(("trace", project, job_id))
        return self.trace

    def open_merge_requests(self, project: str) -> list[dict]:
        return [dict(m) for m in self.mrs]

    def raw_file(self, project: str, path: str, ref: str = "main") -> Optional[str]:
        return self.manifest if path == "tasks.toml" else None

    def tree_files(self, project: str, path: str, ref: str = "main") -> list[dict]:
        return []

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

    def create_pipeline(self, project: str, ref: str, variables: dict[str, str]) -> dict:
        r = self.client.post(
            f"{self.base}/projects/{self._pid(project)}/pipeline",
            json={"ref": ref, "variables": [
                {"key": k, "value": v, "variable_type": "env_var"} for k, v in variables.items()]},
        )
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

    def open_merge_requests(self, project: str) -> list[dict]:
        r = self.client.get(
            f"{self.base}/projects/{self._pid(project)}/merge_requests",
            params={"state": "opened", "per_page": MR_LIMIT},
        )
        r.raise_for_status()
        return r.json()

    def raw_file(self, project: str, path: str, ref: str = "main") -> Optional[str]:
        r = self.client.get(
            f"{self.base}/projects/{self._pid(project)}/repository/files/{quote(path, safe='')}/raw",
            params={"ref": ref},
        )
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.text

    def tree_files(self, project: str, path: str, ref: str = "main") -> list[dict]:
        r = self.client.get(
            f"{self.base}/projects/{self._pid(project)}/repository/tree",
            params={"path": path, "ref": ref, "per_page": 100},
        )
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return r.json()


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


_TASK_BRANCH = re.compile(r"^task/([A-Za-z][A-Za-z0-9]*-\d+[A-Za-z0-9]*)-")
_TASK_TITLE = re.compile(r"^\s*\[[^\]]*\]\s*\[([^\]]+)\]")
_work_cache: dict[str, tuple[float, object, Optional[dict]]] = {}


def clear_work_cache() -> None:
    _work_cache.clear()


def parse_task_id(branch: Optional[str], title: Optional[str]) -> Optional[str]:
    m = _TASK_BRANCH.match(branch or "") or _TASK_TITLE.match(title or "")
    return m.group(1) if m else None


def _mr_view(mr: dict) -> dict:
    return {
        "iid": mr.get("iid"),
        "title": mr.get("title") or "",
        "web_url": mr.get("web_url") or "",
        "source_branch": mr.get("source_branch") or "",
        "pipeline_status": (mr.get("head_pipeline") or {}).get("status"),
        "task_id": parse_task_id(mr.get("source_branch"), mr.get("title")),
    }


def _manifest_tasks(gitlab: GitLab, project: str) -> list[dict]:
    text = gitlab.raw_file(project, "tasks.toml", "main")
    texts = [text] if text is not None else []
    if text is None:
        for entry in gitlab.tree_files(project, "tasks", "main"):
            name = entry.get("name") or ""
            if entry.get("type", "blob") != "blob" or not name.endswith(".toml"):
                continue
            if name == "_meta.toml":
                continue
            body = gitlab.raw_file(project, f"tasks/{name}", "main")
            if body is not None:
                texts.append(body)
    tasks: list[dict] = []
    for t in texts:
        tasks.extend(x for x in tomllib.loads(t).get("task", []) if isinstance(x, dict))
    return tasks


def _summarise_tasks(tasks: list[dict]) -> tuple[dict, list[dict]]:
    counts = {s: 0 for s in WORK_STATUSES}
    for t in tasks:
        if t.get("status") in counts:
            counts[t["status"]] += 1
    done = {t.get("id") for t in tasks if t.get("status") == "done"}
    nxt = []
    for t in tasks:
        deps = t.get("depends", t.get("depends_on")) or []
        if t.get("status") == "todo" and all(d in done for d in deps):
            nxt.append({"id": t.get("id"), "title": t.get("title", "")})
            if len(nxt) == NEXT_LIMIT:
                break
    return counts, nxt


def app_work(gitlab: GitLab, project: str) -> Optional[dict]:
    """Open MRs and NightShift backlog for one project; None on any GitLab error."""
    hit = _work_cache.get(project)
    if hit and hit[1] is gitlab and time.monotonic() - hit[0] < WORK_TTL:
        return hit[2]
    try:
        mrs = [_mr_view(m) for m in gitlab.open_merge_requests(project)[:MR_LIMIT]]
        counts, nxt = _summarise_tasks(_manifest_tasks(gitlab, project))
    except Exception:
        return None
    work = {"open_mrs": mrs, "tasks": counts, "next": nxt}
    _work_cache[project] = (time.monotonic(), gitlab, work)
    return work


DEFAULT_CATALOG = Path(__file__).resolve().parents[2] / "data" / "app_catalog.toml"
FEATURES_MAX = 6


def load_catalog(settings: Settings) -> dict:
    """App catalogue keyed by apps.toml name; {} when missing or unreadable."""
    path = Path(settings.APP_CATALOG) if settings.APP_CATALOG else DEFAULT_CATALOG
    try:
        with open(path, "rb") as f:
            apps = tomllib.load(f).get("apps", {})
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    return apps if isinstance(apps, dict) else {}


def _str_list(v: object, limit: Optional[int] = None) -> list[str]:
    items = [x for x in v if isinstance(x, str)] if isinstance(v, list) else []
    return items[:limit]


def _opt_str(v: object) -> Optional[str]:
    return v if isinstance(v, str) and v else None


def catalog_view(entry: object, description: str) -> dict:
    """Catalogue fields for one app; every field degrades when the entry is absent."""
    e = entry if isinstance(entry, dict) else {}
    image = _opt_str(e.get("image"))
    return {
        "synopsis": _opt_str(e.get("synopsis")) or description,
        "features": _str_list(e.get("features"), FEATURES_MAX),
        "tags": _str_list(e.get("tags")),
        "image_url": f"/static/img/apps/{image}" if image else None,
        "docs_url": _opt_str(e.get("docs_url")),
    }


def list_apps(settings: Settings, gitlab: Optional[GitLab] = None) -> list[dict]:
    try:
        with open(settings.HOMELAB_APPS_TOML, "rb") as f:
            cfg = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return []
    gitlab = gitlab or make_gitlab(settings)
    domain = cfg.get("host", {}).get("domain", "")
    catalog = load_catalog(settings)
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
                **catalog_view(catalog.get(name), app.get("description", "")),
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
                "work": app_work(gitlab, project) if project else None,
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


def _job_status(project: str, job_id: int, gitlab: GitLab) -> dict:
    try:
        job = gitlab.get_job(project, job_id)
        if job is None:
            raise HomelabError(404, f"Job {job_id} not found.")
        trace = gitlab.job_trace(project, job_id)
    except httpx.HTTPError as e:
        raise HomelabError(502, f"GitLab request failed: {e}") from e
    return {"status": job.get("status"), "web_url": job.get("web_url"), "log": clean_log(trace)}


def job_status(
    settings: Settings, name: str, job_id: int, gitlab: Optional[GitLab] = None
) -> dict:
    project = _app_project(settings, name)
    return _job_status(project, job_id, gitlab or make_gitlab(settings))


def new_app_job_status(settings: Settings, job_id: int, gitlab: Optional[GitLab] = None) -> dict:
    """Status and log tail of a job in the homelab project (the hl:new-app run)."""
    return _job_status(HOMELAB_PROJECT, job_id, gitlab or make_gitlab(settings))


def new_app(
    settings: Settings,
    name: str,
    title: str = "",
    port: Optional[int] = None,
    brief: str = "",
    gitlab: Optional[GitLab] = None,
) -> dict:
    """Start catana/homelab's hl:new-app: a pipeline on main with the APP_* variables."""
    if not NAME_RE.fullmatch(name):
        raise HomelabError(422, "name must match [a-z][a-z0-9-]{1,30}.")
    if name == "new":  # would shadow the /api/apps/new routes
        raise HomelabError(422, "'new' is a reserved name.")
    if len(brief) > BRIEF_MAX:
        raise HomelabError(422, f"brief is limited to {BRIEF_MAX} characters.")
    try:
        with open(settings.HOMELAB_APPS_TOML, "rb") as f:
            existing = tomllib.load(f).get("apps", {})
    except (OSError, tomllib.TOMLDecodeError):
        existing = {}
    if name in existing:
        raise HomelabError(409, f"App '{name}' already exists.")
    gitlab = gitlab or make_gitlab(settings)
    variables = {
        "APP_NAME": name,
        "APP_TITLE": title,
        "APP_PORT": "" if port is None else str(port),
        "APP_BRIEF": brief,
    }
    try:
        pipeline = gitlab.create_pipeline(HOMELAB_PROJECT, HOMELAB_REF, variables)
        jobs = [j for j in gitlab.pipeline_jobs(HOMELAB_PROJECT, pipeline["id"])
                if j.get("name") == NEW_APP_JOB]
        if not jobs:
            raise HomelabError(409, f"{NEW_APP_JOB} is missing from the new pipeline.")
        job = gitlab.play_job(HOMELAB_PROJECT, jobs[0]["id"])
    except httpx.HTTPError as e:
        raise HomelabError(502, f"GitLab request failed: {e}") from e
    return {"pipeline_id": pipeline["id"], "job_id": job.get("id", jobs[0]["id"])}
