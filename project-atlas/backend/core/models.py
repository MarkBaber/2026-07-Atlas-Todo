"""SQLAlchemy models per docs/architecture.md section 6."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


PROJECT_STATUSES = ("active", "paused", "done")
TASK_STATUSES = ("todo", "doing", "done", "archived")
PRIORITIES = ("low", "med", "high")
TASK_SOURCES = ("manual", "todo_md")
RUN_STATUSES = ("queued", "running", "awaiting_input", "done", "failed")
LEDGER_SOURCES = ("real", "sim", "correction")


class Project(Base):
    __tablename__ = "project"
    __table_args__ = (
        Index("ix_project_slug", "slug", unique=True),
        Index("ix_project_status", "status"),
        CheckConstraint(_in("status", PROJECT_STATUSES), name="ck_project_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="active")
    progress_override: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    repo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    docs_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    local_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    tags: Mapped[list["Tag"]] = relationship(secondary="project_tag")


class Tag(Base):
    __tablename__ = "tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    color: Mapped[str] = mapped_column(String(32), default="")


class ProjectTag(Base):
    __tablename__ = "project_tag"

    project_id: Mapped[int] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True
    )


class TaskTag(Base):
    __tablename__ = "task_tag"

    task_id: Mapped[int] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True
    )


class Task(Base):
    __tablename__ = "task"
    __table_args__ = (
        Index("ix_task_project_status", "project_id", "status"),
        Index("ix_task_source_ref", "source_ref"),
        CheckConstraint(_in("status", TASK_STATUSES), name="ck_task_status"),
        CheckConstraint(_in("priority", PRIORITIES), name="ck_task_priority"),
        CheckConstraint(_in("source", TASK_SOURCES), name="ck_task_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(500))
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="todo")
    priority: Mapped[str] = mapped_column(String(8), default="low")
    source: Mapped[str] = mapped_column(String(16), default="manual")
    source_ref: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    project: Mapped[Project] = relationship(back_populates="tasks")
    runs: Mapped[list["ClaudeRun"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )
    tags: Mapped[list[Tag]] = relationship(secondary="task_tag")


class TodoFile(Base):
    __tablename__ = "todo_file"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(String(1000), unique=True)
    content_hash: Mapped[str] = mapped_column(String(128))
    last_scanned_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class Conflict(Base):
    __tablename__ = "conflict"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"))
    file_text: Mapped[str] = mapped_column(Text)
    local_text: Mapped[str] = mapped_column(Text)
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)


class Event(Base):
    """Append-only event log: the source of truth."""

    __tablename__ = "event"
    __table_args__ = (Index("ix_event_type_ts", "type", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=_now)
    type: Mapped[str] = mapped_column(String(64))
    subject_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    subject_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)


class Achievement(Base):
    __tablename__ = "achievement"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True)
    unlocked_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    event_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("event.id", ondelete="SET NULL"), nullable=True
    )


class XpState(Base):
    """Singleton (id == 1) cache of the event fold."""

    __tablename__ = "xp_state"
    __table_args__ = (CheckConstraint("id = 1", name="ck_xp_state_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    total_xp: Mapped[int] = mapped_column(Integer, default=0)
    level: Mapped[int] = mapped_column(Integer, default=0)
    current_streak: Mapped[int] = mapped_column(Integer, default=0)
    longest_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_active_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


class ClaudeRun(Base):
    __tablename__ = "claude_run"
    __table_args__ = (
        CheckConstraint(_in("status", RUN_STATUSES), name="ck_claude_run_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    prompt_context: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    result: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    task: Mapped[Task] = relationship(back_populates="runs")


class TokenLedger(Base):
    __tablename__ = "token_ledger"
    __table_args__ = (
        Index("ix_token_ledger_ts", "ts"),
        CheckConstraint(_in("source", LEDGER_SOURCES), name="ck_token_ledger_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=_now)
    run_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("claude_run.id", ondelete="CASCADE"), nullable=True
    )
    model: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(16), default="real")


class UserPrefs(Base):
    """Singleton (id == 1) JSON blob."""

    __tablename__ = "user_prefs"
    __table_args__ = (CheckConstraint("id = 1", name="ck_user_prefs_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
