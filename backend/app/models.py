"""Database schema.

The core idea: a *canonical job* is one real opening. Each scraped or API *listing*
points at one. Requirements are stored with the verbatim quote they came from, and
every profile fact records where it came from (resume, user, or self-reported in chat).
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class CanonicalJob(Base):
    __tablename__ = "canonical_job"
    __table_args__ = (UniqueConstraint("company_norm", "title_norm", "city"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(300), unique=True, index=True)
    company: Mapped[str] = mapped_column(String(200))
    company_norm: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(300))
    title_norm: Mapped[str] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(200), default="")
    job_type: Mapped[str] = mapped_column(String(20), default="unknown")  # internship|full_time|unknown, read from the title and header, never from requirement lines
    work_mode: Mapped[str] = mapped_column(String(20), default="unknown")  # remote|hybrid|onsite|unknown
    work_mode_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    posted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="unknown")  # open|closed|unknown
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    check_note: Mapped[str] = mapped_column(String(300), default="")
    pay_min_month: Mapped[float | None] = mapped_column(Float, nullable=True)
    pay_max_month: Mapped[float | None] = mapped_column(Float, nullable=True)
    pay_period: Mapped[str | None] = mapped_column(String(10), nullable=True)
    pay_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    red_flag_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list)  # e.g. outside application form, pay conflict
    extracted_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")

    listings: Mapped[list[Listing]] = relationship(back_populates="job", cascade="all, delete-orphan")
    requirements: Mapped[list[Requirement]] = relationship(back_populates="job", cascade="all, delete-orphan")


class Listing(Base):
    __tablename__ = "listing"
    __table_args__ = (UniqueConstraint("source", "source_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_job_id: Mapped[int] = mapped_column(ForeignKey("canonical_job.id"))
    source: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(String(300))
    raw: Mapped[dict] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    job: Mapped[CanonicalJob] = relationship(back_populates="listings")


class Requirement(Base):
    __tablename__ = "requirement"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_job_id: Mapped[int] = mapped_column(ForeignKey("canonical_job.id"))
    kind: Mapped[str] = mapped_column(String(30))  # degree|branch|college|grad_year|cgpa|experience|internship|location|availability|skill|other
    hard: Mapped[bool] = mapped_column(Boolean, default=False)
    label: Mapped[str] = mapped_column(String(200))
    quote: Mapped[str] = mapped_column(Text)  # always a verbatim substring of the posting
    params: Mapped[dict] = mapped_column(JSON, default=dict)

    job: Mapped[CanonicalJob] = relationship(back_populates="requirements")


class User(Base):
    __tablename__ = "app_user"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    resume_text: Mapped[str] = mapped_column(Text, default="")
    min_pay_month: Mapped[int] = mapped_column(Integer, default=5000)
    work_modes: Mapped[list] = mapped_column(JSON, default=lambda: ["remote", "hybrid", "onsite"])
    unconfirmed: Mapped[list] = mapped_column(JSON, default=list)  # parser output dropped for lack of evidence
    resume_links: Mapped[list] = mapped_column(JSON, default=list)  # clickable links from the last resume PDF, re-used when tailoring


class VisitorSession(Base):
    __tablename__ = "visitor_session"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[int] = mapped_column(Integer, index=True)


class ResumeDocument(Base):
    __tablename__ = "resume_document"

    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    pdf: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True, deferred=True)


class TailoringDraft(Base):
    __tablename__ = "tailoring_draft"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    version: Mapped[int] = mapped_column(Integer, default=1)
    inputs: Mapped[dict] = mapped_column(JSON)
    decisions: Mapped[list] = mapped_column(JSON)


class ProfileFact(Base):
    __tablename__ = "profile_fact"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"), index=True)
    field: Mapped[str] = mapped_column(String(40))  # name|location|degree|institution|grad_year|cgpa|experience|skill
    value: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(20))  # resume|user|self_reported
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)  # verbatim span when source=resume
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ChatThread(Base):
    """One thread per (user, job). History never crosses jobs."""

    __tablename__ = "chat_thread"
    __table_args__ = (UniqueConstraint("user_id", "canonical_job_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"))
    canonical_job_id: Mapped[int] = mapped_column(ForeignKey("canonical_job.id"))
    messages: Mapped[list[ChatMessage]] = relationship(back_populates="thread", cascade="all, delete-orphan", order_by="ChatMessage.id")


class ChatMessage(Base):
    __tablename__ = "chat_message"

    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("chat_thread.id"))
    role: Mapped[str] = mapped_column(String(10))  # user|assistant
    text: Mapped[str] = mapped_column(Text)
    quotes: Mapped[list] = mapped_column(JSON, default=list)
    dropped_quotes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    thread: Mapped[ChatThread] = relationship(back_populates="messages")


class ProfileClaim(Base):
    """Something the user said about themselves in chat. Never written to the profile
    until they confirm it, and then stored as source=self_reported."""

    __tablename__ = "profile_claim"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"), index=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_message.id"))
    item: Mapped[str] = mapped_column(String(80))
    user_words: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending|saved|dismissed


class Outcome(Base):
    """What happened after a user applied: the labels a hiring model is trained on later (stage 2).
    One row per step; the latest row per (user, job) is the current stage."""

    __tablename__ = "outcome"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("app_user.id"), index=True)
    canonical_job_id: Mapped[int] = mapped_column(ForeignKey("canonical_job.id"), index=True)
    stage: Mapped[str] = mapped_column(String(20))  # applied|shortlisted|interview|offer|hired|rejected|withdrawn
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
