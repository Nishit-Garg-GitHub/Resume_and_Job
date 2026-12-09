"""Pipeline orchestrator: ingest -> canonicalize -> screen -> verify -> extract.

Idempotent: re-running updates listings and jobs in place.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm import Reader
from ..llm.grounding import keep_grounded
from ..models import CanonicalJob, Listing, Requirement
from . import screen
from .canonicalize import canonical_key, city_of, company_norm, title_norm
from .sources import RawListing
from .verify import verify_listing

KINDS = {"degree", "branch", "college", "grad_year", "study_year", "cgpa", "experience", "internship", "location", "availability", "skill", "other"}


@dataclass
class RunReport:
    listings: int = 0
    jobs: int = 0
    merged: int = 0
    requirements: int = 0
    dropped_ungrounded: int = 0
    errors: list[str] = field(default_factory=list)


def run(session: Session, listings: Iterable[RawListing], reader: Reader, live_ids: dict[str, set[str]] | None = None, verify_client=None) -> RunReport:
    rep = RunReport()
    touched: dict[int, CanonicalJob] = {}
    for raw in listings:
        rep.listings += 1
        key = canonical_key(raw.company, raw.title, raw.location)
        job = session.scalar(select(CanonicalJob).where(CanonicalJob.key == key))
        if job is None:
            job = CanonicalJob(key=key, company=raw.company, company_norm=company_norm(raw.company), title=raw.title,
                               title_norm=title_norm(raw.title), city=city_of(raw.location), location=raw.location,
                               description=raw.description, posted_on=raw.posted_on, warnings=[])
            session.add(job)
            session.flush()
            rep.jobs += 1
        lst = session.scalar(select(Listing).where(Listing.source == raw.source, Listing.source_id == raw.source_id))
        if lst is None:
            lst = Listing(source=raw.source, source_id=raw.source_id, canonical_job_id=job.id, title=raw.title, url=raw.url, raw=raw.raw | {"description": raw.description})
            session.add(lst)
        else:
            lst.url, lst.raw, lst.canonical_job_id = raw.url, raw.raw | {"description": raw.description}, job.id
        if raw.posted_on and (job.posted_on is None or raw.posted_on < job.posted_on):
            job.posted_on = raw.posted_on  # keep the earliest date: re-posting doesn't make a job new
        chk = verify_listing(raw.source, raw.url, raw.raw, verify_client, (live_ids or {}).get(raw.source))
        if job.id not in touched or chk.status == "open":
            job.status, job.check_note, job.last_checked_at = chk.status, chk.note, chk.checked_at
        touched[job.id] = job
    session.flush()
    rep.merged = rep.listings - len(touched)

    for job in touched.values():
        _screen(session, job)
        try:
            _extract(session, job, reader, rep)
        except Exception as e:  # one bad posting must not stop the run
            rep.errors.append(f"{job.key}: {type(e).__name__}: {e}")
    session.commit()
    return rep


def _screen(session: Session, job: CanonicalJob) -> None:
    pay = screen.parse_pay(job.description)
    job.pay_min_month, job.pay_max_month = (pay.min_month, pay.max_month) if pay else (None, None)
    job.pay_period, job.pay_quote = (pay.period, pay.quote) if pay else (None, None)
    job.red_flag_quote = screen.red_flag(job.description)
    job.work_mode, job.work_mode_quote = screen.work_mode(job.location, job.description)
    job.job_type = screen.job_type(job.title, job.description)
    warns = []
    if screen.outside_form(job.description):
        warns.append({"kind": "outside_form", "text": "Applications go through a Google Form, not the employer's own site."})
    siblings = session.scalars(select(Listing).where(Listing.canonical_job_id == job.id)).all()
    pays = sorted({p.text() for l in siblings if (p := screen.parse_pay((l.raw or {}).get("description", "")))})
    if len(pays) > 1:
        warns.append({"kind": "pay_conflict", "text": f"The {len(siblings)} listings for this job disagree on pay: {' vs '.join(pays)}."})
    job.warnings = warns


def _extract(session: Session, job: CanonicalJob, reader: Reader, rep: RunReport) -> None:
    out = reader.extract_requirements(job.title, job.company, job.location, job.description) or {}
    reqs = [r for r in out.get("reqs", []) if isinstance(r, dict) and r.get("kind") in KINDS]
    kept, dropped = keep_grounded(reqs, job.description)
    rep.dropped_ungrounded += dropped
    for old in list(job.requirements):
        session.delete(old)
    session.flush()
    for r in kept:
        session.add(Requirement(canonical_job_id=job.id, kind=r["kind"], hard=bool(r.get("hard")) and r["kind"] != "skill",
                                label=str(r.get("label") or r["kind"])[:200], quote=str(r["quote"]), params=r.get("params") or {}))
    rep.requirements += len(kept)
    job.extracted_by = reader.name
