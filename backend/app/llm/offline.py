"""Offline reader: deterministic rules standing in for the LLM.

It lets the whole product run with no API key, and makes tests reproducible. It follows
the same contract as the Claude reader: every value carries verbatim evidence, it can't
write the profile, and it answers only from the one job it is given.
"""
from __future__ import annotations

import re
from datetime import date

from .vocab import VOCAB, canon_skill, near_miss, skills_in

_BULLET = re.compile(r"^[\s●•*\-–·]+")
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _lines(text: str) -> list[str]:
    return [l for l in (_BULLET.sub("", x).strip() for x in text.splitlines()) if l]


# ---------------------------------------------------------------- requirements
def _req(kind, hard, label, quote, **params):
    return {"kind": kind, "hard": hard, "label": label, "quote": quote, "params": params}


def _rules_for_line(l: str) -> list[dict]:
    low = l.lower()
    out: list[dict] = []
    if "pursuing a phd" in low:
        out.append(_req("degree", True, "Pursuing a PhD", l, level="phd", student=True))
    elif re.search(r"pursuing (a |their )?(bachelor|master|degree)|pursuing/completing a degree|students or recent graduates", low):
        out.append(_req("degree", True, "Studying for a degree", l, level="bachelors_or_masters", student=True))
    elif re.search(r"bachelor'?s degree in|graduate/post-graduate in", low.replace("’", "'")):
        out.append(_req("degree", True, "Completed bachelor's degree", l, level="bachelors", completed=True))
    found = [x for x in ("IIT", "NIT", "IIIT") if re.search(rf"\b{x}\b", l)]
    if found and re.search(r"\bonly\b", low):
        out.append(_req("college", True, " / ".join(found) + " only", l, allowed=found))
    if re.search(r"tier[ -]?1", low):
        out.append(_req("college", True, "Tier 1 college", l, tier=1))
    ym = re.search(r"\b(first|second|third|fourth|final|pre-final|[1-4](?:st|nd|rd|th))[- ]year\b", low)
    if ym and re.search(r"student|pursuing|currently|studying|semester", low):
        w = ym.group(1)
        yr = {"first": 1, "second": 2, "third": 3, "fourth": 4, "final": 4, "pre-final": 3}.get(w) or int(w[0])
        out.append(_req("study_year", True, f"Year {yr} student", l, year=yr))
    if re.search(r"graduat|batch", low):
        years = sorted({int(y) for y in re.findall(r"\b(20\d\d)\b", l)})
        if years:
            out.append(_req("grad_year", True, "Graduating " + " or ".join(map(str, years)), l, years=years))
    if re.search(r"(circuital|cse|computer science|\bit\b)[^\n]*branch(es)? only", low):
        allowed = ["circuital"] if "circuital" in low else ["cs", "it"]
        out.append(_req("branch", True, "Branch: " + ", ".join(allowed).upper(), l, allowed=allowed))
    m = re.search(r"cgpa\D{0,12}(\d+(?:\.\d+)?)", low)
    if m and re.search(r"above|minimum|at least|\+", low):
        out.append(_req("cgpa", True, f"CGPA {m.group(1)} or above", l, min=float(m.group(1))))
    m = re.search(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s*(?:years?|yrs?)\b", low) or re.search(r"(\d+)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:\w+\s+){0,3}experience", low)
    if m and "week" not in low[m.start(): m.end() + 6]:
        lo = int(m.group(1))
        out.append(_req("experience", True, f"{lo}+ years' experience" if lo else "0–1 years' experience", l, min_years=lo))
    m = re.search(r"at least (one|1|two|2) (prior )?internships?", low)
    if m:
        n = {"one": 1, "1": 1, "two": 2, "2": 2}[m.group(1)]
        out.append(_req("internship", True, f"At least {n} prior internship", l, min_count=n))
    city = "bengaluru" if re.search(r"bangalore|bengaluru", low) else None
    if city and re.search(r"on-?site|in-office|in person|no remote", low):
        out.append(_req("location", True, "On-site in Bengaluru", l, city=city, onsite=True))
    elif city and re.search(r"remote or", low):
        out.append(_req("location", True, "Remote or Bengaluru office", l, city=city, remote_ok=True))
    elif city and re.fullmatch(r"(bangalore|bengaluru)(, india)?", low):
        out.append(_req("location", True, "Based in Bengaluru", l, city=city))
    if re.search(r"immediate joiners?|join immediately", low):
        out.append(_req("availability", True, "Join immediately", l, immediate=True))
    m = re.search(r"available from (\w+ \d{4}) to (\w+ \d{4})", l, re.I)
    if m:
        out.append(_req("availability", True, f"Available {m.group(1)} – {m.group(2)}", l, window=[m.group(1), m.group(2)]))
    m = re.search(r"duration:\s*(?:minimum\s*)?(\d+)\s*(year|month)", low)
    if m:
        months = int(m.group(1)) * (12 if m.group(2) == "year" else 1)
        out.append(_req("availability", False, f"{months}-month commitment", l, duration_months=months))
    return out


_SKILL_CUE = re.compile(r"required|must|understanding|knowledge|experience|familiar|proficien|comfortable|fundamentals|hands-on|skills", re.I)


# a source that could not get the posting text writes this line into the description; it becomes a visible "to check" item
NO_POSTING_TEXT = "(The employer's posting text was not available to this app. Open the Apply link to read it.)"
_SENIOR = re.compile(r"\b(senior|sr\.?|lead|principal|staff|manager|director|architect|head of)\b", re.I)


def extract_requirements(text: str) -> list[dict]:
    reqs, seen = [], set()
    skills_added: list[str] = []
    for l in _lines(text):
        for r in _rules_for_line(l):
            k = (r["kind"], tuple(sorted((a, str(b)) for a, b in r["params"].items())))
            if k not in seen:
                seen.add(k)
                reqs.append(r)
        if _SKILL_CUE.search(l) and len(skills_added) < 5:
            for s in skills_in(l):
                if s not in skills_added and len(skills_added) < 5:
                    skills_added.append(s)
                    reqs.append(_req("skill", False, s, l, name=s))
    return reqs


# ---------------------------------------------------------------- resume
_STATES = r"Karnataka|Maharashtra|Delhi|Tamil Nadu|Telangana|Rajasthan|Haryana|Uttar Pradesh|West Bengal|Gujarat|Punjab|Kerala|Andhra Pradesh|Madhya Pradesh|Odisha|Bihar|Chandigarh|Goa|Assam|Jharkhand|India|USA|UK|Singapore|Canada|Germany|UAE"
_DEGREE = re.compile(r"\b(?:B\.\s?E\.?|B\.\s?Tech\.?|BTech|M\.\s?Tech\.?|B\.\s?Sc\.?|M\.\s?Sc\.?|BCA|MCA|Ph\.?\s?D\.?|Bachelor of|Master of)[^,·|\n(]{0,45}")
_RANGE = re.compile(r"([A-Z][a-z]{2,8})\.?\s+(20\d\d)\s*(?:–|-|—|to)\s*(?:([A-Z][a-z]{2,8})\.?\s+(20\d\d)|(Present|present|Current|current|Now))")
_ROLE = re.compile(r"intern|engineer|developer|analyst|assistant|researcher|associate|consultant|lead|trainee|scientist", re.I)
_YEAR_WORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "final": 4, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4}
_SECTION_KEYS = [("education", r"educat|academic"), ("skills", r"skill|technolog|tech stack|tools"), ("experience", r"experience|employment|internship|work history"),
                 ("projects", r"project"), ("other", r"achiev|certif|award|activit|publication|extracurricular|position|volunteer")]
_NOSPLIT = {"ci/cd", "tcp/ip", "a/b", "ui/ux", "i/o", "ml/ai", "ai/ml"}


def _months(m: re.Match, today: date) -> int:
    a = MONTHS.get(m.group(1)[:3].lower(), 1)
    y1 = int(m.group(2))
    if m.group(5):
        b, y2 = today.month, today.year
    else:
        b, y2 = MONTHS.get(m.group(3)[:3].lower(), 1), int(m.group(4))
    return max(1, (y2 - y1) * 12 + (b - a) + 1)


def _heading(line: str) -> str | None:
    t = line.strip()
    if not t or len(t.split()) > 5 or re.search(r"[\d@|:·]", t) or t != t.upper() or not re.search(r"[A-Z]{3}", t):
        return None
    for name, pat in _SECTION_KEYS:
        if re.search(pat, t, re.I):
            return name
    return "other"


def _sections(lines: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    head, secs, cur = [], {}, None
    for l in lines:
        h = _heading(l)
        if h:
            cur = h
            secs.setdefault(cur, [])
        elif cur is None:
            head.append(l)
        else:
            secs[cur].append(l)
    return head, secs


def _split_top(s: str, seps: str = ",·;•") -> list[str]:
    """Split on separators that are not inside parentheses."""
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += ch == "("
        depth -= ch == ")" and depth > 0
        if ch in seps and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [x.strip(" .") for x in out if x.strip(" .")]


def _skill_items(chunk: str) -> list[str]:
    """One comma-separated entry -> verbatim sub-items. 'AWS (SageMaker · EC2)' -> AWS, SageMaker, EC2."""
    chunk = re.sub(r"https?://\S+|github\.com/\S+|www\.\S+", "", chunk).strip(" .|")
    if not chunk:
        return []
    m = re.match(r"([^()]+)\(([^)]*)\)\s*$", chunk)
    if m:
        return _skill_items(m.group(1)) + [x for p in _split_top(m.group(2), ",·;/") for x in _skill_items(p)]
    if "/" in chunk and chunk.lower() not in _NOSPLIT and " " not in chunk:
        return [p.strip() for p in chunk.split("/") if len(p.strip()) >= 2]
    if "/" in chunk and chunk.lower() not in _NOSPLIT and re.fullmatch(r"[\w.+#-]+(?: [\w.+#-]+)?/[\w.+#-]+(?: [\w.+#-]+)?", chunk):
        return [p.strip() for p in chunk.split("/")]
    return [chunk]


def _clean_company(c: str) -> str:
    c = re.sub(r"\s+(Remote|Hybrid|On-?site)\b.*$", "", c, flags=re.I)
    return c.strip(" ·|-–—,")


def _parse_experience(lines: list[str], today: date) -> list[dict]:
    out = []
    for l in lines:
        m = _RANGE.search(l)
        if not m or not _ROLE.search(l) or _DEGREE.search(l) or l.lstrip().startswith(("•", "-", "*")):
            continue
        head = l[: m.start()].strip(" ·|-–—,")
        if not head:
            head = l[m.end():].strip(" ·|-–—,")
        head = re.sub(r"\s*\|\s*$", "", head)
        parts = [p.strip() for p in re.split(r"\s[—–]\s|\s\|\s|,\s| at ", head) if p.strip()]
        role = parts[0] if parts else head
        company = _clean_company(parts[1]) if len(parts) > 1 else ""
        out.append({"role": role, "company": company, "months": _months(m, today), "evidence": l})
    return out


def parse_resume(text: str, today: date | None = None) -> dict:
    today = today or date.today()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    head, secs = _sections(lines)
    out: dict = {"skills": [], "experience": [], "flags": []}
    if lines and len(lines[0].split()) <= 5 and not re.search(r"[\d@|]", lines[0]):
        out["name"] = {"value": lines[0], "evidence": lines[0]}
    for l in head[:5]:                       # contact line(s) only: location is never guessed from college or company
        for seg in re.split(r"\s*[|·•]\s*", l):
            m = re.fullmatch(rf"([A-Z][a-zA-Z.]+(?: [A-Z][a-zA-Z.]+){{0,2}}),\s*(?:[A-Z][a-zA-Z ]+,\s*)?({_STATES})", seg.strip())
            if m and "location" not in out:
                out["location"] = {"value": seg.strip(), "evidence": seg.strip()}
    edu = secs.get("education") or lines
    for l in edu:
        m = _DEGREE.search(l)
        if m:
            deg = re.split(r"\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\s+20\d\d", m.group(0))[0].strip(" ,·-")
            out["degree"] = {"value": deg, "evidence": deg}
            yrs = re.search(r"(20\d\d)\s*\(expected\)", l) or (re.findall(r"\b20\d\d\b", l) and re.search(r"\b(20\d\d)\b(?!.*\b20\d\d\b)", l))
            if yrs:
                out["grad_year"] = {"value": int(yrs.group(1)), "evidence": yrs.group(0)}
            break
    for l in edu:
        ym = re.search(r"\b([1-4](?:st|nd|rd|th)|first|second|third|fourth|final)[- ]year\b", l, re.I)
        if ym:
            out["year_of_study"] = {"value": _YEAR_WORD[ym.group(1).lower()] if ym.group(1).lower() in _YEAR_WORD else int(ym.group(1)[0]), "evidence": ym.group(0)}
            break
    for l in edu:
        if re.search(r"institute|university|college|\bIIT\b|\bNIT\b|\bIIIT\b|\bBITS\b|school of", l, re.I) and not _ROLE.search(l) and "@" not in l:
            seg = re.split(r"\s[·|]\s|\s[—–]\s", l)[0].strip()
            out["institution"] = {"value": seg, "evidence": seg}
            break
    m = re.search(r"(?:CGPA|GPA)[:\s]*([0-9]+(?:\.[0-9]+)?)(?:\s*/\s*10)?", text)
    if m:
        out["cgpa"] = {"value": float(m.group(1)), "evidence": m.group(0)}
    out["experience"] = _parse_experience(secs.get("experience") or lines, today)

    seen: set[str] = set()

    def add(item: str, evidence: str | None = None) -> None:
        item = item.strip(" .,;")
        if not item or len(item) > 40 or re.fullmatch(r"[\d\W]+", item):
            return
        c = canon_skill(item)
        names = [c]
        if c == item and len(item.split()) >= 3:      # "Tokio async Rust" -> keep verbatim + the known skill inside it
            names = skills_in(item) or [item]
        for n in names:
            if n.lower() not in seen:
                seen.add(n.lower())
                out["skills"].append({"name": n, "evidence": evidence or item})

    for l in secs.get("skills", []):
        body = l.split(":", 1)[1] if re.match(r"[A-Za-z /&+-]{2,30}:", l) else l
        for chunk in _split_top(body):
            for it in _skill_items(chunk):
                add(it)
    for l in secs.get("education", []):
        m = re.match(r"(courses?|coursework|relevant courses)\s*:\s*(.+)", l, re.I)
        if m:
            for chunk in _split_top(m.group(2)):
                add(chunk)
    for l in secs.get("projects", []):
        if " | " in l and not l.startswith(("•", "-", "*")):
            tail = l.rsplit(" | ", 1)[1]
            for chunk in _split_top(tail, "·,"):
                for it in _skill_items(chunk):
                    add(it)
    for l in lines:                                   # anything the section parse missed: known skills anywhere in the text
        for k, r in VOCAB.items():
            mm = r.search(l)
            if mm and k.lower() not in seen:
                seen.add(k.lower())
                out["skills"].append({"name": k, "evidence": mm.group(0)})
    out["flags"] = near_miss(text)
    return out


# ---------------------------------------------------------------- chat
_STOP = set("what when where which with this that about does have from your will would there their they them then than into also just like know tell much many role job posting company".split())
_YEARS = re.compile(r"\bI\s+(?:\w+\s+)?have\s+\d+\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(.{1,50}?)(?:\s+experience|\s+exp\b|[.,;!?]|$)", re.I)
_CLAIM = re.compile(r"\bI\s+(?:(?:also|already|really|actually)\s+)?(?:know|have used|use|used|worked with|am (?:good|skilled|proficient) (?:at|in|with)|have (?:experience|worked) (?:in|with)|have \d+\+? years? (?:of )?(?:experience )?(?:in |with )?)\s*([A-Za-z0-9.+# ]{1,40})", re.I)


def _claims(q: str) -> list[dict]:
    out = []
    for m in _YEARS.finditer(q):
        for i in skills_in(m.group(1)) or [" ".join(m.group(1).split()[-2:])]:
            out.append({"item": i, "user_words": q.strip()[:160]})
    if out:
        return out
    for m in _CLAIM.finditer(q):
        phrase = re.split(r"\b(?:from|at|in|for|since|during)\b", m.group(1), maxsplit=1)[0].strip()
        sk = skills_in(phrase)
        items = sk or ([" ".join(phrase.split()[:3])] if phrase else [])
        out += [{"item": i, "user_words": q.strip()[:160]} for i in items]
    return out


def answer(job: dict, profile: dict, history: list[dict], question: str) -> dict:
    q = question.lower()
    claims = _claims(question)
    desc = job.get("description", "")
    if claims and not q.strip().endswith("?"):
        named = [c["item"] for c in claims]
        in_job = [n for n in named if n in skills_in(desc)]
        txt = f"Noted. {', '.join(named)} isn't on your resume, so your profile is unchanged. You can save it below, marked self-reported."
        if in_job:
            txt += f" This posting does mention {', '.join(in_job)}."
        return {"answer": txt, "quotes": [], "profile_claims": claims}
    if re.search(r"remote|on-?site|hybrid|office|wfh|work from|location|where", q):
        mode = job.get("work_mode", "unknown")
        if mode == "unknown":
            return {"answer": f"The posting doesn't say whether it's remote or on-site. Listed location: {job.get('location')}.", "quotes": [], "profile_claims": claims}
        quote = job.get("work_mode_quote")
        return {"answer": f"It's {mode}, based in {job.get('location')}.", "quotes": [quote] if quote else [], "profile_claims": claims}
    if re.search(r"stipend|salary|pay|ctc|compensation|money|lpa", q):
        if job.get("pay_text"):
            return {"answer": f"It pays {job['pay_text']}.", "quotes": [job["pay_quote"]] if job.get("pay_quote") else [], "profile_claims": claims}
        return {"answer": "The posting doesn't state pay. Ask the recruiter before you commit time to it.", "quotes": [], "profile_claims": claims}
    if re.search(r"still open|accepting|closed|status|live|expired|still hiring", q):
        return {"answer": f"{job.get('check_note', 'Not checked yet')}. It was posted {job.get('posted', 'on an unknown date')} ({job.get('age_days', '?')} days ago). Nothing here can promise it's unfilled; the source check is the best signal available.", "quotes": [], "profile_claims": claims}
    if re.search(r"missing|qualify|eligib|fit|gap|lack|requirement|chance", q):
        v = job.get("verdicts", [])
        fails = [r for r in v if r["verdict"] == "fails"]
        unk = [r for r in v if r["verdict"] == "unknown" and r["hard"]]
        parts = []
        if fails:
            parts.append("You don't meet: " + "; ".join(r["label"] for r in fails) + ".")
        if unk:
            parts.append("To check: " + "; ".join(r["label"] for r in unk) + ".")
        if job.get("missing_skills"):
            parts.append("Skills it names that aren't on your profile: " + ", ".join(job["missing_skills"]) + ".")
        if not parts:
            parts.append("You meet every requirement this posting states.")
        return {"answer": " ".join(parts), "quotes": [r["quote"] for r in (fails + unk)][:3], "profile_claims": claims}
    words = {w for w in re.findall(r"[a-z]{4,}", q) if w not in _STOP}
    best, score = None, 0
    for l in _lines(desc):
        s = len(words & set(re.findall(r"[a-z]{4,}", l.lower())))
        if s > score:
            best, score = l, s
    if best and score >= 1:
        return {"answer": "The posting says this about it:", "quotes": [best], "profile_claims": claims}
    return {"answer": "The posting doesn't say. You could ask the recruiter directly.", "quotes": [], "profile_claims": claims}


class OfflineReader:
    name = "offline-rules"

    def parse_resume(self, text: str) -> dict:
        return parse_resume(text)

    def extract_requirements(self, title: str, company: str, location: str, text: str) -> dict:
        reqs = extract_requirements(text)
        m = _SENIOR.search(title or "")
        if m and title in text and not any(r["kind"] == "experience" for r in reqs):
            # no years stated anywhere, but the title itself says the level: quote the title, say it is an inference
            reqs.insert(0, _req("experience", True, f"Senior-level role (title says “{m.group(0)}”)", title, min_years=3, inferred=True))
        if NO_POSTING_TEXT in text:
            reqs.append(_req("other", True, "The posting's own requirements weren't read: open the Apply link", NO_POSTING_TEXT))
        return {"reqs": reqs}

    def answer(self, job: dict, profile: dict, history: list[dict], question: str) -> dict:
        return answer(job, profile, history, question)
