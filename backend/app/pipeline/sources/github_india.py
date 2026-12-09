"""Real, current jobs from a public GitHub repo: sidtiwari98/india-tech-jobs (CC BY 4.0, rebuilt every morning by ASAI).

Why this source: every row is taken from the company's own career page, carries the date it first went up, and the list only
keeps roles seen open in the last 48 hours. That is better liveness evidence than a saved Indeed page.

What the list does NOT carry is the job description. So we do two things, both honest about what they know:
  * the years-of-experience bracket the list shows ("2-4 yrs") is written into the description as a quoted line, so the
    experience requirement is grounded in the source's own words;
  * when the apply link is a Lever / Greenhouse / Ashby / Workday / SmartRecruiters posting, we call that employer's public job-board API for the full
    description, and a 404 there means the role is closed (it overrides the list).
Rows on other systems (Workday, Oracle, PeopleStrong...) keep only what the list says, and the app tells you the posting text
wasn't read.

Credit (CC BY 4.0): data from https://github.com/sidtiwari98/india-tech-jobs by ASAI. Each job post belongs to its employer.
"""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx

from ...llm.offline import NO_POSTING_TEXT
from . import RawListing, _strip_html

REPO = "sidtiwari98/india-tech-jobs"
LICENSE = "CC-BY-4.0"
FILES = {"early_career": "early-career-0-to-2-years/README.md"}
RAW_URL = "https://raw.githubusercontent.com/{repo}/HEAD/{path}"
ATTRIBUTION = f"Job list: github.com/{REPO} (ASAI, {LICENSE}). Each post belongs to its employer."

_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_YEARS = re.compile(r"\(((?:\d+\s*[-–]\s*\d+|\d+\+?)\s*yrs?)\)\s*$", re.I)
_LEVEL = re.compile(r"\((Entry level|Senior|Mid[- ]level|Lead|Junior)\)\s*$", re.I)
_GEN = re.compile(r"Generated\s+(\d{4}-\d\d-\d\d \d\d:\d\d UTC)")
_DATE = re.compile(r"(\d{4}-\d\d-\d\d)")


def _years_line(years: str | None) -> str:
    """'2-4 yrs' -> a sentence the requirement reader understands. None for no stated years."""
    if not years:
        return ""
    m = re.match(r"(\d+)\s*[-–]\s*(\d+)", years)
    if m:
        return f"Experience asked: {m.group(1)}-{m.group(2)} years"
    m = re.match(r"(\d+)\+?", years)
    return f"Experience asked: {m.group(1)}+ years experience" if m else ""


def parse(md: str) -> tuple[list[dict], str]:
    """Markdown tables -> row dicts, plus the list's own 'generated' stamp."""
    gen = (_GEN.search(md) or [None, ""])[1]
    rows, family = [], ""
    for line in md.splitlines():
        if line.startswith("## "):
            family = line[3:].strip()
            continue
        if not line.startswith("| ") or line.startswith("| ---") or line.startswith("| Company"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) < 5:
            continue
        company_c, role_c, apply_c, loc_c, posted_c = cells[:5]
        company = (_LINK.search(company_c).group(1) if _LINK.search(company_c) else company_c).strip()
        rm = _LINK.search(role_c)
        am = _LINK.search(apply_c)
        if not rm or not am:
            continue
        tail = role_c[rm.end():].strip()
        ym, lm = _YEARS.search(tail), _LEVEL.search(tail)
        dates = _DATE.findall(posted_c)
        rows.append({
            "company": company, "title": rm.group(1).strip(), "asai_url": rm.group(2).split("?")[0], "apply_url": am.group(2),
            "years": ym.group(1) if ym else None, "level": lm.group(1) if lm else None, "location": loc_c.strip() or "India",
            "first_posted": dates[0] if dates else None, "reopened": dates[1] if len(dates) > 1 else None, "family": family,
        })
    return rows, gen


def _ats(url: str) -> tuple[str, str, str] | None:
    """(kind, board, job id) for the ATSs with public job APIs."""
    m = re.match(r"https://jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{20,})(?:[/?#]|$)", url)
    if m:
        return "lever", m.group(1), m.group(2)
    m = re.match(r"https://(?:job-boards|boards)\.(?:eu\.)?greenhouse\.io/([\w.-]+)/jobs/(\d+)(?:[/?#]|$)", url)
    if m:
        return "greenhouse", m.group(1), m.group(2)
    m = re.match(r"https://jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{20,})(?:[/?#]|$)", url)
    if m:
        return "ashby", m.group(1), m.group(2)
    m = re.match(r"https://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([\w.-]+)/(job/[^?#]+)", url)
    if m:
        return "workday", f"{m.group(1)}.{m.group(2)}|{m.group(3)}", m.group(4)
    m = re.match(r"https://jobs\.smartrecruiters\.com/([\w.-]+)/(\d+)", url)
    if m:
        return "smartrecruiters", m.group(1), m.group(2)
    return None


def _fetch_ats(client: httpx.Client, kind: str, board: str, jid: str) -> tuple[str, str | None]:
    """('open'|'closed'|'unknown', description text or None)."""
    try:
        if kind == "lever":
            r = client.get(f"https://api.lever.co/v0/postings/{board}/{jid}")
            if r.status_code == 404:
                return "closed", None
            r.raise_for_status()
            j = r.json()
            lists = "\n".join(f"{x.get('text', '')}\n{_strip_html(x.get('content', ''))}" for x in j.get("lists", []))
            return "open", ((j.get("descriptionPlain") or "") + "\n" + lists + "\n" + (j.get("additionalPlain") or "")).strip()
        if kind == "greenhouse":
            r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{jid}")
            if r.status_code == 404:
                return "closed", None
            r.raise_for_status()
            return "open", _strip_html(r.json().get("content", "")) or None
        if kind == "workday":
            host, site = board.split("|")
            r = client.get(f"https://{host}.myworkdayjobs.com/wday/cxs/{host.split('.')[0]}/{site}/{jid}", headers={"Accept": "application/json"})
            if r.status_code == 404:
                return "closed", None
            r.raise_for_status()
            info = r.json().get("jobPostingInfo") or {}
            return ("open" if info else "unknown"), _strip_html(info.get("jobDescription", "")) or None
        if kind == "smartrecruiters":
            r = client.get(f"https://api.smartrecruiters.com/v1/companies/{board}/postings/{jid}")
            if r.status_code == 404:
                return "closed", None
            r.raise_for_status()
            j = r.json()
            sec = (j.get("jobAd") or {}).get("sections") or {}
            text = "\n".join(_strip_html(str((sec.get(k) or {}).get("text", ""))) for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
            return ("open" if j.get("active", True) else "closed"), text.strip() or None
        r = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
        if r.status_code == 404:
            return "closed", None
        r.raise_for_status()
        for j in r.json().get("jobs", []):
            if (j.get("id") or (j.get("jobUrl") or "").rstrip("/").rsplit("/", 1)[-1]) == jid and j.get("isListed", True):
                return "open", (j.get("descriptionPlain") or _strip_html(j.get("descriptionHtml", ""))) or None
        return "closed", None  # the board is up and this id is not on it
    except (httpx.HTTPError, ValueError):
        return "unknown", None


def load(client: httpx.Client, files: dict[str, str] | None = None, enrich: bool = True, limit: int | None = None,
         text: str | None = None) -> list[RawListing]:
    md = text if text is not None else "\n".join(client.get(RAW_URL.format(repo=REPO, path=p)).raise_for_status().text for p in (files or FILES).values())
    rows, gen = parse(md)
    seen, uniq = set(), []
    for r in rows:
        k = (r["company"].lower(), r["title"].lower(), r["location"].lower())
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    rows = uniq[:limit] if limit else uniq

    def one(r: dict) -> tuple[dict, str, str | None]:
        a = _ats(r["apply_url"])
        if not (enrich and a):
            return r, "unknown", None
        status, desc = _fetch_ats(client, *a)
        return r, status, desc

    with ThreadPoolExecutor(max_workers=8) as ex:
        done = list(ex.map(one, rows))
    out: list[RawListing] = []
    for r, ats_status, ats_desc in done:
        yl = _years_line(r["years"])
        head = [f"{r['title']} at {r['company']}", f"Location: {r['location']}"]
        if yl:
            head.append(yl)
        if ats_desc:
            head += ["", ats_desc]
        else:
            head += ["", NO_POSTING_TEXT]
        posted = date.fromisoformat(r["first_posted"]) if r["first_posted"] else None
        sid = (re.search(r"/jobs/([^/]+)/", r["asai_url"]) or [None, hashlib.sha1(r["apply_url"].encode()).hexdigest()[:16]])[1]
        out.append(RawListing("github_india", sid, r["title"], r["company"], r["location"], "\n".join(head), r["apply_url"], posted,
                              {"repo": REPO, "license": LICENSE, "generated": gen, "years": r["years"], "level": r["level"], "family": r["family"],
                               "reopened": r["reopened"], "ats": (_ats(r["apply_url"]) or [None])[0], "ats_status": ats_status,
                               "description_source": "employer ATS API" if ats_desc else "list only"}))
    return out
