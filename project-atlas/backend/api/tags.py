# API router: /api/tags — CRUD plus merge. See contracts/openapi.yaml.
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from backend.core.database import session_scope
from backend.core.models import ProjectTag, Tag, TaskTag

router = APIRouter(prefix="/api/tags", tags=["tags"])


class TagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    color: str = ""


class TagMerge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    into_id: int


def _out(t: Tag) -> dict:
    return {"id": t.id, "name": t.name, "color": t.color}


def _get(session: Session, tag_id: int) -> Tag:
    t = session.get(Tag, tag_id)
    if t is None:
        raise HTTPException(404, f"Tag {tag_id} not found.")
    return t


@router.get("", summary="List tags")
def list_tags() -> list[dict]:
    with session_scope() as session:
        return [_out(t) for t in session.scalars(select(Tag).order_by(Tag.id))]


@router.post("", status_code=201, summary="Create a tag")
def create_tag(body: TagCreate) -> dict:
    with session_scope() as session:
        if session.scalar(select(Tag).where(Tag.name == body.name)) is not None:
            raise HTTPException(409, f"Tag '{body.name}' already exists.")
        t = Tag(name=body.name, color=body.color)
        session.add(t)
        session.flush()
        return _out(t)


@router.delete("/{id}", status_code=204, summary="Delete a tag")
def delete_tag(id: int) -> Response:
    with session_scope() as session:
        t = _get(session, id)
        # Remove associations explicitly; SQLite FK cascades may be disabled.
        session.execute(delete(ProjectTag).where(ProjectTag.tag_id == id))
        session.execute(delete(TaskTag).where(TaskTag.tag_id == id))
        session.delete(t)
    return Response(status_code=204)


@router.post("/{id}/merge", summary="Merge this tag into another")
def merge_tag(id: int, body: TagMerge) -> dict:
    if body.into_id == id:
        raise HTTPException(422, "A tag cannot be merged into itself.")
    # One session_scope: any failure rolls back re-pointing and deletion together.
    with session_scope() as session:
        source = _get(session, id)
        target = _get(session, body.into_id)
        for assoc, owner in ((ProjectTag, ProjectTag.project_id), (TaskTag, TaskTag.task_id)):
            already = select(owner).where(assoc.tag_id == target.id)
            # Drop source links that would duplicate an existing target link.
            session.execute(
                delete(assoc).where(assoc.tag_id == source.id, owner.in_(already))
            )
            session.execute(
                update(assoc).where(assoc.tag_id == source.id).values(tag_id=target.id)
            )
        session.delete(source)
        session.flush()
        return _out(target)
