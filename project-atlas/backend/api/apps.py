# API router: /api/apps — homelab app inventory.
from fastapi import APIRouter, Request

from backend.services import homelab

router = APIRouter(prefix="/api/apps", tags=["apps"])


@router.get("", summary="Homelab apps with deploy state, health and GitLab facts")
def list_apps(request: Request) -> list[dict]:
    gitlab = getattr(request.app.state, "gitlab", None)
    return homelab.list_apps(request.app.state.settings, gitlab)
