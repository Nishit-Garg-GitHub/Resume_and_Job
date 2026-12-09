"""Browser visitor credentials and size limits for API requests."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from . import db
from .config import settings
from .llm.offline import OfflineReader
from .models import User, VisitorSession
from .services import profile

COOKIE = "vp_visitor"
PUBLIC_DEMO = "public-demo-v2"
MAX_FILE_BYTES = 5_000_000
MAX_TEXT_CHARS = 100_000
SESSION_SECONDS = 60 * 60 * 24 * 365
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_PROFILE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_DEMO_READS = {"/api/v1/me/chat", "/api/v1/tailor", "/api/v1/resumes"}


def _cookie_token(request: Request) -> str | None:
    token = request.cookies.get(f"__Host-{COOKIE}") or request.cookies.get(_cookie_name(request), "")
    return token if _TOKEN.fullmatch(token) else None


def _cookie_name(request: Request) -> str:
    return f"__Host-{COOKIE}" if _is_https(request) else COOKIE


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("origin") == f"https://{request.url.netloc}"


def visitor(request: Request, s: Session) -> str | None:
    token = _cookie_token(request)
    if token:
        record = s.get(VisitorSession, hashlib.sha256(token.encode()).hexdigest())
        if record and record.expires_at > time.time():
            return token
    return None


def require_visitor(request: Request, s: Session = Depends(db.get_session)) -> str:
    token = visitor(request, s)
    if not token:
        raise HTTPException(401, "Start a private browser session before continuing.")
    return token


def start_session(request: Request, response: Response, s: Session = Depends(db.get_session)) -> dict:
    token = visitor(request, s)
    if not token:
        token = secrets.token_urlsafe(32)
        s.add(VisitorSession(digest=hashlib.sha256(token.encode()).hexdigest(), expires_at=int(time.time()) + SESSION_SECONDS))
        s.commit()
        response.set_cookie(_cookie_name(request), token, httponly=True, samesite="lax",
                            secure=_is_https(request), max_age=SESSION_SECONDS)
    scope = hmac.new(token.encode(), b"local profile preferences", hashlib.sha256).hexdigest()[:24]
    return {"ok": True, "scope": scope}


def profile_id(token: str, selector: str) -> str:
    return hmac.new(token.encode(), selector.encode(), hashlib.sha256).hexdigest()


def current_user(request: Request, s: Session = Depends(db.get_session)) -> User:
    selector = request.headers.get("X-User-Id", "demo")
    if not _PROFILE.fullmatch(selector):
        raise HTTPException(400, "Invalid profile selector.")
    token = visitor(request, s)
    read_only = request.method == "GET" or request.url.path in _DEMO_READS or request.url.path.startswith("/api/v1/tailor/")
    if selector == "demo":
        private = s.get(User, profile_id(token, selector)) if token else None
        if private is not None:
            return private
        if read_only:
            return profile.get_user(s, PUBLIC_DEMO)
    if not token:
        raise HTTPException(401, "Start a private browser session before continuing.")
    uid = profile_id(token, selector)
    if read_only and request.url.path != "/api/v1/resumes":
        return s.get(User, uid) or User(id=uid, resume_text="", min_pay_month=5000, work_modes=["remote", "hybrid", "onsite"], unconfirmed=[])
    private = profile.get_user(s, uid)
    if selector == "demo" and not private.resume_text:
        profile.ingest_resume(s, private.id, settings.sample_resume_path.read_text(encoding="utf-8"), OfflineReader())
    return private


def require_admin(request: Request) -> None:
    configured = settings.ingestion_admin_token
    if not configured:
        raise HTTPException(503, "Ingestion is disabled until an administrator configures access.")
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(token.encode(), configured.encode()):
        raise HTTPException(401, "Ingestion requires an administrator token.")


class ApiWriteLimits:
    """Check browser origin and bound request bytes before multipart parsing, including chunked bodies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/") or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            return await self.app(scope, receive, send)
        request = Request(scope)
        origin = request.headers.get("origin")
        scheme = "https" if _is_https(request) else request.url.scheme
        if origin and origin != f"{scheme}://{request.url.netloc}" and origin not in settings.cors_origins:
            return await JSONResponse({"detail": "This request must come from the Verified Picks site."}, 403)(scope, receive, send)
        upload = request.url.path in {"/api/v1/tailor", "/api/v1/resumes"}
        if upload and not _cookie_token(request):
            return await JSONResponse({"detail": "Start a private browser session before uploading."}, 401)(scope, receive, send)
        limit = 2 * MAX_FILE_BYTES + 256_000 if request.url.path.endswith("/tailor") else MAX_FILE_BYTES + 256_000 if upload else 64_000
        length = request.headers.get("content-length", "")
        if length.isdecimal() and int(length) > limit:
            return await JSONResponse({"detail": "Upload is too large. Each file must be under 5 MB."}, 413)(scope, receive, send)
        messages, total = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            total += len(message.get("body", b""))
            if total > limit:
                return await JSONResponse({"detail": "Upload is too large. Each file must be under 5 MB."}, 413)(scope, receive, send)
            messages.append(message)
            if not message.get("more_body"):
                break
        buffered = iter(messages)

        async def replay():
            message = next(buffered, None)
            return message if message is not None else await receive()

        return await self.app(scope, replay, send)
