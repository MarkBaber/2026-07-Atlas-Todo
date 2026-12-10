# TODO.md sync (architecture.md §4.5/§11): discovery -> parse -> diff -> apply to tasks,
# then emit one todo_synced event per file. One-way: nothing is written back to the file.
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core import events as event_log
from backend.core.models import Conflict, Project, Tag, Task, TodoFile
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


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _render(title: str, priority: str, tags, body: str | None) -> str:
    """Markdown checklist line (+ indented body) so both sides of a conflict read alike."""
    line = "- [ ] " + title
    line += "".join(f" @{t}" for t in tags)
    line += {"med": " !", "high": " !!"}.get(priority, "")
    return "\n".join([line, *(f"  {b}" for b in (body or "").split("\n") if b)])


def _record_conflict(session: Session, task: Task, it: TodoItem, now: datetime) -> int:
    file_text = _render(task.title, it.priority, it.tags, _body(it))
    local_text = _render(task.title, task.priority, [t.name for t in task.tags], task.body)
    c = session.scalar(
        select(Conflict).where(Conflict.task_id == task.id, Conflict.resolved.is_(False))
    )
    if c is None:
        c = Conflict(task_id=task.id, file_text=file_text, local_text=local_text, detected_at=now)
        session.add(c)
    else:
        c.file_text, c.local_text = file_text, local_text
    session.flush()
    return c.id


def list_conflicts(session: Session) -> list[Conflict]:
    return list(session.scalars(select(Conflict).order_by(Conflict.id)))


def resolve_conflict(session: Session, conflict_id: int, keep: str) -> Conflict:
    """keep=file applies the file's text to the task; keep=local leaves the task as is."""
    c = session.get(Conflict, conflict_id)
    if c is None:
        raise LookupError(f"Conflict {conflict_id} not found.")
    if keep == "file":
        task = session.get(Task, c.task_id)
        parsed = parse(c.file_text)
        if task is not None and parsed:
            it = parsed[0]
            task.priority, task.body = it.priority, _body(it)
            task.tags = _tags(session, it.tags)
    elif keep == "local":
        task = session.get(Task, c.task_id)
        if task is not None:
            # Counts as a fresh local edit, so a later scan cannot overwrite it silently.
            task.updated_at = datetime.now(timezone.utc)
    c.resolved = True
    session.flush()
    return c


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
    tf = session.scalar(select(TodoFile).where(TodoFile.path == path))
    # Tasks edited locally since the last scan: a file edit to them is a Conflict.
    edited: set[str] = set()
    if tf is not None and tf.last_scanned_at is not None:
        last = _naive(tf.last_scanned_at)
        edited = {r for r, t in by_ref.items() if _naive(t.updated_at) > last}
    # An unresolved Conflict keeps its task protected on every later scan.
    open_ids = set(session.scalars(select(Conflict.task_id).where(Conflict.resolved.is_(False))))
    edited |= {r for r, t in by_ref.items() if t.id in open_ids}
    conflict_ids: list[int] = []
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
        elif op.op == "update" and ref in edited:
            conflict_ids.append(_record_conflict(session, task, it, now))
        elif op.op == "update":
            task.priority, task.body = it.priority, _body(it)
            task.tags = _tags(session, it.tags)
            counts["updated"] += 1
        elif op.op == "archive":
            task.status = "archived"
            counts["archived"] += 1
    session.flush()

    if tf is None:
        tf = TodoFile(project_id=project.id, path=path, content_hash=content_hash)
        session.add(tf)
    # Stamped after the last flush so our own writes never look like local edits.
    tf.project_id, tf.content_hash = project.id, content_hash
    tf.last_scanned_at = datetime.now(timezone.utc)
    session.flush()
    payload = {"project_id": project.id, "path": path, **counts, "conflict_ids": conflict_ids}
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
    conflict_ids: list[int] = []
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
        conflict_ids.extend(payload["conflict_ids"])
    if conflict_ids:
        result["conflict_ids"] = conflict_ids
    return result
