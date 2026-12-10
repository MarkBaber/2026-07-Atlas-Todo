"""Backlog-ordering suggestions (GET /api/claude/suggestions).

The open backlog is compressed to one ``index|priority|title`` line per task and sent
through ``ClaudeClient.run`` (task_id ``SUGGESTIONS``). The reply's ``followups`` hold
``"<index>: <rationale>"`` lines, ranked best first; indexes map back to task ids.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.models import Task
from backend.services.claude_client import ClaudeClient, ClaudeRequest, ResultStatus, RunMode

SUGGESTIONS_TASK_ID = "SUGGESTIONS"
TOP_N = 3
MAX_BACKLOG = 50
_RANK = {"high": 0, "med": 1, "low": 2}


def open_backlog(s: Session, project_id: int | None) -> list[Task]:
    q = select(Task).where(Task.status.in_(("todo", "doing")))
    if project_id is not None:
        q = q.where(Task.project_id == project_id)
    tasks = list(s.scalars(q))
    tasks.sort(key=lambda t: (_RANK[t.priority], t.id))
    return tasks[:MAX_BACKLOG]


def compress(tasks: list[Task]) -> str:
    return "\n".join(f"{i}|{t.priority}|{t.title[:80]}" for i, t in enumerate(tasks, 1))


def suggest(s: Session, client: ClaudeClient, project_id: int | None) -> list[dict]:
    tasks = open_backlog(s, project_id)
    if not tasks:
        return []
    prompt = f"Rank the top {TOP_N} tasks to do next, with a rationale each.\n" + compress(tasks)
    result = client.run(ClaudeRequest(SUGGESTIONS_TASK_ID, RunMode.PLAN, prompt))
    if result.status is not ResultStatus.DONE:
        return []
    out: list[dict] = []
    for line in result.followups or []:
        idx, _, why = line.partition(":")
        if idx.strip().isdigit() and 1 <= int(idx) <= len(tasks) and why.strip():
            out.append({"task_id": tasks[int(idx) - 1].id, "rationale": why.strip()})
    return out[:TOP_N]
