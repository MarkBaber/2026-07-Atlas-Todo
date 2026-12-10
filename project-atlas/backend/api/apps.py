# API router: /api/apps — homelab app inventory.
from fastapi import APIRouter, HTTPException, Request

from backend.services import homelab

router = APIRouter(prefix="/api/apps", tags=["apps"])


@router.get("", summary="Homelab apps with deploy state, health and GitLab facts")
def list_apps(request: Request) -> list[dict]:
    gitlab = getattr(request.app.state, "gitlab", None)
    return homelab.list_apps(request.app.state.settings, gitlab)


def _call(fn, request: Request, *args):
    try:
        return fn(request.app.state.settings, *args, getattr(request.app.state, "gitlab", None))
    except homelab.HomelabError as e:
        raise HTTPException(e.status, e.detail)


@router.post("/{name}/actions/{action}", summary="Play or retry the matching hl:* GitLab job")
def run_action(name: str, action: str, request: Request) -> dict:
    return _call(homelab.run_action, request, name, action)


@router.get("/{name}/jobs/{job_id}", summary="Job status and the last 200 log lines")
def get_job(name: str, job_id: int, request: Request) -> dict:
    return _call(homelab.job_status, request, name, job_id)
