"""The inbox: every canonical job, judged for one user, with the reason it's shown or set aside."""
from __future__ import annotations

from datetime import date
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..llm.vocab import canon_skill, satisfied, skills_in
from ..models import CanonicalJob, Outcome, User
from ..pipeline import match, potential
from ..pipeline.screen import Pay
from ..pipeline.verify import confirmed_open
from .profile import profile_dict
from .relevance import ResumeEvidence, readable

SET_ASIDE = {
    "closed": "No longer resolves at the source",
    "unverified": "Availability has not been confirmed recently",
    "stale": f"Posted over {settings.stale_after_days} days ago, likely filled",
    "pay_to_work": "Asks you to pay",
    "below_pay": "Below your minimum pay",
    "work_mode": "Not a work mode you accept",
    "not_eligible": "A stated requirement you don't meet",
    "insufficient_overlap": "Too little overlap with the skills shown on your resume",
    "missing_description": "The employer description could not be read",
}
STAGES = [("Still open", ("closed", "unverified", "stale")), ("No pay-to-work", ("pay_to_work",)), ("Fits your pay and work mode", ("below_pay", "work_mode")), ("You qualify", ("not_eligible",)),
          ("Relevant to your resume", ("insufficient_overlap", "missing_description"))]


def pay_text(j: CanonicalJob) -> str | None:
    if j.pay_min_month is None:
        return None
    k = 12 if j.pay_period == "year" else 1
    return Pay(j.pay_min_month, j.pay_max_month, j.pay_period, j.pay_quote or "", j.pay_min_month * k, j.pay_max_month * k).text()


STAGES_ORDER = ["applied", "shortlisted", "interview", "offer", "hired", "rejected", "withdrawn"]
REACHED_INTERVIEW = {"interview", "offer", "hired"}


def outcome_stats(s: Session) -> dict:
    """Per employer, across all users: applications with a recorded outcome, and how many reached an interview."""
    latest: dict[tuple[str, int], set[str]] = {}
    for o in s.scalars(select(Outcome)):
        latest.setdefault((o.user_id, o.canonical_job_id), set()).add(o.stage)
    jobs = {j.id: j.company_norm for j in s.scalars(select(CanonicalJob).where(CanonicalJob.id.in_({k[1] for k in latest})))} if latest else {}
    out: dict[str, dict] = {}
    for (_, jid), stages in latest.items():
        c = out.setdefault(jobs.get(jid, ""), {"applied": 0, "interview": 0})
        c["applied"] += 1
        c["interview"] += bool(stages & REACHED_INTERVIEW)
    return out


def my_outcomes(s: Session, user_id: str) -> dict[int, str]:
    cur: dict[int, str] = {}
    for o in s.scalars(select(Outcome).where(Outcome.user_id == user_id).order_by(Outcome.id)):
        cur[o.canonical_job_id] = o.stage
    return cur


def judge(j: CanonicalJob, user: User, p: dict, today: date | None = None, stats: dict | None = None, outcome: str | None = None,
          evidence: ResumeEvidence | None = None) -> dict:
    today = today or date.today()
    age = (today - j.posted_on).days if j.posted_on else None
    verdicts = []
    for r in j.requirements:
        v, why = match.verdict({"kind": r.kind, "params": r.params, "label": r.label}, p, today)
        verdicts.append({"id": r.id, "kind": r.kind, "hard": r.hard, "label": r.label, "quote": r.quote, "verdict": v, "why": why})
    verdicts.sort(key=lambda v: (not v["hard"], {"fails": 0, "unknown": 1, "meets": 2}[v["verdict"]]))
    lab = match.label(verdicts)
    mine = {canon_skill(s["name"]).lower() for s in p.get("skills", [])}
    js = skills_in(j.title + "\n" + j.description)
    matched = [s for s in js if satisfied(s, mine)]
    missing = [s for s in js if not satisfied(s, mine)]
    relevance = None
    if j.status == "closed":
        why = "closed"
    elif age is not None and age > settings.stale_after_days:
        why = "stale"
    elif not confirmed_open(j, today):
        why = "unverified"
    elif j.red_flag_quote:
        why = "pay_to_work"
    elif j.pay_max_month is not None and j.pay_max_month < user.min_pay_month:
        why = "below_pay"
    elif j.work_mode != "unknown" and j.work_mode not in (user.work_modes or []):
        why = "work_mode"
    elif lab == "not_eligible":
        why = "not_eligible"
    elif evidence is not None and not readable(j.description):
        why = "missing_description"
    else:
        why = None
        if evidence is not None:
            relevant, relevance = evidence.score(j.title, j.description)
            if not relevant:
                why = "insufficient_overlap"
    rank = {"eligible": 0, "check": 1, "not_eligible": 2}[lab] * 100 - (len(matched) / len(js) * 50 if js else 0) + min(age if age is not None else 99, 99) / 10
    d = {
        "id": j.id, "key": j.key, "company": j.company, "title": j.title, "location": j.location, "city": j.city,
        "job_type": j.job_type, "work_mode": j.work_mode, "work_mode_quote": j.work_mode_quote, "posted": j.posted_on.isoformat() if j.posted_on else None,
        "age_days": age, "aging": age is not None and age > settings.aging_after_days,
        "status": "unknown" if why == "unverified" or (j.status == "open" and not confirmed_open(j, today)) else j.status,
        "check_note": j.check_note, "last_checked_at": j.last_checked_at.isoformat() if j.last_checked_at else None,
        "pay_text": pay_text(j), "pay_quote": j.pay_quote, "red_flag_quote": j.red_flag_quote, "warnings": j.warnings or [],
        "label": lab, "summary": match.summary(verdicts), "verdicts": verdicts,
        "skills": js, "matched_skills": matched, "missing_skills": missing,
        "set_aside": why, "set_aside_text": SET_ASIDE.get(why) if why else None,
        "listings": [{"source": l.source, "source_id": l.source_id, "url": l.url if l.url.startswith("https://") else ""} for l in j.listings],
        "listings_merged": len(j.listings), "extracted_by": j.extracted_by, "rank": rank,
        "company_norm": j.company_norm, "pay_max_month": j.pay_max_month, "outcome": outcome, "relevance": relevance,
    }
    d["potential"] = potential.score(d, p, user.min_pay_month, user.work_modes or [], today.year, stats)
    return d


def inbox(s: Session, user: User, include_set_aside: bool = False, today: date | None = None, sort: str = "potential") -> dict:
    p = profile_dict(s, user.id)
    jobs = s.scalars(select(CanonicalJob).options(selectinload(CanonicalJob.requirements), selectinload(CanonicalJob.listings))).all()
    stats, mine = outcome_stats(s), my_outcomes(s, user.id)
    evidence = _evidence(user)
    judged = [judge(j, user, p, today, stats, mine.get(j.id), evidence) for j in jobs]
    if sort == "potential":  # realistic AND desirable first; unscored (ruled out) last
        key = lambda x: (x["set_aside"] is not None, x["potential"]["score"] is None, -(x["potential"]["score"] or 0), x["rank"])
    else:
        key = lambda x: (x["set_aside"] is not None, x["rank"])
    items = sorted(judged, key=key)
    total_listings = sum(len(j.listings) for j in jobs)
    stages = [{"label": "Listings found", "count": total_listings, "removed": []},
              {"label": "One card per job", "count": len(jobs), "removed": [f"{j.company} (repeat)" for j in jobs for _ in j.listings[1:]]}]
    n = len(jobs)
    for lab, reasons in STAGES:
        if evidence is None and lab == "Relevant to your resume":
            continue
        out = [i for i in items if i["set_aside"] in reasons]
        n -= len(out)
        stages.append({"label": lab, "count": n, "removed": [f"{i['company']}: {i['set_aside_text']}" for i in out]})
    shown = [i for i in items if not i["set_aside"]]
    return {"picks": items if include_set_aside else shown, "shown": len(shown), "set_aside": len(items) - len(shown), "stages": stages}


def job_for_user(s: Session, user: User, job_id: int, today: date | None = None) -> dict | None:
    j = s.get(CanonicalJob, job_id)
    if j is None:
        return None
    d = judge(j, user, profile_dict(s, user.id), today, outcome_stats(s), my_outcomes(s, user.id).get(j.id), _evidence(user))
    d["description"] = j.description
    return d


def _evidence(user: User) -> ResumeEvidence | None:
    if user.resume_text and user.resume_text != _sample_resume():
        return ResumeEvidence.from_text(user.resume_text)
    return None


@lru_cache(maxsize=1)
def _sample_resume() -> str:
    return settings.sample_resume_path.read_text(encoding="utf-8")
