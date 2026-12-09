"""Liveness: is the listing still there at its source?

* snapshot listings: trusted as of their fetch date, and the note says so;
* ATS listings (Greenhouse / Lever): open while the job id is in the board's live feed;
* anything else with a URL: an HTTP GET; 404/410 or a redirect to a search page means closed.

Age-based staleness is applied later, at read time, so it moves with the calendar.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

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
        if raw.get("ats_status") == "open":
            return Check("open", f"Confirmed on the employer's {board} job board via india-tech-jobs", _now())
        return Check("unknown", "Listed by india-tech-jobs. Availability has not been confirmed by the employer.", _now())
    if source == "indeed_snapshot":
        fetched = raw.get("fetched") or ""
        try:
            checked = datetime.fromisoformat(fetched[:10]).replace(tzinfo=timezone.utc)
        except ValueError:
            return Check("unknown", "Snapshot has no verification date", _now())
        return Check("open", f"Resolved on Indeed when fetched ({fetched})", checked)
    if source in ("greenhouse", "lever", "ashby") and live_ids is not None:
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
        return Check("unknown", f"Source returned HTTP {r.status_code}", _now())
    except httpx.HTTPError as e:
        return Check("unknown", f"Could not reach source ({type(e).__name__})", _now())
    finally:
        if own:
            client.close()


def confirmed_open(job, today: date) -> bool:
    if job.status != "open" or not job.last_checked_at:
        return False
    note = job.check_note or ""
    if note.startswith("Resolved on Indeed when fetched ("):
        try:
            checked = date.fromisoformat(note.split("(", 1)[1][:10])
        except ValueError:
            return False
    elif note.startswith(("In the greenhouse board feed", "In the lever board feed", "In the ashby board feed",
                           "Confirmed on the employer's ")):
        checked = job.last_checked_at.date()
    else:
        return False
    return 0 <= (today - checked).days <= settings.availability_max_days
