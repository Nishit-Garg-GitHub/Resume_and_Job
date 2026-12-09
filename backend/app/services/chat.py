"""Job-scoped chat.

Fixes three Elip bugs by construction:
* one thread per (user, job) and the prompt holds only that job -> no cross-job answers;
* structured facts (work mode, pay, check date) are passed in -> no denying what the card shows;
* the reader has no tools and claims become pending ProfileClaim rows -> no silent profile
  writes and no surprise searches.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..llm import Reader
from ..llm.grounding import grounded
from ..models import ChatMessage, ChatThread, ProfileClaim
from .picks import job_for_user
from .profile import add_skill, get_user, profile_dict


def thread_for(s: Session, user_id: str, job_id: int) -> ChatThread:
    t = s.scalar(select(ChatThread).where(ChatThread.user_id == user_id, ChatThread.canonical_job_id == job_id))
    if t is None:
        t = ChatThread(user_id=user_id, canonical_job_id=job_id)
        s.add(t)
        s.commit()
    return t


def _messages(s: Session, thread_id: int) -> list[ChatMessage]:
    return list(s.scalars(select(ChatMessage).where(ChatMessage.thread_id == thread_id).order_by(ChatMessage.id)))


def thread_view(s: Session, user_id: str, job_id: int) -> dict:
    t = s.scalar(select(ChatThread).where(ChatThread.user_id == user_id, ChatThread.canonical_job_id == job_id))
    if t is None:
        return {"job_id": job_id, "messages": []}
    msgs = _messages(s, t.id)
    by_msg: dict[int, list[dict]] = {}
    if msgs:
        for c in s.scalars(select(ProfileClaim).where(ProfileClaim.user_id == user_id, ProfileClaim.message_id.in_([m.id for m in msgs])).order_by(ProfileClaim.id)):
            by_msg.setdefault(c.message_id, []).append({"id": c.id, "item": c.item, "user_words": c.user_words, "status": c.status})
    return {"job_id": job_id, "messages": [{"id": m.id, "role": m.role, "text": m.text, "quotes": m.quotes or [], "dropped_quotes": m.dropped_quotes,
                                            "claims": by_msg.get(m.id, [])} for m in msgs]}


def ask(s: Session, user_id: str, job_id: int, question: str, reader: Reader) -> dict:
    user = get_user(s, user_id)
    job = job_for_user(s, user, job_id)
    if job is None:
        raise LookupError("job not found")
    t = thread_for(s, user_id, job_id)
    history = [{"role": m.role, "text": m.text} for m in _messages(s, t.id)]
    s.add(ChatMessage(thread_id=t.id, role="user", text=question[:2000]))
    s.flush()
    profile = profile_dict(s, user_id)
    prompt_profile = {k: v for k, v in profile.items() if k not in ("skills", "experience")}
    prompt_profile["skills"] = [f"{x['name']} ({x['source']})" for x in profile["skills"]]
    prompt_profile["experience"] = [f"{e.get('role')} at {e.get('company')}, {e.get('months')} months" for e in profile["experience"]]
    out = reader.answer(job, prompt_profile, history, question) or {}
    quotes = [str(q) for q in (out.get("quotes") or []) if isinstance(q, str)]
    ok = [q for q in quotes if grounded(q, job["description"])][:3]
    reply = ChatMessage(thread_id=t.id, role="assistant", text=str(out.get("answer") or "No answer came back."), quotes=ok, dropped_quotes=len(quotes) - len(ok))
    s.add(reply)
    s.flush()
    have = {x["name"].lower() for x in profile["skills"]}
    for c in out.get("profile_claims") or []:
        if isinstance(c, dict) and c.get("item") and str(c["item"]).lower() not in have:
            s.add(ProfileClaim(user_id=user_id, message_id=reply.id, item=str(c["item"])[:80], user_words=str(c.get("user_words") or question)[:300]))
    s.commit()
    return thread_view(s, user_id, job_id)


def resolve_claim(s: Session, user_id: str, claim_id: int, action: str) -> ProfileClaim:
    c = s.get(ProfileClaim, claim_id)
    if c is None or c.user_id != user_id:
        raise LookupError("claim not found")
    if c.status == "pending":
        if action == "save":
            add_skill(s, user_id, c.item, source="self_reported")
            c.status = "saved"
        else:
            c.status = "dismissed"
        s.commit()
    return c
