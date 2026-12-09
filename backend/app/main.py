"""HTTP API.

Route shapes deliberately follow Elip's own (/api/v1/me, /me/inbox, /resumes, /jobs/...),
so the two can be compared endpoint by endpoint. Differences are the fixes:
  * chat is scoped in the URL: POST /api/v1/jobs/{job_id}/chat
  * profile changes from chat need POST /api/v1/me/claims/{id}
  * CORS lists origins explicitly, with credentials; never "*"
  * every response carries CSP, HSTS, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy

"""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
import hashlib
import io
import os
import re
import secrets
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from . import db
from .access import (MAX_FILE_BYTES, MAX_TEXT_CHARS, PUBLIC_DEMO, ApiWriteLimits,
                     current_user, profile_id, require_admin, require_visitor, start_session)
from .config import settings
from .llm import get_reader
from .llm.offline import OfflineReader
from .models import CanonicalJob, ProfileFact, ResumeDocument, TailoringDraft, User
from .pipeline import run as pipeline_run
from .pipeline.sources import snapshot
from .services import master as master_svc
from .services import chat as chat_svc
from .services import picks as picks_svc
from .services import profile as profile_svc
from .services.relevance import ResumeEvidence, readable

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
PAGE_CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
SECURITY_HEADERS = {
    "Content-Security-Policy": API_CSP,
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


def seed(session: Session) -> None:
    """First run: load the Indeed snapshot and give the demo user the sample resume."""
    reader = OfflineReader()
    if not session.scalar(select(func.count()).select_from(CanonicalJob)):
        pipeline_run.run(session, snapshot(settings.snapshot_path), reader)
    demo = profile_svc.get_user(session, PUBLIC_DEMO)
    if not demo.resume_text:
        profile_svc.ingest_resume(session, PUBLIC_DEMO, settings.sample_resume_path.read_text(encoding="utf-8"), reader)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    with db.SessionLocal() as s:
        seed(s)
    yield


app = FastAPI(title="Verified Picks API", version="1.0.0", lifespan=lifespan)
app.add_middleware(ApiWriteLimits)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-User-Id", "Authorization"])
app.post("/api/v1/session")(start_session)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        resp.headers.setdefault(k, v)
    if not request.url.path.startswith("/api/"):
        resp.headers["Content-Security-Policy"] = PAGE_CSP  # the web app itself
    else:
        resp.headers["Cache-Control"] = "no-store"
    return resp


# ------------------------------------------------------------------ schemas
class Prefs(BaseModel):
    min_pay_month: int | None = Field(default=None, ge=0, le=10_000_000)
    work_modes: list[str] | None = None


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ClaimIn(BaseModel):
    action: str = Field(pattern="^(save|dismiss)$")


class RunIn(BaseModel):
    sources: list[Literal["snapshot", "github_india", "greenhouse", "lever", "ashby", "live"]] = Field(default_factory=lambda: ["snapshot"], max_length=6)
    greenhouse: list[str] = Field(default_factory=list, max_length=10)
    lever: list[str] = Field(default_factory=list, max_length=10)
    ashby: list[str] = Field(default_factory=list, max_length=10)
    roles: list[Literal["ai_ml", "data_science", "product", "backend", "frontend", "full_stack", "software"]] = Field(default_factory=list, max_length=7)
    github_limit: int | None = Field(default=None, ge=1, le=2000)  # for "github_india": read only the first N rows
    use_model: bool = False  # bulk ingest uses the rules reader; the model reads on demand in chat


# ------------------------------------------------------------------ routes
@app.get("/api/v1/health")
def health():
    result = {"ok": True, "reader": get_reader().name, "tailoring_structured_output": True}
    commit = os.getenv("RENDER_GIT_COMMIT", "")
    if re.fullmatch(r"[0-9a-f]{40}", commit, re.I):
        result["commit"] = commit
    return result


@app.get("/api/v1/me")
def me(user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    document = s.get(ResumeDocument, user.id)
    return {"id": user.id, "prefs": {"min_pay_month": user.min_pay_month, "work_modes": user.work_modes},
            "facts": profile_svc.facts_view(s, user.id), "unconfirmed": user.unconfirmed or [], "has_resume": bool(user.resume_text),
            "resume_filename": document.filename if document else None}


@app.patch("/api/v1/me/prefs")
def set_prefs(body: Prefs, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    u = s.get(User, user.id)
    if body.min_pay_month is not None:
        u.min_pay_month = body.min_pay_month
    if body.work_modes is not None:
        u.work_modes = [m for m in body.work_modes if m in ("remote", "hybrid", "onsite")]
    s.commit()
    return {"min_pay_month": u.min_pay_month, "work_modes": u.work_modes}


@app.post("/api/v1/resumes")
async def upload_resume(file: UploadFile | None = File(default=None), text: str | None = Form(default=None),
                        create_profile: bool = Form(default=False), token: str = Depends(require_visitor),
                        user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    content, links, pdf = await _read_document(file, text, "resume")
    selector = secrets.token_urlsafe(18) if create_profile or user.id == PUBLIC_DEMO else None
    uid = profile_id(token, selector) if selector else user.id
    filename = _filename(file.filename if file else "resume.txt")
    result = await run_in_threadpool(profile_svc.ingest_resume, s, uid, content, OfflineReader(), links, filename, pdf)
    return result | {"profile": selector}


def _filename(name: str | None) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", "", re.split(r"[/\\]", name or "resume.pdf")[-1])[:255] or "resume.pdf"


@app.get("/api/v1/me/resume/original")
def original_resume(user: User = Depends(current_user), _: str = Depends(require_visitor), s: Session = Depends(db.get_session)):
    document = s.get(ResumeDocument, user.id)
    if document is None or not document.pdf:
        raise HTTPException(404, "This profile has no original PDF. Upload the original PDF to enable comparison.")
    from urllib.parse import quote

    return Response(document.pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.filename)}"})


def _document_text(data: bytes, name: str, label: str) -> tuple[str, list[dict]]:
    from .tailor.pdftext import pdf_links, read_any

    is_pdf = data[:4] == b"%PDF"
    if label == "job description" and name.lower().endswith(".docx") and not is_pdf:
        from .tailor.docx import docx_text
        try:
            return docx_text(data), []
        except ValueError as exc:
            raise HTTPException(422, "Couldn't read this DOCX. Upload an unlocked DOCX, PDF, or TXT file.") from exc
    if not is_pdf and not name.lower().endswith(".txt"):
        raise HTTPException(422, f"Upload a readable PDF or plain-text {label}.")
    try:
        if is_pdf:
            from pypdf import PdfReader

            pdf = PdfReader(io.BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages) > 20:
                raise HTTPException(422, f"Upload an unlocked {label} PDF with at most 20 pages.")
        return read_any(data, "document.pdf" if is_pdf else "document.txt"), pdf_links(data) if is_pdf and label == "resume" else []
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, f"Couldn't read the {label}. Try a text-based PDF or a plain-text file.") from exc


async def _read_document(file: UploadFile | None, text: str | None, label: str) -> tuple[str, list[dict], bytes | None]:
    links: list[dict] = []
    pdf = None
    if file is not None:
        data = await file.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, f"Each {label} file must be under 5 MB.")
        content, links = await run_in_threadpool(_document_text, data, file.filename or "", label)
        if label == "resume" and data.startswith(b"%PDF"):
            pdf = data
    else:
        content = (text or "").strip()
    if len(content) > MAX_TEXT_CHARS:
        raise HTTPException(413, f"The {label} has too much text.")
    if len(content) < 80 or (label == "job description" and not readable(content)):
        raise HTTPException(422, f"Couldn't read enough text from that {label}. Try a text-based PDF or paste the text.")
    return content, links, pdf


@app.get("/api/v1/sample/resume")
def sample_resume():
    """The built-in sample candidate's resume as text, so any page can try the tool without a file."""
    from fastapi.responses import PlainTextResponse
    return PlainTextResponse(settings.sample_resume_path.read_text(encoding="utf-8"))


@app.post("/api/v1/me/sample")
def load_sample(user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    """Load the sample resume into THIS profile (rules reader: instant, no model call). Use a separate profile so yours isn't replaced."""
    from .llm.offline import OfflineReader
    return profile_svc.ingest_resume(s, user.id, settings.sample_resume_path.read_text(encoding="utf-8"), OfflineReader())


@app.post("/api/v1/me/skills")
def add_skill(body: SkillIn, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    f = profile_svc.add_skill(s, user.id, body.name, "user")
    return {"id": f.id, "name": f.value["name"], "source": f.source}


@app.delete("/api/v1/me/skills/{fact_id}")
def remove_skill(fact_id: int, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    f = s.get(ProfileFact, fact_id)
    if f is None or f.user_id != user.id or f.field != "skill":
        raise HTTPException(404, "Skill not found")
    s.delete(f)
    s.commit()
    return {"deleted": fact_id}


@app.get("/api/v1/me/inbox")
def inbox(include_set_aside: bool = False, sort: str = "potential", user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    return picks_svc.inbox(s, user, include_set_aside, sort=sort if sort in ("potential", "match") else "potential")


class OutcomeIn(BaseModel):
    stage: str = Field(pattern="^(applied|shortlisted|interview|offer|hired|rejected|withdrawn)$")


@app.post("/api/v1/jobs/{job_id}/outcome")
def record_outcome(job_id: int, body: OutcomeIn, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    """Stage 2: record what happened after applying. These rows are what a hiring model is trained and calibrated on."""
    from .models import Outcome
    if s.get(CanonicalJob, job_id) is None:
        raise HTTPException(404, "Job not found")
    s.add(Outcome(user_id=user.id, canonical_job_id=job_id, stage=body.stage))
    s.commit()
    return {"job_id": job_id, "stage": body.stage}


@app.post("/api/v1/me/chat")
def master_chat(body: ChatIn, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    return master_svc.reply(s, user, body.text)


@app.get("/api/v1/jobs/{job_id}")
def job(job_id: int, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    d = picks_svc.job_for_user(s, user, job_id)
    if d is None:
        raise HTTPException(404, "Job not found")
    return d


@app.get("/api/v1/jobs/{job_id}/chat")
def get_chat(job_id: int, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    if s.get(CanonicalJob, job_id) is None:
        raise HTTPException(404, "Job not found")
    return chat_svc.thread_view(s, user.id, job_id)


@app.post("/api/v1/jobs/{job_id}/chat")
def post_chat(job_id: int, body: ChatIn, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    try:
        return chat_svc.ask(s, user.id, job_id, body.text, get_reader())
    except LookupError:
        raise HTTPException(404, "Job not found")


@app.post("/api/v1/me/claims/{claim_id}")
def claim(claim_id: int, body: ClaimIn, user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    try:
        c = chat_svc.resolve_claim(s, user.id, claim_id, body.action)
    except LookupError:
        raise HTTPException(404, "Claim not found")
    return {"id": c.id, "status": c.status, "item": c.item}


def _resume_profile(text: str) -> dict:
    parsed = OfflineReader().parse_resume(text)
    profile = {key: (parsed.get(key) or {}).get("value") for key in profile_svc.SCALARS}
    return profile | {"skills": parsed.get("skills") or [], "experience": parsed.get("experience") or []}


def _auto_targets(s: Session, user: User, text: str, saved: bool, k: int = 5) -> tuple[list, dict]:
    """Rank single-job targets and count each reason a listing did not qualify."""
    from .pipeline.verify import confirmed_open

    report = dict(checked=0, unavailable=0, missing_description=0, eligibility_conflicts=0,
                  eligibility_unconfirmed=0, insufficient_overlap=0, suitable=0)
    if saved:
        profile = profile_svc.profile_dict(s, user.id)
    else:
        profile = _resume_profile(text)
    evidence = ResumeEvidence.from_text(text)
    jobs = s.scalars(select(CanonicalJob).options(selectinload(CanonicalJob.requirements), selectinload(CanonicalJob.listings))).all()
    stats, today = picks_svc.outcome_stats(s), date.today()
    ranked = []
    for job in jobs:
        report["checked"] += 1
        if not confirmed_open(job, today) or (job.posted_on and (today - job.posted_on).days > settings.stale_after_days):
            report["unavailable"] += 1
            continue
        if not readable(job.description):
            report["missing_description"] += 1
            continue
        pick = picks_svc.judge(job, user, profile, today, stats, evidence=evidence)
        if pick["set_aside"] and pick["set_aside"] != "insufficient_overlap":
            report["eligibility_conflicts"] += 1
            continue
        if pick["label"] == "check":
            report["eligibility_unconfirmed"] += 1
            continue
        if pick["set_aside"] == "insufficient_overlap":
            report["insufficient_overlap"] += 1
            continue
        ranked.append((job, pick["potential"]["score"] or 0, pick["relevance"]))
    report["suitable"] = len(ranked)
    ranked.sort(key=lambda item: (-item[1], -item[2], item[0].id))
    return [(job, score) for job, score, _ in ranked[:k]], report


@app.post("/api/v1/tailor")
async def tailor_resume(resume: UploadFile | None = File(default=None), jd_file: UploadFile | None = File(default=None),
                        jd_text: str | None = Form(default=None), job_id: int | None = Form(default=None),
                        company: str = Form(default=""), role: str = Form(default=""), confirm: str = Form(default=""),
                        pages: int = Form(default=1), use_saved_resume: bool = Form(default=False), job_url: str | None = Form(default=None),
                        general: bool = Form(default=False), editable: bool = Form(default=False), token: str = Depends(require_visitor),
                        user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    """Generate one tailored resume, or a general optimization if no automatic target qualifies."""
    from .tailor import run as tailor_run

    saved = resume is None and use_saved_resume and bool(user.resume_text)
    attachment = None
    if resume is not None:
        r_text, links, _ = await _read_document(resume, None, "resume")
        r_name = _filename(resume.filename)
    elif saved:
        attachment = s.get(ResumeDocument, user.id)
        r_text, links, r_name = user.resume_text, user.resume_links or [], attachment.filename if attachment else "resume.txt"
    else:
        raise HTTPException(422, "Upload a resume or save one on your profile first")

    targets, diagnostics, job, link, listing_warning = [], None, None, None, None
    target_count = sum((job_id is not None, bool(job_url and job_url.strip()), jd_file is not None, jd_text is not None, general))
    if target_count > 1:
        raise HTTPException(422, "Choose one job, job description or URL per request.")
    if job_id is not None:
        job = s.get(CanonicalJob, job_id)
        if job is None:
            raise HTTPException(404, "Job not found")
        pick = picks_svc.judge(job, user, profile_svc.profile_dict(s, user.id) if saved else _resume_profile(r_text))
        listing_warning = pick["set_aside_text"]
        if not readable(job.description):
            raise HTTPException(422, "This job has no readable employer description. Upload or paste the description to tailor for it.")
    elif job_url and job_url.strip():
        from .tailor import joblink

        if len(job_url) > 2000:
            raise HTTPException(422, "That job URL is too long.")
        try:
            post = await run_in_threadpool(joblink.fetch, job_url.strip())
        except (joblink.JobLinkError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        jd = post.text
        company, role = company or post.company, role or post.title
        link = {"url": post.url, "source": post.source, "location": post.location}
    elif jd_file is not None or jd_text is not None:
        jd, _, _ = await _read_document(jd_file, jd_text, "job description")
        link = {"url": None, "source": "description file" if jd_file else "pasted text", "location": ""}
    elif not general:
        targets, diagnostics = await run_in_threadpool(_auto_targets, s, user, r_text, saved)
        job = targets[0][0] if targets else None
        general = job is None

    if job is not None:
        jd = f"{job.title}\n{job.description}"
        company, role = job.company, job.title
    elif general:
        jd = None

    options = {"company": company.strip()[:80], "role": role.strip()[:120], "confirmed": [x.strip() for x in confirm.split(",") if x.strip()][:30],
               "max_pages": max(1, min(pages, 3)), "links": links, "preserve_content": True}
    try:
        out = await run_in_threadpool(tailor_run, r_text, jd, **options)
    except ValueError as exc:
        raise HTTPException(422, f"Couldn't read the resume: {exc}") from exc
    res = out.result
    source = {"kind": "upload" if resume is not None else "profile", "name": r_name}
    version = _resume_version(r_text, links)
    meta = {"mode": "general" if general else "targeted", "diagnostics": diagnostics,
            "job": ({"id": job.id, "title": role, "company": company} if job is not None
                    else {"id": None, "title": res.jd.title, "company": res.jd.company, **link} if link else None),
            "source": source, "resume_version": version, "original_pdf_available": bool(attachment and attachment.pdf),
            "listing_warning": listing_warning,
            "targets": [{"id": j.id, "company": j.company, "title": j.title, "location": j.location, "score": sc} for j, sc in targets]}
    draft = None
    if editable and saved:
        owner = profile_id(token, "tailoring-drafts")
        previous = s.scalars(select(TailoringDraft).where(TailoringDraft.owner == owner).order_by(TailoringDraft.created_at.desc()).offset(4)).all()
        for old in previous:
            s.delete(old)
        draft = TailoringDraft(id=secrets.token_urlsafe(24), owner=owner, user_id=user.id,
                               inputs={"jd": jd, "options": options, "meta": meta}, decisions=res.decisions)
        s.add(draft)
        s.commit()
    return _tailor_response(out, meta, draft.id if draft else None, draft.version if draft else None)


def _resume_version(text: str, links: list[dict]) -> str:
    import json

    return hashlib.sha256(json.dumps([text, links], sort_keys=True).encode()).hexdigest()[:16]


class DraftEdit(BaseModel):
    version: int = Field(ge=1)
    bullet_id: str = Field(min_length=1, max_length=80)
    action: Literal["accept", "restore", "edit", "regenerate"]
    text: str = Field(default="", max_length=1500)


@app.post("/api/v1/tailor/{draft_id}/review")
async def review_tailor(draft_id: str, body: DraftEdit, token: str = Depends(require_visitor),
                        user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    from .tailor import run as tailor_run

    draft = s.get(TailoringDraft, draft_id)
    if draft is None or draft.owner != profile_id(token, "tailoring-drafts") or draft.user_id != user.id:
        raise HTTPException(404, "This tailoring draft is unavailable in the active profile.")
    meta = draft.inputs["meta"]
    if body.version != draft.version or _resume_version(user.resume_text, user.resume_links or []) != meta["resume_version"]:
        raise HTTPException(409, "The draft or original resume changed. Open the latest version before editing.")
    prior = {row["bullet_id"]: row for row in draft.decisions}
    selected = prior.get(body.bullet_id)
    if not selected:
        raise HTTPException(404, "Bullet not found in this draft.")
    overrides = {body.bullet_id: selected["original_text"] if body.action == "restore" else body.text.strip()} if body.action in {"restore", "edit"} else None
    if body.action == "accept":
        selected["change_reason"] = "Accepted by the candidate. " + selected["change_reason"].removeprefix("Accepted by the candidate. ")
    try:
        out = await run_in_threadpool(tailor_run, user.resume_text, draft.inputs["jd"], **draft.inputs["options"], overrides=overrides,
                                      regenerate=body.bullet_id if body.action == "regenerate" else None, prior=prior)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    written = s.execute(update(TailoringDraft).where(TailoringDraft.id == draft_id, TailoringDraft.version == body.version)
                        .values(version=body.version + 1, decisions=out.result.decisions))
    if not written.rowcount:
        raise HTTPException(409, "Another review updated this draft. Generate a fresh result before editing again.")
    s.commit()
    return _tailor_response(out, meta, draft_id, body.version + 1)


def _tailor_response(out, meta: dict, draft_id: str | None, version: int | None) -> dict:
    import base64

    from .tailor import kb
    from .tailor.engine import entry_text, skills_in

    res = out.result
    kw_by_name = {k.kw.name: k.kw.surface for k in res.statuses}
    projects = [{"title": e.title, "kept": True, "matches": [kw_by_name[n] for n in sorted(skills_in(entry_text(e) + " " + (e.tech or ""))) if n in kw_by_name]}
                for e in res.resume.projects]
    projects += [{"title": d.removeprefix("Project: ").split(" (")[0], "kept": False, "matches": []} for d in res.dropped if d.startswith("Project: ")]
    return meta | {
        "draft": {"id": draft_id, "version": version} if draft_id else None,
        "execution": res.execution, "decisions": res.decisions, "evidence": res.evidence, "requirements": res.qualifications,
        "headline": res.resume.headline, "pages": out.check["pages"], "job_family": res.jd.family, "seniority": res.jd.seniority,
        "projects": projects,
        "files": {"resume": {"name": out.resume_name, "pdf_base64": base64.b64encode(out.resume_pdf).decode()},
                  "report": {"name": out.report_name, "pdf_base64": base64.b64encode(out.report_pdf).decode()}},
        "scores": out.scores, "reader": res.reader, "ats_check": [{"ok": ok, "text": t} for ok, t in out.check["items"]],
        "keywords": [{"keyword": k.kw.surface, "name": k.kw.name, "required": k.kw.required, "weight": k.kw.weight, "status": k.status, "evidence": k.evidence, "soft": k.kw.soft,
                      "cluster": kb.cluster(k.kw.name), "related": k.related} for k in res.statuses],
        "changes": [{"before": b, "after": a, "notes": n} for b, a, n in res.bullet_changes],
        "summary": res.resume.summary, "summary_note": res.summary_note, "candidate": res.resume.name,
        "tailored_text": out.check["text"],
        "dropped": res.dropped, "rejected": [{"proposal": p, "reason": w} for _, p, w in res.rejected],
    }


@app.post("/api/v1/pipeline/run", dependencies=[Depends(require_admin)])
def run_pipeline(body: RunIn, s: Session = Depends(db.get_session)):
    """Refresh permitted public employer boards and the optional credited GitHub source."""
    import httpx

    from .pipeline.sources import ashby, github_india, greenhouse, lever

    sources = set(body.sources)
    if "live" in sources:
        sources.update({"greenhouse", "lever", "ashby", "github_india"})
    boards = [(source, board, adapter) for source, requested, configured, adapter in (
        ("greenhouse", body.greenhouse, settings.greenhouse_boards, greenhouse),
        ("lever", body.lever, settings.lever_boards, lever),
        ("ashby", body.ashby, settings.ashby_boards, ashby),
    ) for board in dict.fromkeys(requested or (configured if source in sources else []))]
    if len(boards) > 30 or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", board) for _, board, _ in boards):
        raise HTTPException(422, "Provide up to 30 valid ATS board names.")

    listings, errors, complete = [], [], {}
    live = {"greenhouse": set(), "lever": set(), "ashby": set()}
    if "snapshot" in body.sources:
        listings += list(snapshot(settings.snapshot_path))
    with httpx.Client(timeout=settings.verify_timeout_s, trust_env=False) as client:
        for source, board, adapter in boards:
            try:
                rows, ids = adapter(board, client)
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                errors.append(f"{source}/{board}: {type(exc).__name__}")
                continue
            listings.extend(rows)
            complete[source, board] = ids
            live[source].update(ids)
        if "github_india" in sources:
            try:
                listings += github_india.load(client, limit=body.github_limit)
            except (httpx.HTTPError, ValueError) as exc:
                errors.append(f"github_india: {type(exc).__name__}")
    if body.roles:
        from .tailor.jd import FAMILIES

        patterns = [FAMILIES[key] for key in body.roles]
        listings = [row for row in listings if any(re.search(pattern, row.title, re.I) for pattern in patterns)]
    rep = pipeline_run.run(s, listings, get_reader() if body.use_model else OfflineReader(), live, complete_boards=complete)
    rep.errors[:0] = errors
    return rep.__dict__ | ({"attribution": github_india.ATTRIBUTION} if "github_india" in sources else {})


# ------------------------------------------------------------------ web app (built frontend), same origin
_DIST = settings.snapshot_path.parents[3] / "frontend" / "dist"
if _DIST.is_dir():
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        return FileResponse(_DIST / "index.html")
