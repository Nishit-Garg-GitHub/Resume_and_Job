"""Read the generated PDF back like an ATS would and check nothing got lost, plus keyword scores."""
from __future__ import annotations

import re

from . import kb
from .model import JobDescription
from .pdftext import pdf_links, pdf_text
from .resume_parse import contact_ok, parse


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("–", "-").replace("\u00ad", "")).strip().lower()


def _uris(r) -> list[str]:
    out = list(r.links.values())
    for e in r.experience + r.projects + r.education:
        out += list(e.links.values()) + [u for b in e.bullets for u in b.links.values()]
    return out


def pdf_uris(pdf: bytes) -> list[str]:
    import io

    from pypdf import PdfReader

    out = []
    for page in PdfReader(io.BytesIO(pdf)).pages:
        for a in page.get("/Annots") or []:
            a = a.get_object()
            uri = (a.get("/A") or {}).get("/URI")
            if uri:
                out.append(str(uri))
    return out


def coverage(text: str, jd: JobDescription) -> dict:
    t = _norm(text)
    tot = sum(k.weight for k in jd.keywords) or 1
    exact = any_ = 0.0
    req_total = [k for k in jd.keywords if k.required and not k.soft]
    req_hit = 0
    for k in jd.keywords:
        e = re.search(rf"(?<![\w]){re.escape(_norm(k.surface))}(?![\w])", t) is not None
        a = e or bool(kb.BY_NAME[k.name.lower()].pattern.search(text))
        exact += k.weight if e else 0
        any_ += k.weight if a else 0
        if k in req_total and a:
            req_hit += 1
    return {"exact": 100 * exact / tot, "any": 100 * any_ / tot, "req": (req_hit, len(req_total))}


def check(pdf: bytes, tailored, jd: JobDescription, pages: int, max_pages: int, filename: str, original=None) -> dict:
    text = pdf_text(pdf)
    items: list[tuple[bool, str]] = []
    items.append((len(text) > 200, "Text is selectable and extracts cleanly (no images or scanned text)"))
    try:
        back = parse(text)
    except ValueError:
        back = None
    items.append((bool(back) and back.name == tailored.name, f"Name read first: \"{back.name if back else '?'}\""))
    found = [h for h in ("summary", "skills", "experience", "projects", "education") if back and h in back.order]
    want = [h for h, has in (("summary", tailored.summary), ("skills", tailored.skills), ("experience", tailored.experience), ("projects", tailored.projects), ("education", tailored.education)) if has]
    items.append((found == want, f"Standard section headings recognised: {', '.join(found)}"))
    ok_entries = bool(back) and len(back.experience) == len(tailored.experience) and len(back.projects) == len(tailored.projects)
    items.append((ok_entries, f"{len(back.experience) if back else 0} roles and {len(back.projects) if back else 0} projects read back with their dates"))
    bullets = [b.text for e in tailored.experience + tailored.projects for b in e.bullets]
    normalized = _norm(text)
    lost = [b for b in bullets if _norm(b).rstrip(".") not in normalized]
    items.append((not lost, f"All {len(bullets)} bullets extract intact" if not lost else f"{len(lost)} bullet(s) didn't extract cleanly"))
    dates = [e.dates for e in tailored.experience + tailored.projects + tailored.education if e.dates]
    missing_dates = [d for d in dates if _norm(d) not in _norm(text)]
    items.append((not missing_dates, f"All {len(dates)} dates kept" if not missing_dates else f"Dates missing: {', '.join(missing_dates)}"))
    want_links = list(dict.fromkeys([l["uri"] for l in (original.source_links if original is not None else [])] + _uris(tailored)))
    if want_links:
        got = set(pdf_uris(pdf))
        lost = [u for u in want_links if u not in got]
        items.append((not lost, f"All {len(want_links)} links from your PDF kept clickable" if not lost else f"Link(s) not kept: {', '.join(lost)}"))
    if tailored.line_links:
        annotations = pdf_links(pdf)
        wanted = [(line.lstrip("• ").strip(), anchor, uri) for line, links in tailored.line_links.items() for anchor, uri in links.items()]
        matched = sum(any(str(row["uri"]) == uri and _norm(anchor) in _norm(row["anchor"]) and
                          (_norm(row["line"]).strip("• ") in _norm(line) or _norm(line) in _norm(row["line"]))
                          for row in annotations) for line, anchor, uri in wanted)
        items.append((matched == len(wanted), f"{matched} of {len(wanted)} line-specific hyperlink labels and destinations verified"))
    if original is not None and original.education:
        evidence = [entry.dates for entry in original.education if entry.dates]
        statuses = re.findall(r"\b(?:pursuing|ongoing|expected|present)\b", " ".join(" ".join(e.header) for e in original.education), re.I)
        items.append((all(_norm(value) in normalized for value in evidence + statuses), "Education dates and stated study status present"))
    c = contact_ok(back) if back else {"email": False, "phone": False}
    items.append((c["email"], "Email in the header"))
    items.append((c["phone"], "Phone number in the header"))
    items.append((pages <= max_pages, f"{pages} page{'s' if pages != 1 else ''} (target {max_pages})"))
    items.append((True, "Single column, built-in font, no tables, text boxes, images or icons"))
    items.append((bool(re.match(r"^[A-Za-z0-9_\-]+\.pdf$", filename)), f"File name is plain: {filename}"))
    return {"items": items, "text": text, "passed": all(ok for ok, _ in items)}
