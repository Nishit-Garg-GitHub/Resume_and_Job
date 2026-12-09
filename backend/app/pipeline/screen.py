"""Deterministic screening: pay, pay-to-work red flags, outside forms, work mode.

No model involved. Every value carries the exact text it was read from.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Pay:
    min_month: float
    max_month: float
    period: str  # month|year
    quote: str
    raw_min: float
    raw_max: float

    def text(self) -> str:
        if self.period == "year":
            f = lambda v: f"{v / 1e5:.1f}".rstrip("0").rstrip(".")
            span = f(self.raw_min) + (f"–{f(self.raw_max)}" if self.raw_max != self.raw_min else "")
            return f"₹{span} L a year"
        g = lambda v: f"₹{int(round(v)):,}"
        return g(self.raw_min) + (f"–{g(self.raw_max)}" if self.raw_max != self.raw_min else "") + " a month"


_PAY = re.compile(r"₹\s?([\d,]+(?:\.\d+)?)(?:\s*(?:-|–|to)\s*₹?\s?([\d,]+(?:\.\d+)?))?")
_MONTH = re.compile(r"month|monthly|/mo\b|p\.?m\.?\b", re.I)
_YEAR = re.compile(r"annum|annual|year|lpa|p\.a", re.I)


def parse_pay(text: str) -> Pay | None:
    for m in _PAY.finditer(text):
        a = float(m.group(1).replace(",", ""))
        if not a:
            continue
        b = float(m.group(2).replace(",", "")) if m.group(2) else a
        after, before = text[m.end(): m.end() + 30], text[max(0, m.start() - 30): m.start()]
        if _MONTH.search(after):
            per = "month"
        elif _YEAR.search(after):
            per = "year"
        elif _MONTH.search(before):
            per = "month"
        elif _YEAR.search(before):
            per = "year"
        else:
            per = "year" if a >= 100000 else "month"
        k = 1 / 12 if per == "year" else 1
        return Pay(a * k, b * k, per, m.group(0).strip(), a, b)
    return None


_FLAGS = [
    re.compile(r"internship to be paid to the company", re.I),
    re.compile(r"paid to the company", re.I),
    re.compile(r"(registration|training|security|joining|onboarding)\s+(fee|deposit|charges?)", re.I),
    re.compile(r"refundable deposit", re.I),
    re.compile(r"pay\s+(us|the company)\b", re.I),
]


def line_of(text: str, start: int) -> str:
    s = text.rfind("\n", 0, start) + 1
    e = text.find("\n", start)
    return text[s: e if e >= 0 else None].strip()


def red_flag(text: str) -> str | None:
    """Return the posting line that asks the candidate to pay, if any."""
    for r in _FLAGS:
        m = r.search(text)
        if m:
            return line_of(text, m.start())
    return None


def outside_form(text: str) -> bool:
    return bool(re.search(r"forms\.gle|docs\.google\.com/forms", text, re.I))


_MODE_RULES = [
    ("hybrid", re.compile(r"[^\n]*\bhybrid\b[^\n]*", re.I)),
    ("onsite", re.compile(r"[^\n]*(on-?site|in-office|work from office|in person|no remote)[^\n]*", re.I)),
    ("remote", re.compile(r"[^\n]*(\bremote\b|work from home)[^\n]*", re.I)),
]


def work_mode(location: str, text: str) -> tuple[str, str | None]:
    """(mode, quote). Location 'Remote' wins; otherwise the first rule that matches the text."""
    if location.strip().lower() == "remote":
        return "remote", None
    for mode, r in _MODE_RULES:
        m = r.search(text)
        if m:
            return mode, m.group(0).strip()
    return "unknown", None


_INTERN = re.compile(r"\b(intern(?:ship)?s?|trainee|apprentice|summer analyst)\b", re.I)
_SENIOR = re.compile(r"\b(senior|sr\.?|lead|staff|principal|manager|director|head of|architect)\b", re.I)


def job_type(title: str, text: str) -> str:
    """internship | full_time | unknown. Decided from the title and the posting's opening lines.

    "Internship or project experience with ML frameworks" is a requirement, not a job type:
    reading it as one made full-time Engineer roles look like internships.
    """
    if _INTERN.search(title):
        return "internship"
    if _SENIOR.search(title):
        return "full_time"
    head = " ".join(text.strip().splitlines()[:6])
    if re.search(r"\b(\d+|six|three)[- ]?(?:month|week)s?\s+(?:paid\s+)?internship|\binternship\s+(?:program|opportunity|role|position)\b|\bstipend\b", head, re.I):
        return "internship"
    if re.search(r"\bfull[- ]?time\b|\bpermanent\b|\b\d+\+?\s*(?:-\s*\d+\s*)?years?\s+(?:of\s+)?(?:\w+\s+){0,2}experience", text, re.I):
        return "full_time"
    return "unknown"
