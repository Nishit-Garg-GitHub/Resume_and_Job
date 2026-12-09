"""Resume text -> structured Resume. Handles the common single-column layouts
(Jake's LaTeX template, Word/Canva exports): headings, entries with dates, bullets
that wrap across lines, skills as 'Category: a, b, c'."""
from __future__ import annotations

import re

from .model import Bullet, Entry, Resume, plain

HEADINGS = {
    "summary": ["summary", "professional summary", "profile", "objective", "career objective", "about me", "about"],
    "education": ["education", "academic background", "academics", "academic details", "educational qualifications"],
    "experience": ["experience", "work experience", "professional experience", "internships", "internship", "internship experience",
                   "employment", "work history", "industry experience", "experience and internships"],
    "projects": ["projects", "academic projects", "personal projects", "key projects", "project experience", "technical projects",
                 "selected projects", "project work", "side projects"],
    "skills": ["skills", "technical skills", "skills and tools", "technical proficiencies", "core competencies", "tech stack",
               "technologies", "skills and interests", "key skills", "technical expertise"],
}
OTHER_HEADINGS = ["achievements", "awards", "awards and achievements", "certifications", "certificates", "positions of responsibility",
                  "leadership", "leadership experience", "extracurricular activities", "extra-curricular activities", "extracurriculars",
                  "volunteering", "publications", "relevant coursework", "coursework", "interests", "hobbies", "languages",
                  "honors", "honors and awards", "activities", "open source", "competitive programming", "research"]

MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
DATE = rf"(?:{MON}\s*['’]?\s*(?:19|20)?\d\d|(?:0?[1-9]|1[0-2])/(?:19|20)\d\d|(?:19|20)\d\d|present|current|now|ongoing|till date)"
RANGE = re.compile(rf"{DATE}\s*(?:–|-|—|to|•|·)\s*{DATE}", re.I)
SINGLE = re.compile(rf"(?:^|\s)({MON}\s+(?:19|20)\d\d|(?:19|20)\d\d)\s*$", re.I)
ROLE = re.compile(r"\b(intern|engineer|developer|analyst|assistant|researcher|associate|consultant|lead|manager|designer|scientist|trainee|fellow|architect|programmer|specialist|member|head|coordinator|volunteer|founder|chair|chairperson|president|vice[- ]president|secretary|treasurer|captain|convenor|convener|organi[sz]er|mentor|tutor|instructor|ambassador|representative)\b", re.I)
CITY = re.compile(r"(?:,?\s*)\b(?:(?:remote|hybrid|on-?site)\s*[/,]\s*)?(remote|hybrid|on-?site|bengaluru|bangalore|mumbai|pune|delhi|new delhi|gurugram|gurgaon|noida|hyderabad|chennai|kolkata|ahmedabad|jaipur|chandigarh|pilani|indore|kochi|goa|india|usa|singapore|london|san francisco|new york|seattle|dubai)(?:,\s*[A-Za-z ]{2,20})?\s*$", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"\+?\d[\d\s-]{8,}\d")
# "Queue-Lite: a Redis-backed job queue ..." -- a whole project on one line (not "Tech: ..." under a project header)
ONE_LINE_PROJECT = re.compile(r"^(?!(?:tech|tech stack|stack|tools|technologies|tools used|built with|links?|github|demo|role|team)\s*:)"
                              r"[A-Z0-9][^:|]{0,50}:\s+\S", re.I)


def heading_of(line: str) -> tuple[str, str] | None:
    s = re.sub(r"[^a-z ,&-]", "", line.lower().replace("&", "and")).strip(" -")
    s = re.sub(r"\s+", " ", s)
    if not s or len(line) > 45:
        return None
    for k, names in HEADINGS.items():
        if s in names:
            return k, line.strip().rstrip(":")
    if s in OTHER_HEADINGS:
        return "other", line.strip().rstrip(":")
    # "Achievements & Certifications", "Awards, Leadership and Activities": every part is a known non-core heading
    parts = [p.strip() for p in re.split(r"\band\b|,", s) if p.strip()]
    if len(parts) > 1 and all(p in OTHER_HEADINGS for p in parts):
        return "other", line.strip().rstrip(":")
    # "Leadership & Experience", "Experience and Leadership": roles with dates, so read them as experience
    if len(parts) > 1 and any(p in HEADINGS["experience"] for p in parts) and all(p in OTHER_HEADINGS or p in HEADINGS["experience"] for p in parts):
        return "experience", line.strip().rstrip(":")
    return None


def _is_bullet(l: str) -> bool:
    return l.startswith(("• ", "- ", "* ", "– "))


def _has_date(l: str) -> bool:
    return bool(RANGE.search(l) or SINGLE.search(l))


def _split_header(e: Entry) -> None:
    text = " | ".join(e.header)
    m = RANGE.search(text) or SINGLE.search(text)
    if m:
        e.dates = (m.group(1) if m.lastindex else m.group(0)).strip()
        text = (text[: m.start()] + text[m.end():])
    parts = [p.strip(" ,–-|·") for p in re.split(r"\s\|\s|\s{2,}|\t|\s[–—·]\s", text) if p.strip(" ,–-|·")]
    if e.section == "experience" and len(parts) == 1 and ", " in parts[0]:
        parts = [p.strip() for p in parts[0].split(", ") if p.strip()]
    if e.section == "projects":
        if parts:
            first = parts[0]
            if ":" in first and not e.bullets:
                name, desc = first.split(":", 1)
                e.title = name.strip()
                if desc.strip():
                    e.bullets.append(Bullet(desc.strip()[0].upper() + desc.strip()[1:]))
            else:
                e.title = first
            e.tech = ", ".join(parts[1:])
        return
    loc = ""
    clean_parts = []
    for n, p in enumerate(parts):
        m2 = CITY.search(p) if not (e.section == "education" and n == 0) else None
        if m2 and not loc:
            loc = m2.group(0).strip(" ,")
            p = p[: m2.start()].strip(" ,")
        if p:
            clean_parts.append(p)
    e.location = loc
    role = next((p for p in clean_parts if ROLE.search(p)), "")
    others = [p for p in clean_parts if p != role]
    if e.section == "experience":
        e.title, e.org = role or (others[1] if len(others) > 1 else ""), (others[0] if others else "")
    else:
        e.org, e.title = (others[0] if others else ""), ", ".join(others[1:])


GLUE = re.compile(r"\b(a|an|the|with|and|or|of|to|for|in|on|by|from|via|using|into|across|at|as|&)$", re.I)


def _wrapped(prev: str, l: str, widest: int) -> bool:
    """A line that continues the bullet above even though it starts with a capital ("... retries with a / Dead Letter Queue ...").
    The line above ends on a joining word, or ran to the full width of the page and this line reads like text, not a title."""
    if _has_date(l) or " | " in l or _is_bullet(l):
        return False
    prev = prev.rstrip()
    if GLUE.search(prev) and not prev.endswith((".", ":", ";")):
        return True
    return len(prev) >= 0.85 * widest and len(l) >= 25 and not prev.endswith((".", ":", ";")) and not l.endswith(":")


def _entries(section: str, lines: list[str]) -> list[Entry]:
    out: list[Entry] = []
    cur: Entry | None = None
    widest = sorted(len(x) for x in lines)[int(len(lines) * 0.9)] if lines else 0
    for i, l in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if cur is not None and cur.bullets and i and _wrapped(lines[i - 1], l, widest):
            prev = cur.bullets[-1]
            prev.text = (prev.text[:-1] + l) if prev.text.endswith("-") else f"{prev.text} {l}"
            prev.original = prev.text
            continue
        if _is_bullet(l):
            if cur is None:
                cur = Entry(section, [])
                out.append(cur)
            cur.bullets.append(Bullet(l[2:].strip()))
            continue
        if section == "projects" and l[:1].isupper() and not _has_date(l) and ONE_LINE_PROJECT.match(l) \
                and (cur is None or cur.bullets or ONE_LINE_PROJECT.match(cur.header[0] if cur.header else "")):
            cur = Entry(section, [l])  # its own project: never glued onto the previous one's header
            out.append(cur)
            continue
        continuation = bool(cur and cur.bullets and l[:1].islower())
        looks_header = not continuation and (_has_date(l) or " | " in l or (_is_bullet(nxt) and len(l) < 110 and l[:1].isupper()) or (_has_date(nxt) and not _is_bullet(nxt)))
        if cur is not None and cur.bullets and not looks_header:
            prev = cur.bullets[-1]
            prev.text = (prev.text[:-1] + l) if prev.text.endswith("-") else f"{prev.text} {l}"
            prev.original = prev.text
            continue
        one_liner = section == "projects" and cur is not None and bool(cur.header) and bool(ONE_LINE_PROJECT.match(cur.header[0]))
        if cur is not None and not cur.bullets and not one_liner and len(cur.header) < 2 and not (_has_date(l) and any(_has_date(h) for h in cur.header)):
            cur.header.append(l)
            continue
        cur = Entry(section, [l])
        out.append(cur)
    for e in out:
        _split_header(e)
    return out


def parse(text: str) -> Resume:
    text = plain(text)
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        raise ValueError("empty resume")
    name = lines[0].strip()
    blocks: list[tuple[str, str, list[str]]] = []
    contact: list[str] = []
    cur = None
    for l in lines[1:]:
        h = heading_of(l)
        if h:
            cur = (h[0], h[1], [])
            blocks.append(cur)
        elif cur is None:
            contact.append(l)
        else:
            cur[2].append(l)
    contact_items = [c.strip() for line in contact for c in re.split(r"\s*[|·•]\s*|\s{2,}", line) if c.strip()]
    r = Resume(name=name, contact=contact_items, raw_text=text)
    if len(contact) > 1 and re.fullmatch(r"[\w .&/+·()-]{3,90}", contact[0]) and re.search(
        r"(?:developer|engineer|analyst|designer|scientist|manager|student|specialist|\s·\s)", contact[0], re.I
    ):
        r.headline = contact[0]
        if contact_items and contact_items[0] == contact[0]:
            r.contact = contact_items[1:]
        else:
            r.contact = [c.strip() for line in contact[1:] for c in re.split(r"\s*[|·•]\s*|\s{2,}", line) if c.strip()]
    for kind, label, body in blocks:
        r.order.append(kind if kind != "other" else label)
        if kind == "summary":
            r.summary = " ".join(body)
        elif kind == "skills":
            for l in body:
                l = l[2:] if _is_bullet(l) else l
                if ":" in l:
                    cat, items = l.split(":", 1)
                    r.skills.setdefault(cat.strip(), []).extend(x.strip() for x in re.split(r",|;|\|", items) if x.strip())
                else:
                    r.skills.setdefault("Other", []).extend(x.strip() for x in re.split(r",|;|\|", l) if x.strip())
        elif kind in ("experience", "projects", "education"):
            getattr(r, kind).extend(_entries(kind, body))
        else:
            merged: list[str] = []
            for l in body:
                if merged and not _is_bullet(l) and (_is_bullet(merged[-1]) or l[:1].islower()):
                    merged[-1] = f"{merged[-1]} {l}"
                else:
                    merged.append(l)
            r.other[label] = merged
    return r


def contact_ok(r: Resume) -> dict:
    joined = " ".join(r.contact)
    return {"email": bool(EMAIL.search(joined)), "phone": bool(PHONE.search(joined))}
