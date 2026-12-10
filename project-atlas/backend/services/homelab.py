# Homelab inventory: apps.toml + deploy records + live health + GitLab facts.
import json
import tomllib
from pathlib import Path
from typing import Optional, Protocol
from urllib.parse import quote

import httpx

from backend.core.config import Settings

HEALTH_TIMEOUT = 3.0
HISTORY_LIMIT = 5


class GitLab(Protocol):
    def latest_pipeline(self, project: str) -> Optional[dict]: ...

    def commits_ahead(self, project: str, deployed_sha: str) -> Optional[int]: ...


class SimGitLab:
    """Canned answers used when no GITLAB_TOKEN is configured."""

    def latest_pipeline(self, project: str) -> Optional[dict]:
        return {"id": 1, "status": "success", "sha": "0" * 40}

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
