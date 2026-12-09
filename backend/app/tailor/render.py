"""PDF output.

Resume: ATS-safe by construction. Single column, built-in Helvetica, real text only,
standard headings, no tables or text boxes, dates on the same line as the role.
Report: for the candidate, so it can use tables and colour.
"""
from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable, HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .links import markup, spans

INK = colors.HexColor("#111111")
MUTE = colors.HexColor("#444444")


class Line(Flowable):
    """An entry's first line: bold title, regular rest, dates flush right. Plain drawString, so it extracts as one text line.
    If the rest doesn't fit, it wraps onto the next line(s) instead of being cut. Links from the original PDF are re-drawn
    on the same words."""

    def __init__(self, bold: str, rest: str, right: str, size: float, links: dict[str, str] | None = None):
        super().__init__()
        self.bold, self.rest, self.right, self.size, self.links = bold, rest, right, size, links or {}
        self.more: list[str] = []

    def wrap(self, aw, ah):
        self.aw, s = aw, self.size
        room = aw - stringWidth(self.right, "Helvetica", s) - 8
        self.first, self.more = self.rest, []
        if stringWidth(self.bold, "Helvetica-Bold", s) + stringWidth(self.rest, "Helvetica", s) > room and self.rest:
            words, fit = self.rest.split(" "), ""
            for i, w in enumerate(words):
                cand = (fit + " " + w) if fit else w
                if stringWidth(self.bold, "Helvetica-Bold", s) + stringWidth(cand, "Helvetica", s) > room:
                    tail = " ".join(words[i:]).strip()
                    if fit.rstrip().endswith("|"):
                        fit = fit.rstrip()[:-1].rstrip()
                    tail = tail[1:].strip() if tail.startswith("|") else tail
                    self.first, self.more = fit, simpleSplit(tail, "Helvetica", s, aw - 10)
                    break
                fit = cand
        return aw, s * 1.35 + len(self.more) * s * 1.22

    def _link(self, c, text: str, x0: float, y: float, font: str):
        for a, b, uri in spans(text, self.links, auto=True):
            xa = x0 + stringWidth(text[:a], font, self.size)
            xb = xa + stringWidth(text[a:b], font, self.size)
            c.linkURL(uri, (xa, y - 2, xb, y + self.size), relative=1, thickness=0)

    def draw(self):
        c, s = self.canv, self.size
        y = len(self.more) * s * 1.22 + s * 0.3
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", s)
        c.drawString(0, y, self.bold)
        self._link(c, self.bold, 0, y, "Helvetica-Bold")
        x = stringWidth(self.bold, "Helvetica-Bold", s)
        c.setFont("Helvetica", s)
        c.drawString(x, y, self.first)
        self._link(c, self.first, x, y, "Helvetica")
        if self.right:
            c.drawRightString(self.aw, y, self.right)
        for i, line in enumerate(self.more):
            yy = y - (i + 1) * s * 1.22
            c.setFillColor(MUTE)
            c.drawString(10, yy, line)
            self._link(c, line, 10, yy, "Helvetica")


def _styles(base: float, tight: int = 0):
    lead = (1.27, 1.2, 1.15)[tight]
    return {
        "name": ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=base + 7.5, leading=base + 10 - tight, textColor=INK, alignment=1),
        "contact": ParagraphStyle("contact", fontName="Helvetica", fontSize=base - 0.6, leading=base + 2.2 - tight * 0.5, textColor=MUTE, alignment=1),
        "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=base + 0.8, leading=base + 3, textColor=INK, spaceBefore=base * (0.75, 0.55, 0.4)[tight]),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=base, leading=base * lead, textColor=INK),
        "sub": ParagraphStyle("sub", fontName="Helvetica-Oblique", fontSize=base - 0.3, leading=base * lead, textColor=MUTE),
        "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=base, leading=base * lead, textColor=INK, leftIndent=11, bulletIndent=2, bulletFontName="Helvetica"),
        "gap": (1.0, 0.6, 0.35)[tight],
        "bw": A4[0] - 2 * (14, 12.5, 11)[tight] * mm - 12 - 11,  # bullet text width: page minus margins, frame padding, indent
    }


def _bullet(text: str, st, links: dict[str, str] | None = None) -> Paragraph:
    """Choose the wrap so a parser reading the PDF back can't mistake a wrapped line for a new entry: no one-word last line
    ("UI"), and no wrapped line starting with a capital (it reads as a heading)."""
    font, size = st["bullet"].fontName, st["bullet"].fontSize

    def tidy(lines: list[str]) -> bool:
        return len(lines) < 2 or (len(lines[-1].split()) >= 2 and not any(l[:1].isupper() for l in lines[1:]))

    def short_tail(lines: list[str]) -> bool:
        return len(lines) < 2 or len(lines[-1].split()) >= 2

    best = None
    for narrow in range(0, 90, 2):  # noqa: B007
        lines = simpleSplit(text, font, size, st["bw"] - narrow)
        if tidy(lines):
            best = lines
            break
        if best is None and short_tail(lines):
            best = lines
    lines = best or simpleSplit(text, font, size, st["bw"])
    if len(lines) < 2:
        return Paragraph(markup(text, links or {}), st["bullet"], bulletText="•")
    return Paragraph("<br/>".join(markup(l, links or {}) for l in lines), st["bullet"], bulletText="•")


def _heading(t: str, st) -> list:
    title = Paragraph(escape(t.upper()), st["h"])
    rule = HRFlowable(width="100%", thickness=0.5, color=INK, spaceBefore=1, spaceAfter=3)
    title.keepWithNext = rule.keepWithNext = True
    return [title, rule]


def _story(r, st, base: float) -> list:
    gap = st["gap"]
    f: list = [Paragraph(escape(r.name), st["name"])]
    if r.headline:
        f.append(Paragraph(markup(r.headline, r.links, auto=False), st["sub"]))
    f.append(Paragraph(markup("  |  ".join(r.contact), r.links), st["contact"]))
    if r.summary:
        f += _heading("Summary", st) + [Paragraph(markup(r.summary, r.links, auto=False), st["body"])]
    if r.skills:
        f += _heading("Technical Skills", st)
        f += [Paragraph(f"<b>{escape(cat)}:</b> {markup(', '.join(items), r.links, auto=False)}", st["body"]) for cat, items in r.skills.items()]
    if r.experience:
        f += _heading("Experience", st)
        for e in r.experience:
            rest = "  |  ".join(x for x in (e.org, e.location) if x)
            block = [Line(e.title or e.org, ("  |  " + rest) if e.title and rest else "", e.dates, base, e.links)]
            block += [_bullet(b.text, st, b.links) for b in e.bullets]
            f += [KeepTogether(block), Spacer(1, base * 0.35 * gap)]
    if r.projects:
        f += _heading("Projects", st)
        for e in r.projects:
            block = [Line(e.title, ("  |  " + e.tech) if e.tech else "", e.dates, base, e.links)]
            block += [_bullet(b.text, st, b.links) for b in e.bullets]
            f += [KeepTogether(block), Spacer(1, base * 0.3 * gap)]
    if r.education:
        f += _heading("Education", st)
        for e in r.education:
            f.append(Line(e.org or e.title, ("  |  " + e.location) if e.location else "", e.dates, base, e.links))
            if e.title and e.org:
                f.append(Paragraph(markup(e.title, e.links, auto=False), st["sub"]))
            f += [_bullet(b.text, st, b.links) for b in e.bullets]
    for heading, lines in r.other.items():
        f += _heading(heading.title() if heading.isupper() else heading, st)
        for l in lines:
            associated = r.links | r.line_links.get(l, {})
            f.append(Paragraph(markup(l[2:], associated), st["bullet"], bulletText="•") if l.startswith("• ") else Paragraph(markup(l, associated), st["body"]))
    return f


def _build(r, base: float, tight: int = 0) -> tuple[bytes, int]:
    buf = io.BytesIO()
    pages = {"n": 0}

    def count(canvas, doc):
        pages["n"] = doc.page

    side, top = (14, 12.5, 11)[tight] * mm, (11, 9.5, 8)[tight] * mm
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=side, rightMargin=side, topMargin=top, bottomMargin=top,
                            title=f"{r.name} Resume", author=r.name, subject="Resume")
    doc.build(_story(r, _styles(base, tight), base), onFirstPage=count, onLaterPages=count)
    return buf.getvalue(), pages["n"]


# Tried in order until the resume fits: type size first, then tighter spacing and margins (never below 9 pt).
FITS = [(10.6, 0), (10.2, 0), (9.8, 0), (9.8, 1), (9.4, 1), (9.4, 2), (9.0, 2)]


def resume_pdf(r, max_pages: int = 1, dropped: list[str] | None = None, jd_keywords: set[str] | None = None,
               preserve_content: bool = False) -> tuple[bytes, int]:
    """Render it to fit the page limit without losing anything if possible: shrink type and spacing first. Only if it still
    doesn't fit, leave out what matters least for this job, in this order, re-checking after each:
      1. a project that matches nothing in the job (never the top two);
      2. the least relevant bullet of a role or project with more than one bullet (bullets with numbers last);
      3. the least relevant remaining project (never the top two).
    Contact details, dates, links, roles, education, skills and the summary are never removed. Everything left out is listed."""
    dropped = dropped if dropped is not None else []
    for base, tight in FITS:
        data, n = _build(r, base, tight)
        if n <= max_pages:
            return data, n
    if preserve_content:
        return data, n
    base, tight = FITS[-1]
    unit = f"to fit {max_pages} page{'s' if max_pages > 1 else ''}"

    def fits() -> tuple[bytes, int] | None:
        d, k = _build(r, base, tight)
        return (d, k) if k <= max_pages else None

    while len(r.projects) > 2 and r.projects[-1].score == 0:
        p = r.projects.pop()
        dropped.append(f"Project: {p.title} (matches nothing in this job; {unit})")
        if (ok := fits()):
            return ok
    while True:
        cands = [(b.score, bool(re.search(r"\d", b.text)), e, b) for e in r.experience + r.projects if len(e.bullets) > 1 for b in e.bullets]
        if not cands:
            break
        sc, has_num, e, b = min(cands, key=lambda x: (x[0], x[1], -len(x[3].text)))
        e.bullets.remove(b)
        dropped.append(f"Bullet ({unit}): {b.text}")
        if (ok := fits()):
            return ok
    while len(r.projects) > 2:
        p = r.projects.pop()
        dropped.append(f"Project: {p.title} (least relevant to this job; {unit})")
        if (ok := fits()):
            return ok
    return _build(r, base, tight)


# ------------------------------------------------------------------ report
def report_pdf(res, scores: dict, check: dict, files: dict, general: bool = False) -> bytes:
    buf = io.BytesIO()
    st = {
        "t": ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=16, leading=20),
        "h": ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=12, leading=15, spaceBefore=12, spaceAfter=4),
        "b": ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=12.5),
        "s": ParagraphStyle("s", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTE),
        "c": ParagraphStyle("c", fontName="Helvetica", fontSize=8.5, leading=10.5),
    }
    blue, red, amb = colors.HexColor("#1d2bd8"), colors.HexColor("#c4281c"), colors.HexColor("#9a5b00")
    jd = res.jd
    heading = f"General resume optimization: {res.resume.name}" if general else f"Match report: {res.resume.name} → {jd.title}{' at ' + jd.company if jd.company else ''}"
    f: list = [Paragraph(escape(heading), st["t"]),
               Paragraph(escape(f"Tailored by {res.reader}. Output: {files.get('resume', '')}"), st["s"]), Spacer(1, 8)]
    if res.execution:
        run = res.execution
        f += [Paragraph("Processing and evidence review", st["h"]), Paragraph(escape(
            f"Configured provider {run['configured_provider']}. Accepted rewrite provider {run['provider_used']}. "
            f"Model {run['model'] or 'none'}. {len(res.decisions)} bullets reviewed and {run['substantive_changes']} substantively rewritten. "
            f"{run['validation_rejections']} rejected proposals and {run['refinement_attempts']} refinement attempts. "
            f"Rewrite processing {run['elapsed_ms']} ms. {run['fallback_reason']}"), st["b"])]
    if res.qualifications:
        f.append(Paragraph("Job requirements and evidence", st["h"]))
        for q in res.qualifications:
            f.append(Paragraph(escape(f"{q['priority'].title()} · {q['status'].replace('_', ' ')}: {q['evidence']}"), st["b"]))
            if q["reason"]:
                f.append(Paragraph(escape(q["reason"]), st["s"]))

    def bar(label, before, after):
        w = 120 * mm
        t = Table([[Paragraph(f"<b>{label}</b>", st["b"]), f"{before:.0f}%", "", f"{after:.0f}%"]], colWidths=[52 * mm, 16 * mm, w - 40 * mm, 16 * mm], rowHeights=[16])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("FONT", (1, 0), (-1, -1), "Helvetica-Bold", 10)]))
        return t

    if general:
        f.append(Paragraph("ATS formatting and readability review. Select a specific job to compare its keywords.", st["b"]))
    else:
        f.append(Paragraph("Keyword match", st["h"]))
    rows = [["", "Before", "After"],
            ["Weighted JD keywords, exact wording", f"{scores['before_exact']:.0f}%", f"{scores['after_exact']:.0f}%"],
            ["Weighted JD keywords, any wording", f"{scores['before_any']:.0f}%", f"{scores['after_any']:.0f}%"],
            ["Required keywords present", f"{scores['before_req'][0]} of {scores['before_req'][1]}", f"{scores['after_req'][0]} of {scores['after_req'][1]}"]]
    t = Table(rows, colWidths=[90 * mm, 35 * mm, 35 * mm])
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9.5), ("FONT", (2, 1), (2, -1), "Helvetica-Bold", 10),
                           ("TEXTCOLOR", (2, 1), (2, -1), blue), ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey), ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    if not general:
        f += [t, Paragraph("Exact wording matters for older ATS filters; any wording reflects what a recruiter or a modern ATS would recognise. "
                           "Missing keywords are not added unless you confirm you have them, so 100% isn't always the honest maximum.", st["s"])]

    if not general:
        f.append(Paragraph("Every keyword in the job description", st["h"]))
    label = {"present": ("In your resume", blue), "renamed": ("In your resume, now in the JD's spelling", blue), "implied": ("Shown by related skill", blue),
             "confirmed": ("You confirmed it: added to Skills", amb), "missing": ("Missing: add only if true", red)}
    rows = [["Keyword (JD spelling)", "Importance", "Status", "Evidence"]]
    styles = []
    for i, s in enumerate(res.statuses, 1):
        text, col = label[s.status]
        ev = s.evidence if s.status != "implied" else f"from {s.evidence}"
        rows.append([Paragraph(escape(s.kw.surface), st["c"]), ("Required" if s.kw.required else "Preferred/other") + f" · {s.kw.weight:g}",
                     Paragraph(f'<font color="{col.hexval()}">{escape(text)}</font>', st["c"]), Paragraph(escape(ev), st["c"])])
    t = Table(rows, colWidths=[42 * mm, 30 * mm, 50 * mm, 58 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd")), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)] + styles))
    f.append(t)

    gaps = [s for s in res.statuses if s.status == "missing" and not s.kw.soft]
    if gaps:
        f.append(Paragraph("Gaps worth closing", st["h"]))
        f.append(Paragraph(escape("These are in the job description but not in your resume. If you genuinely have one, run again with "
                                  f"--confirm \"{gaps[0].kw.surface}\" and it will be added to Skills. If you don't, it's a short learning target, "
                                  "not something to claim."), st["b"]))
        for s in gaps:
            near = "; ".join(r["skill"] + (f" ({r['via']})" if r["via"] != "related" else "") for r in s.related)
            f.append(Paragraph(escape(f"• {s.kw.surface}{' (required)' if s.kw.required else ''}: the JD says \"{s.kw.jd_line[:140]}\""
                                      + (f" Related in your resume, not the same skill: {near}." if near else "")), st["b"]))

    f.append(Paragraph("Bullet decisions", st["h"]))
    if not res.bullet_changes and not res.decisions:
        f.append(Paragraph("No bullet changes were needed.", st["b"]))
    for item in res.decisions:
        f.append(Paragraph(escape(f"{item['bullet_id']} | {item['entry']} | {item['change_type'].replace('_', ' ')}"), st["s"]))
        f.append(Paragraph(escape(f"Original: {item['original_text']}"), st["b"]))
        if item["change_type"] != "retained":
            f.append(Paragraph(escape(f"Revised: {item['rewritten_text']}"), st["b"]))
        f.append(Paragraph(escape(f"{item['change_reason']} {item['validation_status'].replace('_', ' ')}."
                                   + (" Rejected variant: " + item["rejected_rewrite"] if item["rejected_rewrite"] else "")), st["s"]))
    for before, after, notes in ([] if res.decisions else res.bullet_changes):
        f.append(KeepTogether([Paragraph(f'<font color="#777777">Before:</font> {escape(before)}', st["b"]),
                               Paragraph(f'<font color="#1d2bd8">After:</font> {escape(after)}', st["b"]),
                               Paragraph(escape("; ".join(notes)), st["s"]), Spacer(1, 5)]))
    if res.rejected:
        f.append(Paragraph("Rewrites rejected by the honesty check", st["h"]))
        for orig, prop, why in res.rejected:
            f.append(Paragraph(escape(f"• {why}: \"{prop or orig}\""), st["b"]))
    if res.dropped:
        f.append(Paragraph("Left out to keep the resume focused", st["h"]))
        f += [Paragraph(escape(f"• {d}"), st["b"]) for d in res.dropped]

    f.append(Paragraph("ATS readability check (the PDF read back the way an ATS reads it)", st["h"]))
    for ok, text in check["items"]:
        f.append(Paragraph(f'<font color="{(blue if ok else red).hexval()}">{"✓" if ok else "✕"}</font> {escape(text)}', st["b"]))
    f += [Spacer(1, 10), Paragraph("No tool can guarantee a shortlist: recruiters weigh experience, timing and fit too. This report makes sure the "
                                   "keyword and formatting part isn't what holds you back, without claiming anything you haven't done.", st["s"])]
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=14 * mm, title="Resume match report").build(f)
    return buf.getvalue()
