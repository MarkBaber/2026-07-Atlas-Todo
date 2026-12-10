# API router: /api/tasks — CRUD plus /complete (emits task_completed once). See contracts/openapi.yaml.
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import events as event_log
from backend.core.database import session_scope
from backend.core.models import Project, Tag, Task

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

Status = Literal["todo", "doing", "done", "archived"]
Priority = Literal["low", "med", "high"]


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: int
    title: str = Field(min_length=1)
    body: Optional[str] = None
    status: Status = "todo"
    priority: Priority = "low"
    tags: Optional[list[str]] = None


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(default=None, min_length=1)
    body: Optional[str] = None
    status: Optional[Status] = None
    priority: Optional[Priority] = None
    tags: Optional[list[str]] = None


def _utc(dt) -> str:
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _out(t: Task) -> dict:
    return {
        "id": t.id,
        "project_id": t.project_id,
        "title": t.title,
        "body": t.body,
        "status": t.status,
        "priority": t.priority,
        "source": t.source,
        "source_ref": t.source_ref,
        "completed_at": _utc(t.completed_at) if t.completed_at else None,
        "created_at": _utc(t.created_at),
        "updated_at": _utc(t.updated_at),
    }


def _get(session: Session, task_id: int) -> Task:
    t = session.get(Task, task_id)
    if t is None:
        raise HTTPException(404, f"Task {task_id} not found.")
    return t


def _set_tags(session: Session, t: Task, names: list[str]) -> None:
    tags = []
    for n in dict.fromkeys(names):
        tag = session.scalar(select(Tag).where(Tag.name == n))
        tags.append(tag or Tag(name=n))
    t.tags = tags


def _mark_done(session: Session, t: Task) -> None:
    """Transition to done and emit task_completed; a no-op if already done."""
    if t.status == "done":
        return
    now = datetime.now(timezone.utc)
    t.status = "done"
    t.completed_at = now
    session.flush()
    event_log.emit(
        session,
        "task_completed",
        "task",
        t.id,
        {"project_id": t.project_id, "priority": t.priority},
        ts=now,
    )


@router.get("", summary="List tasks")
def list_tasks(
    project: Optional[int] = None,
    status: Optional[Status] = None,
    tag: Optional[str] = None,
) -> list[dict]:
    stmt = select(Task).order_by(Task.id)
    if project is not None:
        stmt = stmt.where(Task.project_id == project)
    if status is not None:
        stmt = stmt.where(Task.status == status)
    if tag is not None:
        stmt = stmt.where(Task.tags.any(Tag.name == tag))
    with session_scope() as session:
        return [_out(t) for t in session.scalars(stmt)]


@router.post("", status_code=201, summary="Create a task")
def create_task(body: TaskCreate) -> dict:
    with session_scope() as session:
        if session.get(Project, body.project_id) is None:
            raise HTTPException(404, f"Project {body.project_id} not found.")
        data = body.model_dump(exclude={"tags", "status"})
        t = Task(**data, status="todo")
        if body.tags is not None:
            _set_tags(session, t, body.tags)
        session.add(t)
        session.flush()
        if body.status == "done":
            _mark_done(session, t)
        elif body.status != "todo":
            t.status = body.status
        session.flush()
        session.refresh(t)
        return _out(t)


@router.patch("/{id}", summary="Update a task")
def update_task(id: int, body: TaskUpdate) -> dict:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "At least one property is required.")
    for required in ("title", "status", "priority"):
        if required in changes and changes[required] is None:
            raise HTTPException(422, f"'{required}' must not be null.")
    with session_scope() as session:
        t = _get(session, id)
        tags = changes.pop("tags", None)
        new_status = changes.pop("status", None)
        for k, v in changes.items():
            setattr(t, k, v)
        if tags is not None:
            _set_tags(session, t, tags)
        if new_status == "done":
            _mark_done(session, t)
        elif new_status is not None:
            t.status = new_status
        session.flush()
        session.refresh(t)
        return _out(t)


@router.post("/{id}/complete", summary="Mark a task done (emits task_completed)")
def complete_task(id: int) -> dict:
    with session_scope() as session:
        t = _get(session, id)
        _mark_done(session, t)
        session.flush()
        session.refresh(t)
        return _out(t)
