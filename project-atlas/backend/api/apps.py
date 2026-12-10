# API router: /api/apps — homelab app inventory.
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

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


class NewApp(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{1,30}$")
    title: str = Field(default="", max_length=100, pattern=r"^[^\r\n]*$")
    port: Optional[int] = Field(default=None, ge=1, le=65535)
    brief: str = Field(default="", max_length=homelab.BRIEF_MAX)


@router.post("/new", summary="Create a homelab app by playing catana/homelab's hl:new-app job")
def new_app(body: NewApp, request: Request) -> dict:
    return _call(homelab.new_app, request, body.name, body.title, body.port, body.brief)


@router.get("/new/jobs/{job_id}", summary="Status and log tail of an hl:new-app job")
def get_new_app_job(job_id: int, request: Request) -> dict:
    return _call(homelab.new_app_job_status, request, job_id)


@router.post("/{name}/actions/{action}", summary="Play or retry the matching hl:* GitLab job")
def run_action(name: str, action: str, request: Request) -> dict:
    return _call(homelab.run_action, request, name, action)


@router.get("/{name}/jobs/{job_id}", summary="Job status and the last 200 log lines")
def get_job(name: str, job_id: int, request: Request) -> dict:
    return _call(homelab.job_status, request, name, job_id)
