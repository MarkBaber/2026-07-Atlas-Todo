# TODO.md sync (architecture.md §4.5/§11): discovery -> parse -> diff -> apply to tasks,
# then emit one todo_synced event per file. One-way: nothing is written back to the file.
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import events as event_log
from backend.core.models import Project, Tag, Task, TodoFile
from backend.services import todo_discovery
from backend.services.todo_parser import TodoItem, diff, parse


def _ref(path: str, key: tuple, n: int) -> str:
    return json.dumps([path, list(key[0]), key[1], n])


def project_for(session: Session, path: str) -> Project | None:
    """Project whose local_path contains the file (longest match wins)."""
    best: Project | None = None
    for p in session.scalars(select(Project).where(Project.local_path.is_not(None))):
        root = Path(p.local_path)
        if Path(path).is_relative_to(root) and (
            best is None or len(root.parts) > len(Path(best.local_path).parts)
        ):
            best = p
    return best


def _tags(session: Session, names: tuple[str, ...]) -> list[Tag]:
    out = []
    for n in names:
        out.append(session.scalar(select(Tag).where(Tag.name == n)) or Tag(name=n))
    return out


def _body(item: TodoItem) -> str | None:
    return "\n".join(item.body) or None


def _complete(session: Session, task: Task, now: datetime) -> None:
    if task.status == "done":
        return
    task.status, task.completed_at = "done", now
    session.flush()
    event_log.emit(
        session,
        "task_completed",
        "task",
        task.id,
        {"project_id": task.project_id, "priority": task.priority},
        ts=now,
    )


def sync_file(session: Session, path: str, project: Project, content_hash: str) -> dict:
    """Sync one TODO.md into the project's tasks; returns the todo_synced payload."""
    items = parse(Path(path).read_text(encoding="utf-8"))
    existing = list(
        session.scalars(
            select(Task)
            .where(Task.source == "todo_md", Task.project_id == project.id)
            .where(Task.source_ref.like(json.dumps([path])[:-1] + ",%"))
            .order_by(Task.id)
        )
    )
    by_ref = {t.source_ref: t for t in existing if t.status != "archived"}
    old: list[TodoItem] = []
    for t in by_ref.values():
        _, heading, _, _ = json.loads(t.source_ref)
        old.append(
            TodoItem(
                text=t.title,
                checked=t.status == "done",
                heading_path=tuple(heading),
                tags=tuple(x.name for x in t.tags),
                priority=t.priority,
                body=tuple((t.body or "").split("\n")) if t.body else (),
            )
        )
    counts = {"created": 0, "completed": 0, "updated": 0, "archived": 0}
    now = datetime.now(timezone.utc)
    for op in diff(old, items):
        ref = _ref(path, op.key, op.key[2])
        it = op.item
        task = by_ref.get(ref)
        if op.op == "create":
            task = Task(
                project_id=project.id,
                title=it.text,
                body=_body(it),
                priority=it.priority,
                source="todo_md",
                source_ref=ref,
                tags=_tags(session, it.tags),
            )
            session.add(task)
            session.flush()
            counts["created"] += 1
            if it.checked:
                _complete(session, task, now)
            continue
        if task is None:
            continue
        if op.op == "complete":
            _complete(session, task, now)
            counts["completed"] += 1
        elif op.op == "reopen":
            task.status, task.completed_at = "todo", None
        elif op.op == "update":
            task.priority, task.body = it.priority, _body(it)
            task.tags = _tags(session, it.tags)
            counts["updated"] += 1
        elif op.op == "archive":
            task.status = "archived"
            counts["archived"] += 1
    session.flush()

    tf = session.scalar(select(TodoFile).where(TodoFile.path == path))
    if tf is None:
        tf = TodoFile(project_id=project.id, path=path, content_hash=content_hash)
        session.add(tf)
    tf.project_id, tf.content_hash, tf.last_scanned_at = project.id, content_hash, now
    session.flush()
    payload = {"project_id": project.id, "path": path, **counts, "conflict_ids": []}
    event_log.emit(session, "todo_synced", "todo_file", tf.id, payload, ts=now)
    return payload


def scan(session: Session, roots: list[str], path: str | None = None) -> dict:
    """Discover (or take the single `path`) and sync. Raises FileNotFoundError / LookupError."""
    if path is not None:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(path)
        candidates = [todo_discovery.Candidate(str(p), p.stat().st_mtime, todo_discovery.hash_file(p))]
    else:
        known = {t.path: t.content_hash for t in session.scalars(select(TodoFile))}
        candidates = todo_discovery.discover(roots, known)
    result = {"files_scanned": 0, "created": 0, "completed": 0, "updated": 0, "archived": 0}
    for c in candidates:
        project = project_for(session, c.path)
        if project is None:
            if path is not None:
                raise LookupError(f"No project maps to {path}.")
            continue
        payload = sync_file(session, c.path, project, c.content_hash)
        result["files_scanned"] += 1
        for k in ("created", "completed", "updated", "archived"):
            result[k] += payload[k]
    return result
