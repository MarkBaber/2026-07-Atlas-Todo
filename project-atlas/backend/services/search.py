# Search service: SQLite FTS5 index over projects/tasks; tag filter composition.
# The index is maintained by a Session after_flush hook, so every ORM write path
# (API, todo sync, ...) keeps it current. It is created and backfilled lazily.
import re
from typing import Optional

from sqlalchemy import event, select, text
from sqlalchemy.orm import Session

from backend.core.models import Project, Tag, Task

TABLE = "search_fts"


def _is_sqlite(conn) -> bool:
    return conn.dialect.name == "sqlite"


def _rebuild(conn) -> None:
    conn.execute(text(f"DELETE FROM {TABLE}"))
    conn.execute(
        text(
            f"INSERT INTO {TABLE}(kind, ref_id, content) "
            "SELECT 'project', id, name || ' ' || COALESCE(description, '') FROM project"
        )
    )
    conn.execute(
        text(
            f"INSERT INTO {TABLE}(kind, ref_id, content) "
            "SELECT 'task', id, title || ' ' || COALESCE(body, '') FROM task"
        )
    )


def ensure_index(conn) -> None:
    """Create the FTS table if missing and backfill it from existing rows."""
    exists = conn.execute(
        text("SELECT 1 FROM sqlite_master WHERE name = :n"), {"n": TABLE}
    ).first()
    if exists:
        return
    conn.execute(
        text(f"CREATE VIRTUAL TABLE {TABLE} USING fts5(kind UNINDEXED, ref_id UNINDEXED, content)")
    )
    _rebuild(conn)


def _upsert(conn, kind: str, ref_id: int, content: str) -> None:
    params = {"k": kind, "i": ref_id}
    conn.execute(text(f"DELETE FROM {TABLE} WHERE kind = :k AND ref_id = :i"), params)
    conn.execute(
        text(f"INSERT INTO {TABLE}(kind, ref_id, content) VALUES (:k, :i, :c)"),
        {**params, "c": content},
    )


def _content(obj) -> str:
    if isinstance(obj, Project):
        return f"{obj.name} {obj.description or ''}"
    return f"{obj.title} {obj.body or ''}"


@event.listens_for(Session, "after_flush")
def _maintain_index(session: Session, _ctx) -> None:
    changed = [o for o in (*session.new, *session.dirty) if isinstance(o, (Project, Task))]
    removed = [o for o in session.deleted if isinstance(o, (Project, Task))]
    if not changed and not removed:
        return
    conn = session.connection()
    if not _is_sqlite(conn):
        return
    ensure_index(conn)
    for o in changed:
        _upsert(conn, "project" if isinstance(o, Project) else "task", o.id, _content(o))
    for o in removed:
        kind = "project" if isinstance(o, Project) else "task"
        conn.execute(
            text(f"DELETE FROM {TABLE} WHERE kind = :k AND ref_id = :i"), {"k": kind, "i": o.id}
        )
    if any(isinstance(o, Project) for o in removed):
        # Tasks are removed by DB-level cascade; drop their orphaned index rows.
        conn.execute(
            text(f"DELETE FROM {TABLE} WHERE kind = 'task' AND ref_id NOT IN (SELECT id FROM task)")
        )


def _match_expr(q: str) -> Optional[str]:
    tokens = re.findall(r"\w+", q)
    if not tokens:
        return None
    return " ".join(f'"{t}"*' for t in tokens)


def _fts_ids(session: Session, kind: str, q: str) -> list[int]:
    expr = _match_expr(q)
    if expr is None:
        return []
    ensure_index(session.connection())
    rows = session.execute(
        text(f"SELECT ref_id FROM {TABLE} WHERE kind = :k AND {TABLE} MATCH :m ORDER BY rank"),
        {"k": kind, "m": expr},
    )
    return [r[0] for r in rows]


def _tagged(model, stmt, tags: list[str]):
    # All requested tags must be present.
    for name in tags:
        stmt = stmt.where(model.tags.any(Tag.name == name))
    return stmt


def search(
    session: Session, q: Optional[str], tags: list[str], scope: str = "all"
) -> dict[str, list]:
    """Return {'projects': [...], 'tasks': [...]} ORM rows matching text and tags."""
    out: dict[str, list] = {"projects": [], "tasks": []}
    q = (q or "").strip()
    for key, model, kind in (("projects", Project, "project"), ("tasks", Task, "task")):
        if scope not in ("all", key):
            continue
        stmt = _tagged(model, select(model), tags)
        if q:
            ids = _fts_ids(session, kind, q)
            if not ids:
                continue
            rows = {r.id: r for r in session.scalars(stmt.where(model.id.in_(ids)))}
            out[key] = [rows[i] for i in ids if i in rows]  # FTS rank order
        else:
            out[key] = list(session.scalars(stmt.order_by(model.id)))
    return out
