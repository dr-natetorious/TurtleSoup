"""
SQLAlchemy ORM models (SQLAlchemy 2.0 mapped_column style).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Pipeline(Base):
    __tablename__ = "pipelines"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True, index=True)
    file_path: Mapped[str]
    graph_json: Mapped[str] = mapped_column(default="{}")
    created_at: Mapped[datetime] = mapped_column(default=func.now())
    updated_at: Mapped[datetime] = mapped_column(default=func.now(), onupdate=func.now())

    runs: Mapped[list["Run"]] = relationship("Run", back_populates="pipeline")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(primary_key=True)
    pipeline_id: Mapped[str | None] = mapped_column(ForeignKey("pipelines.id"), nullable=True)
    status: Mapped[str] = mapped_column(default="pending")  # pending | running | completed | failed
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)

    pipeline: Mapped["Pipeline | None"] = relationship("Pipeline", back_populates="runs")
    events: Mapped[list["RunEvent"]] = relationship("RunEvent", back_populates="run")


class RunEvent(Base):
    __tablename__ = "run_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    seq: Mapped[int]
    event_type: Mapped[str]
    stage_id: Mapped[str | None] = mapped_column(default=None)
    payload: Mapped[str] = mapped_column(default="{}")  # JSON
    ts: Mapped[datetime] = mapped_column(default=func.now())

    run: Mapped["Run"] = relationship("Run", back_populates="events")
