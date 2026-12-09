"""HTTP API.

Route shapes deliberately follow Elip's own (/api/v1/me, /me/inbox, /resumes, /jobs/...),
so the two can be compared endpoint by endpoint. Differences are the fixes:
  * chat is scoped in the URL: POST /api/v1/jobs/{job_id}/chat
  * profile changes from chat need POST /api/v1/me/claims/{id}
  * CORS lists origins explicitly, with credentials; never "*"
  * every response carries CSP, HSTS, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy

Auth is a stub: X-User-Id header (default "demo"). Swap in real sessions before production.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import db
from .config import settings
from .llm import get_reader
from .models import CanonicalJob, ProfileFact, User
from .pipeline import run as pipeline_run
from .pipeline.sources import snapshot
from .services import master as master_svc
from .services import chat as chat_svc
from .services import picks as picks_svc
from .services import profile as profile_svc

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
    reader = get_reader()
    if not session.scalar(select(func.count()).select_from(CanonicalJob)):
        pipeline_run.run(session, snapshot(settings.snapshot_path), reader)
    profile_svc.get_user(session, "demo")
    if not session.scalar(select(func.count()).select_from(ProfileFact).where(ProfileFact.user_id == "demo")):
        profile_svc.ingest_resume(session, "demo", settings.sample_resume_path.read_text(encoding="utf-8"), reader)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    with db.SessionLocal() as s:
        seed(s)
    yield


app = FastAPI(title="Verified Picks API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-User-Id"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        resp.headers.setdefault(k, v)
    if not request.url.path.startswith("/api/"):
        resp.headers["Content-Security-Policy"] = PAGE_CSP  # the web app itself
    return resp


def current_user(x_user_id: str | None = Header(default=None), s: Session = Depends(db.get_session)) -> User:
    uid = (x_user_id or "demo").strip()[:64] or "demo"
    return profile_svc.get_user(s, uid)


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
    sources: list[str] = ["snapshot"]
    greenhouse: list[str] = []
    lever: list[str] = []
    github_limit: int | None = Field(default=None, ge=1, le=2000)  # for "github_india": read only the first N rows
    use_model: bool = False  # bulk ingest uses the rules reader; the model reads on demand in chat


# ------------------------------------------------------------------ routes
@app.get("/api/v1/health")
def health():
    return {"ok": True, "reader": get_reader().name}


@app.get("/api/v1/me")
def me(user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    return {"id": user.id, "prefs": {"min_pay_month": user.min_pay_month, "work_modes": user.work_modes},
            "facts": profile_svc.facts_view(s, user.id), "unconfirmed": user.unconfirmed or [], "has_resume": bool(user.resume_text)}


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
                        user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    if file is not None:
        data = await file.read()
        if len(data) > 5_000_000:
            raise HTTPException(413, "Resume must be under 5 MB")
        is_pdf = (file.filename or "").lower().endswith(".pdf") or data[:4] == b"%PDF"
        content = profile_svc.pdf_to_text(data) if is_pdf else data.decode("utf-8", "replace")
        if is_pdf:
            from .tailor.pdftext import pdf_links

            user.resume_links = pdf_links(data)  # kept so tailoring from the saved resume keeps them clickable
    else:
        content = (text or "").strip()
    if len(content) < 80:
        raise HTTPException(422, "Couldn't read enough text from that resume")
    return profile_svc.ingest_resume(s, user.id, content, get_reader())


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


def _auto_targets(s: Session, r_bytes: bytes, r_name: str, k: int = 5) -> list[tuple[CanonicalJob, int]]:
    """Read the resume into a throwaway profile, rank every real job for it, keep the top k that have the employer's own text."""
    import hashlib

    from .llm.offline import NO_POSTING_TEXT, OfflineReader
    from .models import ProfileFact
    from .tailor.pdftext import read_any

    text = read_any(r_bytes, r_name)
    uid = "tailor-" + hashlib.sha1(text.encode()).hexdigest()[:12]
    try:
        profile_svc.ingest_resume(s, uid, text, OfflineReader())
        box = picks_svc.inbox(s, profile_svc.get_user(s, uid), False)
        out = []
        for p in box["picks"]:
            tech = next((f["value"] for f in p["potential"]["factors"] if f["key"] == "technical"), None)
            if p["label"] == "not_eligible" or p["potential"]["score"] is None or tech is None or tech < 0.5:
                continue  # only jobs whose named skills this resume mostly shows
            j = s.get(CanonicalJob, p["id"])
            if j and NO_POSTING_TEXT not in j.description and len(j.description) > 300:
                out.append((j, p["potential"]["score"]))
            if len(out) >= k:
                break
        return out
    finally:  # the throwaway profile never outlives the request
        s.execute(delete(ProfileFact).where(ProfileFact.user_id == uid))
        u = s.get(User, uid)
        if u is not None:
            s.delete(u)
        s.commit()


@app.post("/api/v1/tailor")
async def tailor_resume(resume: UploadFile | None = File(default=None), jd_file: UploadFile | None = File(default=None),
                        jd_text: str | None = Form(default=None), job_id: int | None = Form(default=None),
                        company: str = Form(default=""), role: str = Form(default=""), confirm: str = Form(default=""),
                        pages: int = Form(default=1), use_saved_resume: bool = Form(default=False), job_url: str | None = Form(default=None),
                        user: User = Depends(current_user), s: Session = Depends(db.get_session)):
    """Resume (PDF/text, or the one saved on the profile) + optional JD (PDF, text, or a pick's id) -> tailored resume PDF + report PDF.
    With no JD, the target is the top real picks for this resume."""
    import base64

    targets: list = []
    link = None
    from .tailor import run as tailor_run

    saved_links = None
    if resume is not None:
        r_bytes, r_name = await resume.read(), resume.filename or "resume.pdf"
        if r_bytes[:4] == b"%PDF":
            from .tailor.pdftext import pdf_links

            user.resume_links = pdf_links(r_bytes)
            s.commit()
    elif use_saved_resume and user.resume_text:
        r_bytes, r_name = user.resume_text.encode(), "resume.txt"
        saved_links = user.resume_links or None
    else:
        raise HTTPException(422, "Upload a resume or save one on your profile first")
    if job_id is not None:
        j = s.get(CanonicalJob, job_id)
        if j is None:
            raise HTTPException(404, "Job not found")
        jd, j_name, company, role = f"{j.title}\n{j.description}".encode(), "jd.txt", company or j.company, role or j.title
    elif job_url and job_url.strip():
        import asyncio

        from .tailor import joblink

        try:
            post = await asyncio.to_thread(joblink.fetch, job_url.strip()[:2000])
        except joblink.JobLinkError as e:
            raise HTTPException(422, str(e))
        jd, j_name = f"{post.title}\n{post.text}".encode(), "jd.txt"
        company, role = company or post.company, role or post.title
        link = {"url": post.url, "source": post.source, "location": post.location}
    elif jd_file is not None:
        jd, j_name = await jd_file.read(), jd_file.filename or "jd.pdf"
    elif jd_text and len(jd_text.strip()) > 80:
        jd, j_name = jd_text.encode(), "jd.txt"
    else:
        # no job given: tailor to the real jobs this resume can realistically get (top picks by Hiring Potential)
        targets = _auto_targets(s, r_bytes, r_name)
        if not targets:
            raise HTTPException(422, "No open job with a readable description fits this resume yet. Load real jobs first.")
        jd = "\n\n".join(f"{j.title}\n{j.description}" for j, _ in targets).encode()
        j_name, company, role = "jd.txt", "", "the role"
    if len(r_bytes) > 5_000_000 or len(jd) > 5_000_000:
        raise HTTPException(413, "Files must be under 5 MB")
    try:
        out = tailor_run(r_bytes, jd, company=company.strip()[:80], role=role.strip()[:120],
                         confirmed=[x.strip() for x in confirm.split(",") if x.strip()][:30], max_pages=max(1, min(pages, 3)),
                         resume_filename=r_name, jd_filename=j_name, links=saved_links)
    except ValueError as e:
        raise HTTPException(422, f"Couldn't read the resume: {e}")
    res = out.result
    from .tailor import kb
    from .tailor.engine import entry_text, skills_in

    kw_by_name = {k.kw.name: k.kw.surface for k in res.statuses}
    projects = [{"title": e.title, "kept": True, "matches": [kw_by_name[n] for n in sorted(skills_in(entry_text(e) + " " + (e.tech or ""))) if n in kw_by_name]}
                for e in res.resume.projects]
    projects += [{"title": d.removeprefix("Project: ").split(" (")[0], "kept": False, "matches": []} for d in res.dropped if d.startswith("Project: ")]
    return {
        "job": ({"id": job_id, "title": role, "company": company} if job_id is not None
                else {"id": None, "title": res.jd.title, "company": res.jd.company, **link} if link
                else {"id": None, "title": res.jd.title, "company": res.jd.company, "url": None, "source": "pasted text", "location": ""} if not targets
                else None),
        "projects": projects,
        "files": {"resume": {"name": out.resume_name, "pdf_base64": base64.b64encode(out.resume_pdf).decode()},
                  "report": {"name": out.report_name, "pdf_base64": base64.b64encode(out.report_pdf).decode()}},
        "scores": out.scores, "reader": res.reader, "ats_check": [{"ok": ok, "text": t} for ok, t in out.check["items"]],
        "keywords": [{"keyword": k.kw.surface, "name": k.kw.name, "required": k.kw.required, "weight": k.kw.weight, "status": k.status, "evidence": k.evidence, "soft": k.kw.soft,
                      "cluster": kb.cluster(k.kw.name), "related": k.related} for k in res.statuses],
        "changes": [{"before": b, "after": a, "notes": n} for b, a, n in res.bullet_changes],
        "summary": res.resume.summary, "summary_note": res.summary_note, "candidate": res.resume.name,
        "targets": [{"id": j.id, "company": j.company, "title": j.title, "location": j.location, "score": sc} for j, sc in targets],
        "tailored_text": out.check["text"],
        "source": {"kind": "upload" if resume is not None else "profile", "name": r_name},
        "dropped": res.dropped, "rejected": [{"proposal": p, "reason": w} for _, p, w in res.rejected],
    }


@app.post("/api/v1/pipeline/run")
def run_pipeline(body: RunIn, s: Session = Depends(db.get_session)):
    """Admin: re-ingest. Greenhouse/Lever need outbound network access."""
    import httpx

    from .pipeline.sources import greenhouse, lever

    listings, live = [], {"greenhouse": set(), "lever": set()}
    if "snapshot" in body.sources:
        listings += list(snapshot(settings.snapshot_path))
    with httpx.Client(timeout=20) as c:
        for t in body.greenhouse:
            got, ids = greenhouse(t, c)
            listings += got
            live["greenhouse"] |= ids
        for t in body.lever:
            got, ids = lever(t, c)
            listings += got
            live["lever"] |= ids
    reader = get_reader()
    if "github_india" in body.sources:
        from .llm.offline import OfflineReader
        from .pipeline.sources import github_india

        with httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": "VerifiedPicksBot/1.0 (+liveness check)"}) as c:
            listings += github_india.load(c, limit=body.github_limit)
        if not body.use_model:
            reader = OfflineReader()
    rep = pipeline_run.run(s, listings, reader, live)
    return rep.__dict__ | ({"attribution": __import__("app.pipeline.sources.github_india", fromlist=["x"]).ATTRIBUTION} if "github_india" in body.sources else {})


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
