"""Tailoring engine.

What it may do                                   What it may never do
- rename a tool to the JD's spelling              - add a skill, tool or metric the resume doesn't show
  (Postgres -> PostgreSQL, React -> React.js)     - move a tool into a role where it wasn't used
- surface an honest implication                   - change any number
  (GitHub Actions -> "(CI/CD)")
- strengthen weak openings ("Worked on" -> "Developed")
- reorder bullets, projects and skills by JD relevance
- write a summary from facts already in the resume
- add skills the user explicitly confirms (Skills section only)

Every rewritten bullet passes `validate`; anything that fails falls back to the safer version.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field

from . import kb
from .model import Bullet, Entry, JobDescription, Keyword, Resume, plain

PROPER = {"language", "framework", "database", "tool", "cloud", "ml"}
WEAK_OPENERS = [
    (r"^worked on\b", "Developed"), (r"^responsible for\b", "Owned"), (r"^helped (?:the team )?(?:to )?", "Helped "),
    (r"^involved in\b", "Contributed to"), (r"^assisted (?:in|with)\b", "Supported"), (r"^was part of\b", "Contributed to"),
    (r"^did\b", "Completed"), (r"^tasked with\b", "Delivered"), (r"^participated in\b", "Contributed to"), (r"^handled\b", "Managed"),
]
GERUND = {"writing": "Wrote", "building": "Built", "developing": "Developed", "managing": "Managed", "designing": "Designed", "maintaining": "Maintained",
          "creating": "Created", "implementing": "Implemented", "handling": "Handled", "testing": "Tested", "fixing": "Fixed", "leading": "Led",
          "running": "Ran", "setting": "Set", "deploying": "Deployed", "monitoring": "Monitored", "optimizing": "Optimized", "optimising": "Optimised",
          "improving": "Improved", "integrating": "Integrated", "automating": "Automated", "migrating": "Migrated", "analyzing": "Analyzed",
          "reviewing": "Reviewed", "documenting": "Documented", "debugging": "Debugged", "refactoring": "Refactored", "shipping": "Shipped"}
HELPED_VERBS = {"move": "Migrated", "build": "Built", "create": "Created", "design": "Designed", "write": "Wrote", "set up": "Set up", "improve": "Improved", "fix": "Fixed", "develop": "Developed", "migrate": "Migrated", "implement": "Implemented"}
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass
class KeywordStatus:
    kw: Keyword
    status: str            # present | renamed | implied | confirmed | missing
    evidence: str = ""     # resume text or the skill that implies it
    used_in_resume: bool = False
    related: list[dict] = field(default_factory=list)  # missing only: nearby skills the resume does show (a hint, never added)


@dataclass
class TailorResult:
    resume: Resume
    jd: JobDescription
    statuses: list[KeywordStatus]
    supported: set[str]
    bullet_changes: list[tuple[str, str, list[str]]] = field(default_factory=list)  # (before, after, notes)
    rejected: list[tuple[str, str, str]] = field(default_factory=list)            # (original, proposal, reason)
    dropped: list[str] = field(default_factory=list)
    reader: str = "offline-rules"
    summary_note: str = ""   # how the summary was made: written, tailored from yours, or rewritten by the model
    evidence: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    execution: dict = field(default_factory=dict)
    qualifications: list[dict] = field(default_factory=list)


def nums(s: str) -> set[str]:
    return {n.replace(",", "") for n in NUM.findall(s)}


def skills_in(s: str) -> set[str]:
    return set(kb.find(s))


def entry_text(e: Entry) -> str:
    return " ".join(e.header + [e.tech] + [b.original for b in e.bullets])


CLAIM_TERMS = [r"fine[- ]?tun\w*", r"pre[- ]?train\w*", r"\btrained\b", r"\bbenchmark\w*"]


def validate(original: str, proposal: str, allowed: set[str]) -> str | None:
    """None if the proposal is honest relative to the original; else the reason it isn't."""
    if not 20 <= len(proposal) <= max(260, len(original) * 2):
        return "length out of range"
    extra_nums = nums(proposal) - nums(original)
    if extra_nums:
        return f"new number(s): {', '.join(sorted(extra_nums))}"
    new_sk = skills_in(proposal) - skills_in(original) - allowed
    if new_sk:
        return f"skill(s) not shown in this role: {', '.join(sorted(new_sk))}"
    if re.search(r"\b(I|my|me)\b", proposal):
        return "first person"
    for pat in CLAIM_TERMS:  # what was actually done must not be reworded into something else ("fine-tuned" -> "optimized")
        if re.search(pat, original, re.I) and not re.search(pat, proposal, re.I):
            return f"drops what the original says was done ({re.search(pat, original, re.I).group(0).strip()})"
    return None


def _strengthen(text: str) -> tuple[str, list[str]]:
    low = text.lower()
    for pat, rep in WEAK_OPENERS:
        m = re.match(pat, low)
        if not m:
            continue
        rest = text[m.end():].lstrip()
        first = rest.split(" ", 1)
        if first and first[0].lower() in GERUND:
            verb = GERUND[first[0].lower()]
            tail = first[1] if len(first) > 1 else ""
            tail = re.sub(r"\b(and|,)\s+(\w+ing)\b", lambda g: f"{g.group(1)} {GERUND.get(g.group(2).lower(), g.group(2)).lower()}" if g.group(2).lower() in GERUND else g.group(0), tail)
            return f"{verb} {tail}".strip(), [f'opened with "{verb}" instead of "{text[:m.end()].strip()} {first[0]}"']
        if rep == "Helped ":
            for v, strong in HELPED_VERBS.items():
                if rest.lower().startswith(v + " "):
                    return f"{strong} {rest[len(v) + 1:]}", [f'opened with "{strong}" instead of "{text[:m.end()].strip()}"']
            return text, []
        return f"{rep} {rest}", [f'opened with "{rep}" instead of "{text[:m.end()].strip()}"']
    return text, []


def offline_rewrite(text: str, kws: dict[str, Keyword], allowed: set[str], surfaced: set[str], already: set[str] = frozenset(),
                    preserve_content: bool = False) -> tuple[str, list[str]]:
    notes: list[str] = []
    out = text
    # 1. JD spelling for tools this bullet already names
    for name, kw in kws.items():
        sk = kb.BY_NAME[name.lower()]
        if sk.category not in PROPER or not sk.rename_ok or name not in allowed:
            continue

        def sub(m: re.Match, kw=kw) -> str:
            if m.group(0) != kw.surface and m.group(0).lower() != kw.surface.lower():
                notes.append(f'"{m.group(0)}" → "{kw.surface}" (JD spelling)')
                return kw.surface
            if m.group(0) != kw.surface:
                return kw.surface
            return m.group(0)

        out = sk.pattern.sub(sub, out)
    if preserve_content:
        return (out, notes) if nums(out) == nums(text) else (text, [])
    # 2. at most one honest implication per bullet, at the end of the clause that names the tool
    present = skills_in(out)
    for name, kw in sorted(kws.items(), key=lambda x: -x[1].weight):
        if name in present or name in surfaced or name in already or kw.soft or kw.category != "concept":
            continue
        tool = next((t for t in present if name in kb.BY_NAME[t.lower()].implies), None)
        if not tool:
            continue
        m = kb.BY_NAME[tool.lower()].pattern.search(out)
        cut = re.search(r"[;:]|,\s(?=[a-z]+ed\b)|\.\s", out[m.end():])
        end = m.end() + cut.start() if cut else len(out.rstrip(". "))
        label = kw.surface if any(ch.isupper() for ch in kw.surface[1:]) else kw.surface[:1].lower() + kw.surface[1:]
        out = f"{out[:end].rstrip()} ({label}){out[end:]}"
        notes.append(f'added "({label})": {tool} is evidence of {kw.name}')
        surfaced.add(name)
        break
    # 3. stronger opening verb
    out, n = _strengthen(out)
    notes += n
    out = out.strip().rstrip(".")
    return out[:1].upper() + out[1:], notes


def score(text: str, kws: dict[str, Keyword]) -> float:
    found = skills_in(text)
    return sum(k.weight for n, k in kws.items() if n in found)


# ------------------------------------------------------------------ Claude rewriting (optional)
CLAUDE_PROMPT = """Rewrite these resume bullets for the job below. Rules, all mandatory:
- Keep every fact and every number exactly; never add numbers, tools, team sizes, or outcomes that aren't in the original bullet.
- You may only name these skills, and only if the original bullet supports them: {allowed}
- Prefer the job's spelling of terms: {spellings}
- Start with a strong past-tense verb. One line, under 30 words. No first person.
JOB: {title} at {company}. Most important keywords: {top}
BULLETS (JSON): {bullets}
Return only JSON: [{{"i": 0, "text": "..."}}]"""


def claude_bullets(client, model: str, jd: JobDescription, entry: Entry, allowed: set[str], kws: dict[str, Keyword]) -> dict[int, str]:
    prompt = CLAUDE_PROMPT.format(allowed=", ".join(sorted(allowed)) or "(none)", spellings=", ".join(f"{k.name}→{k.surface}" for k in kws.values() if k.surface != k.name) or "(none)",
                                  title=jd.title, company=jd.company or "the company", top=", ".join(k.surface for k in jd.keywords[:12]),
                                  bullets=json.dumps([{"i": i, "text": b.original} for i, b in enumerate(entry.bullets)]))
    msg = client.messages.create(model=model, max_tokens=1500, messages=[{"role": "user", "content": prompt}])
    text = "".join(getattr(b, "text", "") for b in msg.content)
    m = re.search(r"\[.*\]", text, re.S)
    try:
        return {int(x["i"]): plain(str(x["text"])) for x in json.loads(m.group(0) if m else "[]") if isinstance(x, dict)}
    except (json.JSONDecodeError, KeyError, ValueError, TypeError):
        return {}


# ------------------------------------------------------------------ main
def tailor(resume: Resume, jd: JobDescription, confirmed: list[str] | None = None, claude=None, model: str = "",
           preserve_content: bool = False, general: bool = False, writers: list | None = None,
           configured_provider: str = "offline", overrides: dict[str, str] | None = None,
           regenerate: str | None = None, prior: dict | None = None) -> TailorResult:
    r = copy.deepcopy(resume)
    kws = {k.name: k for k in jd.keywords}
    body = r.raw_text
    for c in r.contact:
        body = body.replace(c, " ")
    r.raw_text = body
    have = skills_in(body)
    implied = kb.implied_by(have)
    conf = set()
    for c in confirmed or []:
        hit = kb.find(c)
        conf |= set(hit) if hit else {c.strip()}
    conf -= have
    supported = have | set(implied) | conf
    using_model = claude is not None and not preserve_content
    res = TailorResult(r, jd, [], supported, reader=(getattr(claude, "label", None) or f"anthropic:{model}") if using_model else "offline-rules")

    if preserve_content:
        from .intelligence import improve
        from .qualifications import assessments, candidate_summary

        res.evidence, res.decisions, res.execution = improve(r, jd, writers or [], configured_provider, general, overrides, regenerate, prior)
        used = res.execution["provider_used"]
        res.reader = f"{used}:{res.execution['model']}" if used != "offline" else "offline-rules"
        r.headline, r.summary, res.summary_note = candidate_summary(resume, jd, general, res.evidence)
        res.qualifications = assessments(resume, jd, conf, res.evidence)
        res.bullet_changes = [(row["original_text"], row["rewritten_text"], [row["change_reason"]])
                              for row in res.decisions if row["change_type"] != "retained"]
        res.rejected = [(row["original_text"], "", row["rejected_rewrite"]) for row in res.decisions if row["rejected_rewrite"]]
    else:
        _legacy_bullets(res, kws, have, claude, model)
        r.summary, res.summary_note = build_summary(r, jd, kws, supported, resume.summary, claude, model, general)

    r.projects.sort(key=lambda e: -e.score)
    skill_support = have | conf if preserve_content else supported
    r.skills = build_skills(r, kws, skill_support, conf)
    if preserve_content:
        seen = set()
        for category, items in r.skills.items():
            keep = []
            for item in items:
                names = kb.find(item)
                key = next(iter(names)).lower() if len(names) == 1 and re.fullmatch(r"[\w.+# /-]+", item) else item.lower()
                if key not in seen:
                    seen.add(key)
                    keep.append(item)
            r.skills[category] = keep
        r.skills = {category: items for category, items in r.skills.items() if items}

    for k in jd.keywords:
        if k.name in have:
            ev = next((m.group(0) for m in kb.BY_NAME[k.name.lower()].pattern.finditer(resume.raw_text)), k.name)
            st = "present" if ev.lower() == k.surface.lower() or kb.BY_NAME[k.name.lower()].category not in PROPER else "renamed"
            res.statuses.append(KeywordStatus(k, st, ev))
        elif k.name in implied:
            res.statuses.append(KeywordStatus(k, "implied", implied[k.name]))
        elif k.name in conf:
            res.statuses.append(KeywordStatus(k, "confirmed", "you confirmed it"))
        else:
            res.statuses.append(KeywordStatus(k, "missing", related=kb.related(k.name, have)))
    return res


def _legacy_bullets(res: TailorResult, kws: dict[str, Keyword], have: set[str], claude, model: str) -> None:
    r, jd = res.resume, res.jd

    surfaced: set[str] = set()
    for section in (r.experience, r.projects):
        for e in section:
            own = skills_in(entry_text(e))
            allowed = own | set(kb.implied_by(own))
            proposals = {}
            if claude is not None and e.bullets:
                try:
                    proposals = claude_bullets(claude, model, jd, e, allowed, kws)
                except Exception as ex:  # network/API trouble: fall back, note it once
                    res.rejected.append(("(all bullets)", "", f"Model call failed: {type(ex).__name__}"))
            for i, b in enumerate(e.bullets):
                safe, notes = offline_rewrite(b.original, kws, allowed, surfaced, have)
                text = safe
                if i in proposals:
                    why = validate(b.original, proposals[i], allowed)
                    if why is None:
                        text, notes = proposals[i].strip().rstrip("."), [f"rewritten by {res.reader.split(':')[0]}; checked: same numbers, no new skills"]
                    else:
                        res.rejected.append((b.original, proposals[i], why))
                if validate(b.original, text, allowed) is not None:  # belt and braces for the rule-based path too
                    text, notes = b.original, []
                b.text, b.changes, b.score = text, notes, score(text, kws)
                if text != b.original:
                    res.bullet_changes.append((b.original, text, notes))
            e.bullets.sort(key=lambda x: -x.score)
            e.score = score(entry_text(e) + " " + " ".join(b.text for b in e.bullets), kws)
            if e.section == "projects" and e.tech:
                items = [t.strip() for t in e.tech.split(",") if t.strip()]
                def rank(t: str) -> float:
                    return -max((kws[n].weight for n in kb.find(t) if n in kws), default=0)
                renamed = []
                for t in sorted(items, key=rank):
                    for n in kb.find(t):
                        if n in kws and kb.BY_NAME[n.lower()].category in PROPER and kws[n].surface.lower() != t.lower() and kb.BY_NAME[n.lower()].rename_ok:
                            t = kws[n].surface
                    renamed.append(t)
                e.tech = ", ".join(renamed)



CATS = [("Languages", {"language"}), ("Frameworks & Libraries", {"framework", "ml"}), ("Databases", {"database"}),
        ("Tools & Cloud", {"tool", "cloud"}), ("Concepts", {"concept"})]
SKIP_CONCEPTS = {"Problem solving", "Communication", "Deployment", "Debugging", "Full stack development", "Frontend development", "Backend development"}


def build_skills(r: Resume, kws: dict[str, Keyword], supported: set[str], confirmed: set[str]) -> dict[str, list[str]]:
    """Technical skills for this job. With a skills section: keep its categories and every item in its own wording (the
    posting's spelling for a tool the item names), most job-relevant items and categories first, then add job keywords the
    resume supports but the section doesn't list. Without one: build it from what the resume shows."""
    if not r.skills:
        return _fresh_skills(r, kws, supported, confirmed)
    weight = lambda n: kws[n].weight if n in kws else 0
    listed: set[str] = set()
    cats: list[tuple[float, int, str, list[str]]] = []
    for ci, (cat, items) in enumerate(r.skills.items()):
        ranked = []
        for ii, item in enumerate(items):
            found = kb.find(item)
            listed |= set(found)
            label = item
            for n, ms in found.items():  # "Postgres" -> "PostgreSQL" where the posting says so; "(ES6+)" and versions stay
                sk = kb.BY_NAME[n.lower()]
                if n in kws and sk.category in PROPER and sk.rename_ok and ms[0].group(0).lower() != kws[n].surface.lower() and len(found) == 1:
                    label = label[:ms[0].start()] + kws[n].surface + label[ms[0].end():]
            ranked.append((-max((weight(n) for n in found), default=0), ii, label))
        ranked.sort()
        cats.append((sum(-w for w, _, _ in ranked), ci, cat, [x for _, _, x in ranked]))
    out = {cat: items for _, _, cat, items in sorted(cats, key=lambda c: (-c[0], c[1]))}

    not_skills = re.compile(r"course|interest|hobb|spoken|soft skill|certif|achiev", re.I)

    def home(n: str) -> str:
        """The category whose items are most like n (same kind of skill), else a standard one. Never Coursework or Interests."""
        kind = kb.BY_NAME[n.lower()].category if n.lower() in kb.BY_NAME else "tool"
        if kind == "concept":
            return next((c for c in out if re.search(r"concept|core|area|expertise|competenc|fundamental", c, re.I)), "Concepts")
        like = lambda c: sum(1 for it in out[c] for m in kb.find(it) if kb.BY_NAME[m.lower()].category == kind)
        best = max((c for c in out if not not_skills.search(c)), key=like, default=None)
        return best if best and like(best) else next(label for label, kinds in CATS if kind in kinds)

    text = " ".join(x for items in out.values() for x in items).lower()
    adds = []
    for n in sorted(supported | confirmed, key=lambda n: (-weight(n), n)):
        sk = kb.BY_NAME.get(n.lower())
        if not (n in kws or n in confirmed) or (sk and sk.category == "concept" and n in SKIP_CONCEPTS):
            continue
        label = kws[n].surface if n in kws else n
        label = "Django REST Framework (DRF)" if label == "DRF" else label
        # a tool already listed was renamed in place; a concept listed in other words ("DBMS") is added in the posting's words
        if n in listed and (not sk or sk.category != "concept" or label.lower() in text):
            continue
        adds.append((n, label))
    for n, label in adds:
        out.setdefault(home(n), []).append(label)
    return out


def _fresh_skills(r: Resume, kws: dict[str, Keyword], supported: set[str], confirmed: set[str]) -> dict[str, list[str]]:
    """No skills section in the resume: JD-matching skills first, in the JD's spelling, then every other tool the resume names."""
    placed: dict[str, list[str]] = {c: [] for c, _ in CATS}
    used: set[str] = set()
    weight = lambda n: kws[n].weight if n in kws else 0

    def put(name: str, label: str):
        sk = kb.BY_NAME.get(name.lower())
        cat = next((c for c, cs in CATS if sk and sk.category in cs), "Tools & Cloud")
        if name in used or (sk and sk.category == "concept" and (name in SKIP_CONCEPTS or name not in kws)):
            return
        used.add(name)
        placed[cat].append(label)

    for n in sorted(supported, key=lambda n: -weight(n)):
        if n in kws:
            put(n, kws[n].surface if kws[n].surface != "DRF" else "Django REST Framework (DRF)")
    for n in sorted(skills_in(r.raw_text)):
        sk = kb.BY_NAME[n.lower()]
        if sk.category in PROPER and n not in kws and kb.SKILLS.index(sk) < kb.CURATED:
            put(n, n)
    for c in confirmed:
        if c not in used:
            put(c, kws[c].surface if c in kws else c)
    return {c: v for c, v in placed.items() if v}


DEGREE = re.compile(r"(Bachelor|Master)(?:'s)?(?:\s+of\s+[A-Za-z]+(?:\s+(?:in|and)\s+[A-Za-z]+)?)?(?:\s*\(Hons\.?\))?"
                    r"|B\.?\s?E\.?(?=[\s,(]|$)|B\.?\s?Tech|M\.?\s?Tech|B\.?\s?Sc|M\.?\s?Sc|B\.?\s?S\.?(?=[\s,]|$)|M\.?\s?S\.?(?=[\s,]|$)|BCA|MCA|MBA|Ph\.?\s?D|BBA|B\.?\s?Com", re.I)
FIELD = re.compile(r"(Computer Science(?: (?:and|&) Engineering)?|Information Technology|Electronics(?: (?:and|&) (?:Communication|Electrical|Instrumentation))?(?: Engineering)?|"
                   r"Electrical(?: (?:and|&) Electronics)?(?: Engineering)?|Mechanical(?: Engineering)?|Chemical(?: Engineering)?|Civil(?: Engineering)?|"
                   r"Data Science|Mathematics(?: and Computing)?|Physics|Biotechnology|Economics|Artificial Intelligence(?: (?:and|&) (?:Machine Learning|Data Science))?)", re.I)


def _who(r: Resume) -> str:
    """'Computer Science student (graduating 2027)', from the resume's own education line; else the latest role's title."""
    from datetime import date

    edu = r.education[0] if r.education else None
    if edu:
        line = f"{edu.title} {edu.org}"
        field = FIELD.search(line)
        deg = DEGREE.search(line)
        yr = re.findall(r"(?:19|20)\d\d", f"{edu.dates} {edu.title} {edu.org}")
        grad = int(yr[-1]) if yr else 0
        studying = grad >= date.today().year or re.search(r"expected|pursuing|current|present|\d(?:st|nd|rd|th) year", line + edu.dates, re.I)
        what = field.group(0) if field else (deg.group(0).strip() if deg else "")
        if what:
            return f"{what} {'student' if studying else 'graduate'}" + (f" (graduating {grad})" if studying and grad else "")
    if _work(r) and _work(r)[0].title:
        return _work(r)[0].title
    return ""


NUM_WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                              "sixteen seventeen eighteen nineteen twenty".split())}
NUM_WORDS.update({"thirty": "30", "forty": "40", "fifty": "50", "hundred": "100", "thousand": "1000", "dozen": "12"})


def word_nums(s: str) -> set[str]:
    return {NUM_WORDS[w] for w in re.findall(r"[a-z]+", s.lower()) if w in NUM_WORDS and w != "one"}


LEADERSHIP = re.compile(r"\b(chair\w*|president|secretary|treasurer|captain|convee?n[eo]r|organi[sz]er|coordinator|volunteer|ambassador|representative|head|lead) of\b|"
                        r"^(chair\w*|vice[- ]president|president|secretary|treasurer|captain|conven[eo]r|organi[sz]er|coordinator|volunteer|ambassador|representative)\b", re.I)


def _work(r: Resume) -> list[Entry]:
    """Roles that count as work experience: not club or society positions (Chair, President, Volunteer ...)."""
    return [e for e in r.experience if not LEADERSHIP.search(e.title or "")]


def _months(r: Resume) -> int:
    mi = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    months = 0
    for e in _work(r):
        m = re.findall(rf"({'|'.join(mi)})[a-z]*\.?\s+((?:19|20)\d\d)", e.dates.lower())
        if len(m) == 2:
            months += max(1, (int(m[1][1]) - int(m[0][1])) * 12 + mi.index(m[1][0]) - mi.index(m[0][0]) + 1)
    return months


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"


def jd_spelling(text: str, kws: dict[str, Keyword]) -> str:
    """Tools the text already names, in the posting's spelling (Postgres -> PostgreSQL). Nothing is added."""
    for name, kw in kws.items():
        sk = kb.BY_NAME[name.lower()]
        if sk.category in PROPER and sk.rename_ok:
            text = sk.pattern.sub(lambda m, kw=kw: kw.surface if m.group(0).lower() != kw.surface.lower() else m.group(0), text)
    return text


SUMMARY_PROMPT = """Write the SUMMARY section of a resume for this job. 2 or 3 sentences, at most 60 words, no first person, no headings.
Use only facts given below; never add a skill, tool, number, employer or achievement that is not in them. Prefer the job's spelling of terms.
State a length of experience only exactly as CANDIDATE FACTS gives it, and never call club or society roles work experience.
{basis}
JOB: {title} at {company}. Most important keywords: {top}
CANDIDATE FACTS: {who}. {exp}. Skills the resume shows that the job asks for: {skills}.
RESUME (for facts only): {resume}
Return only the summary text."""


def _model_summary(client, model: str, r: Resume, jd: JobDescription, original: str, facts: dict, allowed: set[str]) -> str | None:
    basis = f"Their current summary, to tailor (keep its facts): {original}" if original else "They have no summary yet; write one."
    msg = client.messages.create(model=model, max_tokens=400, messages=[{"role": "user", "content": SUMMARY_PROMPT.format(
        basis=basis, title=jd.title, company=jd.company or "the company", top=", ".join(k.surface for k in jd.keywords[:12]),
        who=facts["who"] or "candidate", exp=facts["exp"] or "no work experience listed", skills=", ".join(facts["top"]) or "(none)",
        resume=r.raw_text[:3500])}])
    text = plain(" ".join(getattr(b, "text", "") for b in msg.content)).strip().strip('"')
    if not 80 <= len(text) <= 480 or re.search(r"\b(I|my|me)\b", text):
        return None
    known = nums(r.raw_text) | nums(facts["exp"]) | nums(facts["who"])
    if (nums(text) | word_nums(text)) - known:   # every number, digits or words ("six months"), must be in the resume or the facts
        return None
    if re.search(r"\b(?:months?|years?)\b", text, re.I) and not facts["exp"]:
        return None                               # no work-experience duration to state
    if skills_in(text) - skills_in(r.raw_text) - allowed:  # every skill must be one the resume shows
        return None
    return text


def build_summary(r: Resume, jd: JobDescription, kws: dict[str, Keyword], supported: set[str], original: str = "",
                  claude=None, model: str = "", general: bool = False) -> tuple[str, str]:
    """A job-specific summary. If the resume has one, it is kept and tailored: its sentences in their order, tools in the
    posting's spelling, and a closing line naming the role and the matching skills it didn't mention. If not, one is written from
    the resume's own facts. A model, if configured, may rewrite it, under the same rules (no new numbers or skills)."""
    core = {"language", "framework", "database", "cloud", "ml"}
    top = [kws[n].surface if kws[n].surface != "DRF" else "Django REST Framework"
           for n in sorted((n for n in supported if n in kws and kb.BY_NAME[n.lower()].category in core), key=lambda n: (-kws[n].weight, n))][:5]
    months = _months(r)
    kinds = [k for k in dict.fromkeys(re.sub(r"\s*(engineering\s*)?intern(ship)?\b", "", e.title, flags=re.I).strip() for e in _work(r) if e.title) if k]
    interned = all(re.search(r"intern", e.title, re.I) for e in _work(r) if e.title)
    exp = (f"{months} months of {'internship ' if interned else ''}experience" + (f" ({' and '.join(kinds[:2])})" if kinds else "")) if months else ""
    who = _who(r)
    role = "" if general or (jd.title == "the role" and not jd.company) else f"the {jd.title} role{(' at ' + jd.company) if jd.company else ''}"

    if claude is not None:
        try:
            text = _model_summary(claude, model, r, jd, original, {"who": who, "exp": exp, "top": top}, supported)
            if text:
                return text, "rewritten by the model for this job; checked: no new numbers or skills"
        except Exception:
            pass

    if original.strip():
        sents = [jd_spelling(x.strip(), kws) for x in re.split(r"(?<=[.!?])\s+", plain(original.strip())) if x.strip()]
        sents = [x if x.endswith((".", "!", "?")) else x + "." for x in sents]
        body = " ".join(sents)
        extra = [t for t in top if t.lower() not in body.lower()][:3]
        if role:
            tail = f"Applying for {role}" + (f", with hands-on {_join(extra)}." if extra else ".")
        else:
            tail = f"Hands-on with {_join(extra)}." if extra else ""
        return f"{body} {tail}".strip(), "your summary, tailored: the posting's spelling and a closing line for this role"

    s1 = (who[:1].upper() + who[1:]) if who else "Candidate"
    if exp:
        s1 += f" with {exp}"
    if top:
        s1 += f", working with {_join(top)}"
    s2 = f"Applying for {role}." if role else ""
    return f"{s1}. {s2}".strip(), ("Written from your resume's facts." if general else "written for this role from your resume's facts (your resume had no summary)")
