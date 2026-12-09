"""Profile = a list of facts, each with a source. Nothing reaches it without one."""
from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..llm import Reader
from ..llm.grounding import grounded
from ..llm.vocab import canon_skill
from ..models import ProfileFact, ResumeDocument, User

SCALARS = ("name", "location", "degree", "institution", "grad_year", "year_of_study", "cgpa")


def get_user(s: Session, user_id: str) -> User:
    u = s.get(User, user_id)
    if u is None:
        u = User(id=user_id)
        s.add(u)
        try:
            s.commit()
        except IntegrityError:  # a parallel first request for the same new user created it first
            s.rollback()
            u = s.get(User, user_id)
    return u


def profile_dict(s: Session, user_id: str) -> dict:
    """Flat view used by the matcher and the chat prompt."""
    p: dict = {"skills": [], "experience": []}
    for f in s.scalars(select(ProfileFact).where(ProfileFact.user_id == user_id).order_by(ProfileFact.id)):
        if f.field == "skill":
            p["skills"].append({"id": f.id, "name": f.value["name"], "source": f.source, "evidence": f.evidence})
        elif f.field == "experience":
            p["experience"].append(f.value | {"id": f.id, "evidence": f.evidence})
        else:
            p[f.field] = f.value.get("value")
    return p


def facts_view(s: Session, user_id: str) -> list[dict]:
    return [{"id": f.id, "field": f.field, "value": f.value, "source": f.source, "evidence": f.evidence}
            for f in s.scalars(select(ProfileFact).where(ProfileFact.user_id == user_id).order_by(ProfileFact.id))]


def pdf_to_text(data: bytes) -> str:
    """pdfplumber first: it keeps word spacing and line breaks that pypdf glues together ("Ayush GoyalPilani")."""
    from ..tailor.pdftext import pdf_text

    return pdf_text(data)


def ingest_resume(s: Session, user_id: str, text: str, reader: Reader, links: list[dict] | None = None,
                  filename: str | None = None, pdf: bytes | None = None) -> dict:
    """Parse a resume. Fields without verbatim evidence are dropped and listed, never stored."""
    out = reader.parse_resume(text) or {}
    u = get_user(s, user_id)
    stored, dropped = [], []
    s.execute(delete(ProfileFact).where(ProfileFact.user_id == user_id, ProfileFact.source == "resume"))
    for k in SCALARS:
        v = out.get(k)
        if not isinstance(v, dict) or v.get("value") in (None, "", 0):
            continue
        if grounded(v.get("evidence"), text):
            s.add(ProfileFact(user_id=user_id, field=k, value={"value": v["value"]}, source="resume", evidence=v["evidence"]))
            stored.append(k)
        else:
            dropped.append(f"{k}: {v.get('value')}")
    for e in out.get("experience") or []:
        if isinstance(e, dict) and grounded(e.get("evidence"), text):
            s.add(ProfileFact(user_id=user_id, field="experience", value={"role": str(e.get("role", "")), "company": str(e.get("company", "")), "months": max(0, int(e.get("months") or 0))}, source="resume", evidence=e["evidence"]))
        elif isinstance(e, dict):
            dropped.append(f"experience: {e.get('role')} at {e.get('company')}")
    seen = {x["name"].lower() for x in profile_dict(s, user_id)["skills"] if x["source"] != "resume"}
    n_sk = 0
    for sk in out.get("skills") or []:
        if not isinstance(sk, dict) or not sk.get("name"):
            continue
        name = canon_skill(str(sk["name"]))
        if name.lower() in seen:
            continue
        if grounded(sk.get("evidence"), text, 1) or grounded(sk["name"], text, 1):
            seen.add(name.lower())
            s.add(ProfileFact(user_id=user_id, field="skill", value={"name": name}, source="resume", evidence=sk.get("evidence") or sk["name"]))
            n_sk += 1
        else:
            dropped.append(f"skill: {sk['name']}")
    flags = [f"Check your resume: {f['issue']}" for f in (out.get("flags") or []) if isinstance(f, dict) and grounded(f.get("evidence"), text)]
    u.resume_text, u.unconfirmed, u.resume_links = text, dropped + flags, links or []
    document = s.get(ResumeDocument, user_id)
    if filename:
        if document is None:
            s.add(ResumeDocument(user_id=user_id, filename=filename, pdf=pdf))
        else:
            document.filename, document.pdf = filename, pdf
    elif document is not None:
        s.delete(document)
    s.commit()
    name = out.get("name") or {}
    return {"stored": stored, "skills": n_sk, "dropped": dropped, "flags": flags, "reader": reader.name,
            "candidate": name.get("value") if "name" in stored else None}


def add_skill(s: Session, user_id: str, name: str, source: str = "user") -> ProfileFact:
    get_user(s, user_id)
    name = canon_skill(name)
    for f in s.scalars(select(ProfileFact).where(ProfileFact.user_id == user_id, ProfileFact.field == "skill")):
        if f.value["name"].lower() == name.lower():
            return f
    f = ProfileFact(user_id=user_id, field="skill", value={"name": name}, source=source, evidence=None)
    s.add(f)
    s.commit()
    return f
