"""Job sources. Each yields RawListing objects; nothing downstream knows where they came from.

Priority in production: employer ATS feeds first (exact status, real apply URL), aggregators second.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from html import unescape
from pathlib import Path

import httpx


@dataclass
class RawListing:
    source: str
    source_id: str
    title: str
    company: str
    location: str
    description: str
    url: str
    posted_on: date | None
    raw: dict = field(default_factory=dict)


def _strip_html(s: str) -> str:
    s = s or ""
    if re.search(r"&lt;\s*/?[a-z]", s, re.I):  # some job boards send the HTML itself escaped ("&lt;li&gt;"): unescape first
        s = unescape(s)
    s = re.sub(r"<\s*(br|/p|/li|/h\d)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\n{3,}", "\n\n", unescape(s)).strip()


def snapshot(path: Path) -> Iterable[RawListing]:
    """Indeed listings saved on a fixed date (see data/indeed_snapshot.json)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    for j in data["jobs"]:
        yield RawListing("indeed_snapshot", j["id"], j["title"], j["company"], j["location"], j["desc"], j["url"],
                         date.fromisoformat(j["posted"]) if j.get("posted") else None, {"fetched": data.get("fetched"), "type": j.get("type")})


def greenhouse(board_token: str, client: httpx.Client) -> tuple[list[RawListing], set[str]]:
    """Public Greenhouse Job Board API: https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"""
    r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs", params={"content": "true"})
    r.raise_for_status()
    out = []
    for j in r.json()["jobs"]:
        published = (j.get("first_published") or "")[:10]
        out.append(RawListing("greenhouse", str(j["id"]), j.get("title", ""), board_token, (j.get("location") or {}).get("name", ""),
                              _strip_html(unescape(j.get("content", ""))), j.get("absolute_url", ""),
                              date.fromisoformat(published) if published else None, {"id": j["id"], "board": board_token}))
    return out, {x.source_id for x in out}


def lever(company: str, client: httpx.Client) -> tuple[list[RawListing], set[str]]:
    """Public Lever Postings API: https://api.lever.co/v0/postings/{company}?mode=json"""
    r = client.get(f"https://api.lever.co/v0/postings/{company}", params={"mode": "json"})
    r.raise_for_status()
    out = []
    for j in r.json():
        created = j.get("createdAt")
        posted = datetime.utcfromtimestamp(created / 1000).date() if created else None
        lists = "\n".join(f"{x.get('text', '')}\n{_strip_html(x.get('content', ''))}" for x in j.get("lists", []))
        out.append(RawListing("lever", j["id"], j.get("text", ""), company, (j.get("categories") or {}).get("location", ""),
                              (j.get("descriptionPlain") or "") + "\n" + lists + "\n" + (j.get("additionalPlain") or ""),
                              j.get("hostedUrl", ""), posted, {"id": j["id"], "board": company, "company": company}))
    return out, {x.source_id for x in out}


def ashby(board: str, client: httpx.Client) -> tuple[list[RawListing], set[str]]:
    response = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}").raise_for_status()
    out = []
    for job in response.json()["jobs"]:
        url = job.get("jobUrl") or ""
        jid = job.get("id") or url.rstrip("/").rsplit("/", 1)[-1]
        if not job.get("isListed", True) or not jid or not url or not job.get("title"):
            continue
        posted = (job.get("publishedAt") or "")[:10]
        location = job.get("location") or ("Remote" if job.get("isRemote") else "")
        description = job.get("descriptionPlain") or _strip_html(job.get("descriptionHtml", ""))
        out.append(RawListing("ashby", jid, job["title"], board, location, description, url,
                              date.fromisoformat(posted) if posted else None, {"id": jid, "board": board}))
    return out, {job.source_id for job in out}
