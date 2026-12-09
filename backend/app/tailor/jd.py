"""Job description -> weighted keywords, using the JD's own spelling of each term."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from .kb import BY_NAME, find, outermost
from .model import JobDescription, Keyword

REQUIRED = re.compile(r"required|requirements|must[- ]have|minimum qualifications|qualifications|what it takes|eligibility|what you('ll)? need|you have|who you are|you're a great fit|skills required|key skills|basic qualifications", re.I)
PREFERRED = re.compile(r"good to have|preferred|nice to have|bonus|plus|desirable|preferred qualifications|added advantage", re.I)
RESP = re.compile(r"responsibilit|what you('ll)? do|the role|role overview|about the (role|job|internship)|key responsibilities|day to day", re.I)
SOFT = {"Problem solving", "Communication", "Debugging", "Agile", "Code reviews", "Version control", "Deployment"}


def _section(line: str, current: str) -> str:
    s = line.strip()
    if len(s) <= 60 and not s.endswith("."):
        if PREFERRED.search(s):
            return "preferred"
        if REQUIRED.search(s):
            return "required"
        if RESP.search(s):
            return "resp"
    return current


def _surface(name: str, seen: Counter) -> str:
    s, _ = seen.most_common(1)[0]
    s = s.strip(" .,()")
    if s.lower() == name.lower() or s.islower() or len(s) <= 2:
        return name
    return s


def analyze(text: str, title: str = "", company: str = "") -> JobDescription:
    lines = [l.strip(" •●*-\t") for l in text.splitlines() if l.strip()]
    first = lines[0] if lines else ""
    # a pasted paragraph is not a job title: only a short first line without sentence punctuation counts
    title = title or (first if first and len(first) <= 80 and len(first.split()) <= 12 and not re.search(r"[.;:!?]\s|[.;]$", first) else "")
    m = None if title else re.match(r"^([A-Z][\w/&()+,\- ]{2,70}?) at ([A-Z][\w&.\- ]{1,40}?)[.,:;]\s", first)
    if m:  # a pasted paragraph that opens "Full Stack Engineer Intern at Acme. ..."
        title, company = m.group(1).strip(), company or m.group(2).strip()
    title = title or "the role"
    sec = "other"
    weight: dict[str, float] = defaultdict(float)
    req: dict[str, bool] = defaultdict(bool)
    surfaces: dict[str, Counter] = defaultdict(Counter)
    count: Counter = Counter()
    first_line: dict[str, str] = {}
    for l in lines:
        sec = _section(l, sec)
        for name, ms in outermost(find(l)).items():
            s = BY_NAME[name.lower()]
            w = {"required": 3.0, "resp": 2.0, "preferred": 1.5}.get(sec, 1.5)
            weight[s.name] = max(weight[s.name], w)
            req[s.name] |= sec == "required"
            count[s.name] += len(ms)
            first_line.setdefault(s.name, l)
            for m in ms:
                surfaces[s.name][m.group(0)] += 1
    kws = []
    for name, w in weight.items():
        sk = BY_NAME[name.lower()]
        extra = min(1.5, 0.5 * (count[name] - 1))
        in_title = bool(sk.pattern.search(title))
        soft = name in SOFT or sk.soft
        total = (w + extra + (1.0 if in_title else 0.0)) * (0.5 if soft else 1.0)
        kws.append(Keyword(name, _surface(name, surfaces[name]), round(total, 2), req[name], sk.category, soft, count[name], first_line[name]))
    kws.sort(key=lambda k: (-k.weight, k.name))
    return JobDescription(title=title, company=company, text=text, keywords=kws)
