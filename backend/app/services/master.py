"""Master chat: answers about the whole inbox, from the structured facts the pipeline already checked.

No model is involved. Every sentence is built from a pick's own fields (status, label, verdicts, pay, work mode), so it
cannot name a skill, a pay figure or a status the pipeline did not record. Unknown stays unknown.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from ..models import User
from ..tailor.jd import FAMILIES
from . import picks as picks_svc

SUGGESTIONS = [
    "Which of these can I realistically get?",
    "Are any of these already closed?",
    "Why were some jobs set aside?",
    "What does each one pay?",
    "Which skills am I missing?",
]
_LAB = {"eligible": "you meet every stated requirement", "check": "something still needs checking", "not_eligible": "a requirement fails"}
_MODE = {"remote": "remote", "hybrid": "hybrid", "onsite": "on-site"}


def _name(p: dict) -> str:
    return f"{p['title']} at {p['company']}"


def _day(iso: str | None) -> str:
    if not iso:
        return "never checked"
    checked = datetime.fromisoformat(iso)
    return f"{checked.day} {checked:%b}"


def _unknowns(p: dict) -> list[str]:
    return [v["label"] for v in p["verdicts"] if v["verdict"] == "unknown"][:2]


def _has(q: str, *words: str) -> bool:
    return any(re.search(rf"\b{w}", q) for w in words)


# ---------------------------------------------------------------- what the question asks for
_OP_MAX = ("under", "below", "less than", "at most", "max", "maximum", "upto", "up to", "<")
_UNIT = r"lpa|lakhs?|lacs?|l\b|k\b|thousand|crores?|cr\b"
_PERIOD = r"per annum|p\.?a\.?|a year|per year|yearly|annually|annual|/ ?yr|/ ?year|per month|a month|/ ?month|/ ?mo\b|monthly|pm\b"
_PAY = re.compile(rf"(more than|above|over|at least|min(?:imum)?|greater than|upwards of|under|below|less than|at most|max(?:imum)?|up ?to|[<>]=?)?\s*"
                  rf"(₹|rs\.?|inr)?\s*(\d+(?:[.,]\d+)*)\s*({_UNIT})?\s*({_PERIOD})?")
_NCR = {"delhi", "new delhi", "gurugram", "gurgaon", "noida", "greater noida", "ghaziabad", "faridabad"}
# what a user may type -> (label, the city/location words that count)
_PLACES: dict[str, tuple[str, set[str]]] = {
    "delhi ncr": ("Delhi NCR", _NCR), "ncr": ("Delhi NCR", _NCR), "delhi": ("Delhi NCR", _NCR), "new delhi": ("Delhi NCR", _NCR),
    "gurgaon": ("Gurugram", {"gurugram", "gurgaon"}), "gurugram": ("Gurugram", {"gurugram", "gurgaon"}),
    "noida": ("Noida", {"noida", "greater noida"}), "bangalore": ("Bengaluru", {"bengaluru", "bangalore"}),
    "bengaluru": ("Bengaluru", {"bengaluru", "bangalore"}), "bombay": ("Mumbai", {"mumbai", "navi mumbai", "thane"}),
    "mumbai": ("Mumbai", {"mumbai", "navi mumbai", "thane"}), "mmr": ("Mumbai region", {"mumbai", "navi mumbai", "thane"}),
    "madras": ("Chennai", {"chennai"}), "chennai": ("Chennai", {"chennai"}),
}


@dataclass
class Ask:
    pay_op: str = ""  # "min" | "max" | ""
    pay_month: float = 0.0
    pay_words: str = ""
    modes: set[str] = field(default_factory=set)
    job_type: str = ""
    city: str = ""  # label, e.g. "Delhi NCR"
    places: set[str] = field(default_factory=set)  # city/location words that count for it
    families: set[str] = field(default_factory=set)

    def any(self) -> bool:
        return bool(self.pay_op or self.modes or self.job_type or self.places or self.families)


def _inr(x: float) -> str:
    """Indian digit grouping: ₹1,66,667."""
    n = str(round(x))
    head, tail = n[:-3], n[-3:]
    while len(head) > 2:
        tail = f"{head[-2:]},{tail}"
        head = head[:-2]
    return f"₹{head},{tail}" if head else f"₹{tail}"


def parse_ask(q: str, cities: set[str]) -> Ask:
    """Pull the conditions out of a question: pay with its period, work mode, internship/full-time, city."""
    a = Ask()
    for m in _PAY.finditer(q):
        op, cur, num, unit, period = m.groups()
        unit, period = (unit or "").strip(), (period or "").strip()
        if not (cur or unit or period):
            continue  # "top 5", "2027": a bare number is not a pay figure
        n = float(num.replace(",", ""))
        mult = 1e5 if unit in ("lpa", "l") or unit.startswith(("lakh", "lac")) else 1e7 if unit.startswith("cr") else 1e3 if unit in ("k", "thousand") else 1
        monthly_words = ("month", "/mo", "pm")
        if any(w in period for w in monthly_words):
            yearly = False
        elif period or unit == "lpa":
            yearly = True
        else:
            yearly = mult >= 1e5  # "20 lakh" with no period means a yearly CTC in India
        amount = n * mult
        a.pay_month = amount / 12 if yearly else amount
        a.pay_op = "max" if op and op.strip().startswith(_OP_MAX) else "min"
        lakh = amount / 1e5
        a.pay_words = (f"{lakh:g} lakh a year ({_inr(a.pay_month)} a month)" if yearly and lakh >= 1 else
                       f"{_inr(amount)} a year ({_inr(a.pay_month)} a month)" if yearly else f"{_inr(a.pay_month)} a month")
        break
    if re.search(r"\bremote\b|work from home|\bwfh\b", q):
        a.modes.add("remote")
    if re.search(r"\bhybrid\b", q):
        a.modes.add("hybrid")
    if re.search(r"on-?site|in[- ]office|\boffice\b", q):
        a.modes.add("onsite")
    if re.search(r"\bintern(ship)?s?\b", q):
        a.job_type = "internship"
    elif re.search(r"full[- ]time|\bfte\b|permanent", q):
        a.job_type = "full_time"
    if re.search(r"\b(?:find|show|search|look(?:ing)? for|want)\b", q) and re.search(r"\b(?:jobs?|roles?|internships?)\b", q):
        a.families = {key for key, pattern in FAMILIES.items() if re.search(pattern, q, re.I)}
        if len(a.families) > 1:
            a.families.discard("software")
    for c in sorted(cities | set(_PLACES), key=len, reverse=True):
        if c and c not in ("india", "remote", "unknown") and re.search(rf"\b{re.escape(c)}\b", q):
            a.city, a.places = _PLACES.get(c, (c.title(), {c}))
            break
    return a


def _asked(p: dict, a: Ask) -> tuple[bool, list[str]]:
    """(still possible, what can't be confirmed). A stated value that breaks the ask rules the job out; an unstated one doesn't."""
    unsure = []
    if a.families and not any(re.search(FAMILIES[key], p["title"], re.I) for key in a.families):
        return False, []
    if a.pay_op:
        hi = p.get("pay_max_month")
        if hi is None:
            unsure.append("pay not listed")
        elif (a.pay_op == "min" and hi < a.pay_month) or (a.pay_op == "max" and hi > a.pay_month):
            return False, []
    if a.modes:
        if p["work_mode"] in ("unknown", None, ""):
            unsure.append("work mode not stated")
        elif p["work_mode"] not in a.modes:
            return False, []
    if a.job_type:
        if p["job_type"] in ("unknown", None, ""):
            unsure.append("job type not stated")
        elif p["job_type"] != a.job_type:
            return False, []
    if a.places:
        where_ = f"{p.get('city') or ''} {p.get('location') or ''}".lower()
        if not any(re.search(rf"\b{re.escape(x)}\b", where_) for x in a.places):
            if p["work_mode"] != "remote":
                return False, []
            return True, unsure + ["REMOTE"]  # not in the place, but remote: listed apart
    return True, unsure


def _answer_ask(shown: list[dict], a: Ask) -> dict:
    asked = []
    if a.families:
        labels = {"ai_ml": "AI/ML", "data_science": "data science", "full_stack": "full stack"}
        asked.append(" or ".join(labels.get(key, key) for key in sorted(a.families)))
    if a.pay_op:
        asked.append(("pay above " if a.pay_op == "min" else "pay up to ") + a.pay_words)
    if a.modes:
        asked.append(" or ".join(_MODE[m] for m in ("remote", "hybrid", "onsite") if m in a.modes))
    if a.job_type:
        asked.append("internship" if a.job_type == "internship" else "full-time")
    if a.city:
        asked.append(f"in {a.city} (or remote)")
    sure, maybe, remote = [], [], []
    for p in shown:
        ok, unsure = _asked(p, a)
        if ok and "REMOTE" in unsure:
            remote.append(p)
        elif ok:
            (maybe if unsure else sure).append((p, unsure))
    maybe.sort(key=lambda x: len(x[1]))  # fewer unknowns first; stable, so best chances stay first within each group
    lines = [f"You asked for: {' · '.join(asked)}. Checked against your {len(shown)} picks, best chances first."]
    if a.pay_op:
        stated = [p for p in shown if p.get("pay_max_month") is not None]
        below = [p for p in stated if not _asked(p, Ask(pay_op=a.pay_op, pay_month=a.pay_month))[0]]
        lines.append(f"Pay: {len(stated)} of {len(shown)} state pay; {len(below)} of those miss your figure"
                     + (f" (e.g. {_name(below[0])}: {below[0]['pay_text']})" if below else "")
                     + f". The other {len(shown) - len(stated)} don't list pay, so I can't confirm or rule them out.")
    if a.modes:
        unk = sum(1 for p in shown if p["work_mode"] in ("unknown", None, ""))
        hit = sum(1 for p in shown if p["work_mode"] in a.modes)
        lines.append(f"Work mode: {hit} are {' or '.join(_MODE[m] for m in ('remote', 'hybrid', 'onsite') if m in a.modes)}; {unk} don't say.")
    pot = lambda p: f"{p['potential']['score']}/100" if p["potential"]["score"] is not None else "no score"
    if sure:
        lines.append("Meets everything you asked, as stated in the posting:\n" + "\n".join(f"• {_name(p)} ({p['location']}): {pot(p)}, {p['pay_text'] or 'pay not listed'}, {_MODE.get(p['work_mode'], 'work mode not stated')}" for p, _ in sure[:8]))
    else:
        lines.append("No pick states everything you asked.")
    if maybe:
        lines.append("Possible, but the posting doesn't say everything (ask the employer before applying):\n" + "\n".join(f"• {_name(p)} ({p['location']}): {pot(p)}; {', '.join(u)}" for p, u in maybe[:8]))
    if remote:
        lines.append(f"Remote, so open to you from {a.city} too:\n" + "\n".join(f"• {_name(p)} ({p['location']}): {pot(p)}" for p in remote[:5]))
    if not sure and not maybe and not remote:
        lines.append("Nothing fits. Try a lower pay figure or another work mode.")
    if a.pay_op:
        lines.append("Your saved pay floor is unchanged; set it under Your search to apply it everywhere.")
    every = [p for p, _ in sure + maybe] + remote
    return _out("\n\n".join(lines), every[:10], {"label": " · ".join(asked), "ids": [p["id"] for p in every]})


def reply(s: Session, user: User, text: str, today=None) -> dict:
    box = picks_svc.inbox(s, user, True, today)
    all_ = box["picks"]
    shown = [p for p in all_ if not p["set_aside"]]
    aside = [p for p in all_ if p["set_aside"]]
    q = text.lower()
    if not all_:
        return {"text": "There are no jobs in the system yet. Run the pipeline first, then ask again.", "picks": [], "suggestions": []}

    if _has(q, "set aside", "aside", "hidden", "removed", "rejected", "why not", "filtered", "missing job"):
        if not aside:
            return _out("Nothing was set aside. Every job passed the open, safe, pay and eligibility checks.", [])
        lines = [f"• {_name(p)}: {p['set_aside_text']}." for p in aside[:8]]
        return _out(f"{len(aside)} job{'s' if len(aside) != 1 else ''} set aside, each for one stated reason:\n" + "\n".join(lines) +
                    "\nThey stay in the list under “Show set aside”, with the posting's own words.", aside[:6])

    ask = parse_ask(q, {(p.get("city") or "").lower() for p in all_})
    if not ask.any() and _has(q, "location", "city", "cities", "where", "based"):
        counts: dict[str, int] = {}
        for p in shown:
            c = "Remote" if p["work_mode"] == "remote" else (p.get("city") or "unknown").title()
            counts[c] = counts.get(c, 0) + 1
        top = sorted(counts.items(), key=lambda x: -x[1])
        return _out(f"Where your {len(shown)} picks are:\n" + "\n".join(f"• {c}: {n}" for c, n in top[:10]) +
                    "\nName a place to narrow it, e.g. “jobs in Pune” or “Delhi NCR, hybrid”.", shown[:6])
    if ask.any() and not _has(q, "closed", "accepting", "expired", "skill", "gap", "lack", "learn"):
        return _answer_ask(shown, ask)
    narrowed = None
    if ask.any():
        shown = [p for p in shown if _asked(p, ask)[0]]
        narrowed = {"label": text.strip()[:60], "ids": [p["id"] for p in shown]}

    if _has(q, "closed", "open", "accepting", "status", "live", "active", "expired", "still"):
        lines = []
        for p in shown[:8]:
            when = _day(p["last_checked_at"])
            lines.append(f"• {_name(p)}: {p['status']} when checked on {when}" + (f" ({p['check_note']})" if p["check_note"] else "") + ".")
        return _out("I check each listing at its source and keep the date. “Open” means the listing still resolved then. It does not prove the employer is still hiring.\n" + "\n".join(lines),
                    shown[:6], narrowed)

    if _has(q, "pay", "salary", "stipend", "ctc", "lpa", "earn", "money"):
        lines = [f"• {_name(p)}: " + (p["pay_text"] if p["pay_text"] else "pay not listed") + "." for p in shown[:8]]
        floor = user.min_pay_month
        return _out(f"Your pay floor is ₹{floor:,} a month. A job with no listed pay is shown as unknown, and I don't guess.\n" + "\n".join(lines), shown[:6])

    if _has(q, "remote", "on-site", "onsite", "hybrid", "office", "work mode", "location", "where"):
        lines = []
        for p in shown[:8]:
            m = _MODE.get(p["work_mode"])
            lines.append(f"• {_name(p)}: " + (f"{m}" + (f", “{p['work_mode_quote'].rstrip('. ')}”" if p["work_mode_quote"] else "") if m else "work mode not stated in the posting") + ".")
        return _out("\n".join(lines), shown[:6])

    if _has(q, "skill", "gap", "lack", "learn", "improve"):
        counts: dict[str, int] = {}
        for p in shown:
            for sk in p["missing_skills"]:
                counts[sk] = counts.get(sk, 0) + 1
        if not counts:
            return _out("Every skill named in your shown picks is on your profile.", shown[:6], narrowed)
        top = sorted(counts.items(), key=lambda x: -x[1])[:6]
        return _out("Skills named in the postings that aren't on your profile, by how many shown picks name them:\n" +
                    "\n".join(f"• {k}: {n} pick{'s' if n != 1 else ''}" for k, n in top) +
                    "\nIf you do have one, say so in a job's chat. It is saved only if you confirm.", shown[:6], narrowed)

    if _has(q, "realistic", "qualify", "eligible", "can i get", "chance", "fit", "student", "fresher", "experience", "best", "top", "find", "recommend", "which", "pick"):
        elig = [p for p in shown if p["label"] == "eligible"]
        chk = [p for p in shown if p["label"] == "check"]
        parts = []
        if elig:
            parts.append("Best chances first (Hiring Potential, a score not a probability), all meeting every stated requirement:\n" +
                         "\n".join(f"• {_name(p)}: {p['potential']['score']}/100" + (f", from {round(p['potential']['coverage'] * 100)}% of factors" if p['potential']['coverage'] < 0.7 else "") for p in elig[:6]))
        if chk:
            parts.append("Worth a closer look, because something is unknown:\n" +
                         "\n".join(f"• {_name(p)}: " + ("; ".join(_unknowns(p)) or p["summary"]) for p in chk[:6]))
        if aside:
            parts.append(f"{len(aside)} more were set aside. Ask “why were some jobs set aside?” to see each reason.")
        if not parts:
            parts.append("Nothing passed every check. Ask why jobs were set aside, or widen your pay and work-mode settings.")
        return _out("\n\n".join(parts), (elig + chk)[:6])

    n = len(shown)
    return _out(f"I can answer from your {n} checked pick{'s' if n != 1 else ''}: which you can realistically get, whether they're open, pay, work mode, missing skills, and why some were set aside. "
                "Open a job to ask about that one posting.", shown[:6])


def _out(text: str, picks: list[dict], focus: dict | None = None) -> dict:
    """focus: when the question narrowed the list (pay, place, work mode...), every matching id, so the picks pane can show the same set."""
    return {"text": text, "picks": [p["id"] for p in picks], "suggestions": SUGGESTIONS, "focus": focus}
