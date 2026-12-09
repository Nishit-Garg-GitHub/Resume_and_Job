"""Hyperlinks: put the original PDF's links back on the same words in the tailored resume, and make bare URLs and emails
clickable. A link stays with its own role or project even when tailoring reorders them."""
from __future__ import annotations

import re
from xml.sax.saxutils import escape, quoteattr

from .model import Resume

LINK_COLOR = "#1f3a93"
URL = re.compile(r"(?:https?://|www\.)[^\s|,;()<>]+[^\s|,;()<>.]|(?<![@\w.])(?:[a-z0-9-]+\.)+(?:com|in|io|dev|app|org|net|me|ai|co)/[^\s|,;()<>]*[^\s|,;()<>.]"
                 r"|[\w.+-]+@[\w-]+\.[\w.]+[\w]", re.I)


def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def href(display: str) -> str:
    if "@" in display and "/" not in display:
        return "mailto:" + display
    return display if re.match(r"https?://", display, re.I) else "https://" + display


def assign(r: Resume, links: list[dict]) -> Resume:
    """Attach each link to the part of the resume its line belongs to."""
    r.source_links = list(links)
    contact = _n(" ".join(r.contact))
    entries = r.experience + r.projects + r.education
    for lk in links:
        anchor, uri, line = lk["anchor"], lk["uri"], _n(lk["line"])
        if not line:
            r.unplaced_links.append(lk)
            continue
        other_line = next((text for lines in r.other.values() for text in lines
                           if anchor and _n(anchor) in _n(text) and (line in _n(text) or _n(text) in line)), None)
        if other_line is not None:
            label = re.search(re.escape(anchor), other_line, re.I)
            if label:
                r.line_links.setdefault(other_line, {})[label[0]] = uri
                continue
        if anchor and contact and _n(anchor) in contact and (line in contact or contact in line):
            r.links.setdefault(anchor, uri)
            continue
        e = next((e for e in entries if any(line and (line in _n(h) or _n(h) in line) for h in e.header)), None)
        if e is not None:
            e.links.setdefault(anchor or e.title or e.org, uri)
            continue
        b = next((b for e in entries for b in e.bullets if anchor and _n(anchor) in _n(b.original) and (line in _n(b.original) or _n(b.original)[:40] in line)), None)
        if b is None:
            b = next((b for e in entries for b in e.bullets if anchor and _n(anchor) in _n(b.original)), None)
        if b is not None:
            b.links.setdefault(anchor, uri)
            continue
        rest = _n(" ".join([r.summary, r.headline, *(" ".join(v) for v in r.skills.values())]))
        if anchor and _n(anchor) in rest:
            r.links.setdefault(anchor, uri)
        else:
            r.unplaced_links.append(lk)
    return r


def spans(text: str, links: dict[str, str], auto: bool = True) -> list[tuple[int, int, str]]:
    """Non-overlapping (start, end, url) in text: the PDF's own links first (longest anchor first), then bare URLs/emails."""
    out: list[tuple[int, int, str]] = []

    def free(a: int, b: int) -> bool:
        return all(b <= s or a >= e for s, e, _ in out)

    for anchor, uri in sorted(links.items(), key=lambda x: -len(x[0])):
        if not anchor:
            continue
        for m in re.finditer(re.escape(anchor), text):
            if free(m.start(), m.end()):
                out.append((m.start(), m.end(), uri))
                break
    if auto:
        for m in URL.finditer(text):
            if free(m.start(), m.end()):
                out.append((m.start(), m.end(), href(m.group(0))))
    return sorted(out)


def markup(text: str, links: dict[str, str], auto: bool = True) -> str:
    """Escaped Paragraph markup with <link> tags."""
    parts, i = [], 0
    for a, b, uri in spans(text, links, auto):
        parts.append(escape(text[i:a]))
        parts.append(f'<link href={quoteattr(uri)} color="{LINK_COLOR}">{escape(text[a:b])}</link>')
        i = b
    parts.append(escape(text[i:]))
    return "".join(parts)


def count(r: Resume) -> int:
    return len(r.links) + sum(len(e.links) + sum(len(b.links) for b in e.bullets) for e in r.experience + r.projects + r.education)
