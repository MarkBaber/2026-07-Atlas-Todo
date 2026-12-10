# Derived project progress: done/total of non-archived tasks, unless overridden.
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.models import Project, Task


def progress_of(done: int, total: int, override: float | None = None) -> float:
    """Percent 0..100. A manual override wins; zero tasks yields 0.0."""
    if override is not None:
        return float(override)
    if total <= 0:
        return 0.0
    return round(100.0 * done / total, 2)


def project_progress(session: Session, project: Project) -> float:
    if project.progress_override is not None:
        return float(project.progress_override)
    rows = dict(
        session.execute(
            select(Task.status, func.count())
            .where(Task.project_id == project.id, Task.status != "archived")
            .group_by(Task.status)
        ).all()
    )
    return progress_of(rows.get("done", 0), sum(rows.values()))
