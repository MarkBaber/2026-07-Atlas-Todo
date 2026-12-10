# API router: /api/projects — CRUD. See contracts/openapi.yaml.
import re
from datetime import timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.database import session_scope
from backend.core.models import Project, Tag

router = APIRouter(prefix="/api/projects", tags=["projects"])

Status = Literal["active", "paused", "done"]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    slug: Optional[str] = None
    description: str = ""
    status: Status = "active"
    progress_override: Optional[float] = Field(default=None, ge=0, le=100)
    repo_url: Optional[str] = None
    docs_url: Optional[str] = None
    local_path: Optional[str] = None
    tags: Optional[list[str]] = None


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1)
    slug: Optional[str] = None
    description: Optional[str] = None
    status: Optional[Status] = None
    progress_override: Optional[float] = Field(default=None, ge=0, le=100)
    repo_url: Optional[str] = None
    docs_url: Optional[str] = None
    local_path: Optional[str] = None
    tags: Optional[list[str]] = None


def _utc(dt) -> str:
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _out(p: Project) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "slug": p.slug,
        "description": p.description,
        "status": p.status,
        "progress_override": p.progress_override,
        "repo_url": p.repo_url,
        "docs_url": p.docs_url,
        "local_path": p.local_path,
        "created_at": _utc(p.created_at),
        "updated_at": _utc(p.updated_at),
    }


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


def _get(session: Session, project_id: int) -> Project:
    p = session.get(Project, project_id)
    if p is None:
        raise HTTPException(404, f"Project {project_id} not found.")
    return p


def _check_slug(session: Session, slug: str, own_id: Optional[int] = None) -> None:
    found = session.scalar(select(Project).where(Project.slug == slug))
    if found is not None and found.id != own_id:
        raise HTTPException(409, f"Slug '{slug}' is already in use.")


def _set_tags(session: Session, p: Project, names: list[str]) -> None:
    tags = []
    for n in dict.fromkeys(names):
        t = session.scalar(select(Tag).where(Tag.name == n))
        tags.append(t or Tag(name=n))
    p.tags = tags


@router.get("", summary="List projects")
def list_projects() -> list[dict]:
    with session_scope() as session:
        return [_out(p) for p in session.scalars(select(Project).order_by(Project.id))]


@router.post("", status_code=201, summary="Create a project")
def create_project(body: ProjectCreate) -> dict:
    with session_scope() as session:
        data = body.model_dump(exclude={"tags"})
        data["slug"] = data["slug"] or _slugify(body.name)
        _check_slug(session, data["slug"])
        p = Project(**data)
        if body.tags is not None:
            _set_tags(session, p, body.tags)
        session.add(p)
        session.flush()
        session.refresh(p)
        return _out(p)


@router.get("/{id}", summary="Get a project")
def get_project(id: int) -> dict:
    with session_scope() as session:
        return _out(_get(session, id))


@router.patch("/{id}", summary="Update a project")
def update_project(id: int, body: ProjectUpdate) -> dict:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "At least one property is required.")
    for required in ("name", "slug", "description", "status"):
        if required in changes and changes[required] is None:
            raise HTTPException(422, f"'{required}' must not be null.")
    if "slug" in changes and not changes["slug"]:
        raise HTTPException(422, "'slug' must not be empty.")
    with session_scope() as session:
        p = _get(session, id)
        tags = changes.pop("tags", None)
        if "slug" in changes:
            _check_slug(session, changes["slug"], p.id)
        for k, v in changes.items():
            setattr(p, k, v)
        if tags is not None:
            _set_tags(session, p, tags)
        session.flush()
        session.refresh(p)
        return _out(p)


@router.delete("/{id}", status_code=204, summary="Delete a project")
def delete_project(id: int) -> Response:
    with session_scope() as session:
        session.delete(_get(session, id))
    return Response(status_code=204)
