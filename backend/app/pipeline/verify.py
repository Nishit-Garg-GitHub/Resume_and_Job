"""Liveness: is the listing still there at its source?

* snapshot listings: trusted as of their fetch date, and the note says so;
* ATS listings (Greenhouse / Lever): open while the job id is in the board's live feed;
* anything else with a URL: an HTTP GET; 404/410 or a redirect to a search page means closed.

Age-based staleness is applied later, at read time, so it moves with the calendar.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from ..config import settings


@dataclass
class Check:
    status: str  # open|closed|unknown
    note: str
    checked_at: datetime


def _now() -> datetime:
    return datetime.now(timezone.utc)


def verify_listing(source: str, url: str, raw: dict, client: httpx.Client | None = None, live_ids: set[str] | None = None) -> Check:
    if source == "github_india":
        board = raw.get("ats")
        if raw.get("ats_status") == "closed":
            return Check("closed", f"The employer's {board} job board no longer lists it", _now())
        confirmed = f"Confirmed on the employer's {board} job board; " if raw.get("ats_status") == "open" else ""
        return Check("open", f"{confirmed}listed as open on the company's career page in the india-tech-jobs list (generated {raw.get('generated') or 'unknown'})", _now())
    if source == "indeed_snapshot":
        return Check("open", f"Resolved on Indeed when fetched ({raw.get('fetched', 'snapshot')})", _now())
    if source in ("greenhouse", "lever") and live_ids is not None:
        sid = str(raw.get("id", ""))
        return Check("open" if sid in live_ids else "closed", f"{'In' if sid in live_ids else 'Missing from'} the {source} board feed", _now())
    if not url.startswith("https://"):
        return Check("unknown", "No checkable https URL", _now())
    own = client is None
    client = client or httpx.Client(timeout=settings.verify_timeout_s, follow_redirects=True, headers={"User-Agent": "VerifiedPicksBot/1.0 (+liveness check)"})
    try:
        r = client.get(url)
        if r.status_code in (404, 410):
            return Check("closed", f"Source returned HTTP {r.status_code}", _now())
        final = str(r.url).lower()
        if any(p in final for p in ("/jobs/search", "job-not-found", "expired", "no-longer-available")):
            return Check("closed", "Source redirected to a search or expired page", _now())
        if r.status_code < 400:
            return Check("open", f"Source returned HTTP {r.status_code}", _now())
        return Check("unknown", f"Source returned HTTP {r.status_code}", _now())
    except httpx.HTTPError as e:
        return Check("unknown", f"Could not reach source ({type(e).__name__})", _now())
    finally:
        if own:
            client.close()
