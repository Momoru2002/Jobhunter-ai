"""Skema SQLAlchemy (SQLite default). Nama tabel mengikuti dokumen perencanaan, versi MVP."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from jobhunter.core.domain.models import utcnow


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProfileRow(TimestampMixin, Base):
    __tablename__ = "candidate_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict] = mapped_column(JSON)  # CandidateProfile.model_dump
    is_active: Mapped[bool] = mapped_column(default=True)


class JobRow(TimestampMixin, Base):
    __tablename__ = "job_listings"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_job_source_external"),
        Index("ix_job_status", "status"),
        Index("ix_job_country", "country"),
        Index("ix_job_dedup_group", "dedup_group_id"),
        Index("ix_job_company_key", "company_key"),
        Index("ix_job_url_key", "url_key"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    ref: Mapped[str] = mapped_column(String(20), unique=True)  # JOB-001
    source: Mapped[str] = mapped_column(String(100))
    external_id: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    company_name: Mapped[str] = mapped_column(String(300))
    country: Mapped[str] = mapped_column(String(100), default="")
    application_url: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="unknown")
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")
    company_key: Mapped[str] = mapped_column(String(300), default="")  # blocking dedup
    url_key: Mapped[str] = mapped_column(String(64), default="")       # hash URL kanonis
    dedup_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    freshness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data: Mapped[dict] = mapped_column(JSON)  # JobListing.model_dump(mode="json")
    saved: Mapped[bool] = mapped_column(default=False)


class MatchRow(TimestampMixin, Base):
    __tablename__ = "job_match_results"
    __table_args__ = (UniqueConstraint("job_id", "profile_id", name="uq_match_job_profile"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("job_listings.id", ondelete="CASCADE"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"))
    score_total: Mapped[float] = mapped_column(Float)
    data: Mapped[dict] = mapped_column(JSON)  # MatchResult.model_dump


class ApplicationRow(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("job_id", "profile_id", name="uq_application_job_profile"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("job_listings.id", ondelete="CASCADE"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("candidate_profiles.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="saved")
    mode: Mapped[str] = mapped_column(String(20), default="manual")
    submission_method: Mapped[str] = mapped_column(String(100), default="")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    approval_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    documents: Mapped[list[DocumentRow]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    events: Mapped[list[EventRow]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )


class DocumentRow(TimestampMixin, Base):
    __tablename__ = "application_documents"
    __table_args__ = (UniqueConstraint("application_id", "kind", "version", name="uq_doc_version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # cv | cover_letter
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    guardrail: Mapped[dict] = mapped_column(JSON)
    application: Mapped[ApplicationRow] = relationship(back_populates="documents")


class EventRow(Base):
    """Append-only: tidak ada jalur UPDATE/DELETE di kode aplikasi."""

    __tablename__ = "application_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(50))
    actor: Mapped[str] = mapped_column(String(20))  # user | system | agent
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    application: Mapped[ApplicationRow] = relationship(back_populates="events")


class AuditRow(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(100))
    entity: Mapped[str] = mapped_column(String(100), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PluginRow(TimestampMixin, Base):
    __tablename__ = "plugin_registry"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    plugin_id: Mapped[str] = mapped_column(String(100), unique=True)
    version: Mapped[str] = mapped_column(String(50))
    kind: Mapped[str] = mapped_column(String(50))
    path: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(String(64))
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(default=True)
    disabled_reason: Mapped[str] = mapped_column(Text, default="")
