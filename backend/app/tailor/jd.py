"""Job description -> weighted keywords, using the JD's own spelling of each term."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from .kb import BY_NAME, find, outermost
from .model import JobDescription, JobRequirement, Keyword

REQUIRED = re.compile(r"required|requirements|must[- ]have|minimum qualifications|qualifications|what it takes|eligibility|what you('ll)? need|you have|who you are|you're a great fit|skills required|key skills|basic qualifications", re.I)
PREFERRED = re.compile(r"good to have|preferred|nice to have|bonus|plus|desirable|preferred qualifications|added advantage", re.I)
RESP = re.compile(r"responsibilit|what you('ll)? do|the role|role overview|about the (role|job|internship)|key responsibilities|day to day", re.I)
SOFT = {"Problem solving", "Communication", "Debugging", "Agile", "Code reviews", "Version control", "Deployment"}
BOILERPLATE = re.compile(r"equal (?:employment|opportunity)|reasonable accommodation|protected characteristic|diversity and inclusion|inclusive culture|recruitment fraud|background check", re.I)
BOILERPLATE_HEADING = re.compile(r"^(?:about (?:us|the company)|our (?:culture|values|benefits)|equal opportunity.*|why join us|life at .+|benefits)\s*:?$", re.I)
YEARS = re.compile(r"(?:at least |minimum(?: of)? )?(\d+(?:\.\d+)?)\s*(?:\+|or more|[-–]\s*\d+)?\s*(?:years?|yrs?)(?:\s+or more)?", re.I)
FAMILIES = {
    "ai_ml": r"\b(?:ai|ml|llm|rag|machine learning|artificial intelligence|computer vision|applied scientist|nlp)\b",
    "data_science": r"\b(?:data scien\w*|data analy\w*|decision scien\w*|statistician)\b",
    "product": r"\b(?:product (?:manag\w*|owner|analyst|operations|intern)|associate product)\b",
    "backend": r"\b(?:back[ -]?end|server[ -]side|api engineer)\b",
    "frontend": r"\b(?:front[ -]?end|ui engineer|web interface)\b",
    "full_stack": r"\bfull[ -]?stack\b",
    "software": r"\b(?:software|developer|programmer|sde)\b",
}
PRACTICES = {
    "UI/UX implementation": r"\b(?:figma|ui\s*/\s*ux|mockups?|wireframes?|responsive (?:design|interfaces?)|design systems?)\b",
    "Reusable components": r"\b(?:reus(?:able|e) (?:ui |frontend )?components?|component libraries|shared components)\b",
    "Application performance": r"\b(?:performance|cach(?:e|ing)|latency|load times?|reduc\w+ api (?:calls|requests)|lazy load\w*)\b",
    "Engineering collaboration": r"\b(?:cross[ -]functional|stakeholders?|collaborat\w+|code reviews?)\b",
    "Testing and debugging": r"\b(?:testing|tests?|debug\w+|jest|pytest|cypress|playwright)\b",
    "Version control": r"\b(?:git|version control|branching|pull requests?)\b",
    "CI/CD": r"\b(?:ci/cd|github actions|continuous integration|continuous delivery)\b",
    "Data access": r"\b(?:rest(?:ful)? apis?|postgresql|mysql|sql|nosql|mongodb|database\w*)\b",
}


def practices(text: str) -> set[str]:
    return {name for name, pattern in PRACTICES.items() if re.search(pattern, text, re.I)}


def job_family(title: str) -> str:
    return next((name for name, pattern in FAMILIES.items() if re.search(pattern, title, re.I)), "")


def _section(line: str, current: str) -> str:
    s = line.strip()
    if len(s) <= 60 and not s.endswith("."):
        if BOILERPLATE_HEADING.fullmatch(s):
            return "boilerplate"
        if PREFERRED.search(s):
            return "preferred"
        if REQUIRED.search(s):
            return "required"
        if RESP.search(s):
            return "resp"
    return current


def _classified(lines: list[str]):
    section = "other"
    for line in lines:
        heading = line.rstrip(":").strip().lower()
        if BOILERPLATE_HEADING.fullmatch(line) or heading in {
            "responsibilities", "key responsibilities", "core responsibilities", "what you'll do", "what you will do",
            "role overview", "job responsibilities", "requirements", "required", "qualifications", "mandatory qualifications",
            "required qualifications", "minimum qualifications", "basic qualifications", "what you'll need", "skills required",
            "required skills", "key skills", "eligibility", "what you need", "what you have", "who you are",
            "preferred qualifications", "preferred", "nice to have", "good to have",
        } or (line.endswith(":") and len(line.split()) <= 8 and _section(line, "other") != "other"):
            section = "required" if heading in {"mandatory qualifications", "what you need"} else _section(line, section)
            continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line):
            if section == "boilerplate" or BOILERPLATE.search(sentence):
                continue
            priority = section
            if re.search(r"\b(?:preferred|nice to have|a plus|desirable)\b", sentence, re.I):
                priority = "preferred"
            elif priority != "preferred" and (YEARS.search(sentence) or re.search(r"\b(?:must|required|minimum)\b", sentence, re.I)):
                priority = "required"
            yield sentence, priority


def _requirement(line: str, section: str, position: int, skills: tuple[str, ...]) -> JobRequirement | None:
    years = YEARS.search(line)
    if years:
        technologies = tuple(name for name in skills if BY_NAME[name.lower()].category in {"framework", "tool", "database", "language", "cloud", "ml"})
        skills = technologies
        kind = "technology_experience" if technologies else "experience"
    elif re.search(r"\b(?:bachelor|master's|degree|ph\.?d|diploma|graduate)\b", line, re.I):
        kind = "education"
    elif re.search(r"\b(?:salary|compensation|stipend|pay range|lpa|per annum)\b|[$₹]\s*\d", line, re.I):
        kind = "compensation"
    elif re.search(r"^\s*(?:location|workplace|work mode)\s*:|\b(?:onsite|on-site|hybrid|remote position|based in)\b", line, re.I):
        kind = "workplace"
    elif section == "resp":
        kind = "responsibility"
    elif skills:
        kind = "practice" if practices(line) and section == "other" else "skill"
    elif section in {"required", "preferred"}:
        kind = "domain"
    else:
        return None
    priority = {"required": "mandatory", "preferred": "preferred", "resp": "responsibility"}.get(section, "stated")
    return JobRequirement(f"jd_{position}", kind, priority, line, skills, float(years[1]) if years else None)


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
    m = re.match(r"^([A-Z][\w/&()+,\- ]{2,70}?) at ([A-Z][\w&.\- ]{1,80}?)(?:[.,:;]\s|$)", first) if not title else None
    if m:  # a pasted paragraph that opens "Full Stack Engineer Intern at Acme. ..."
        title, company = m.group(1).strip(), company or m.group(2).strip()
    title = title or (first if first and len(first) <= 100 and len(first.split()) <= 14 and not re.search(r"[.;:!?]\s|[.;]$", first) else "the role")
    weight: dict[str, float] = defaultdict(float)
    req: dict[str, bool] = defaultdict(bool)
    surfaces: dict[str, Counter] = defaultdict(Counter)
    count: Counter = Counter()
    first_line: dict[str, str] = {}
    requirements = []
    for index, (l, sec) in enumerate(_classified(lines), 1):
        matches = outermost(find(l))
        record = _requirement(l, sec, index, tuple(matches))
        if record is not None and not (l == first and m and l == m.group(0)):
            requirements.append(record)
        for name, ms in matches.items():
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
    seniority = re.search(r"\b(intern(?:ship)?|junior|entry[ -]level|associate|mid[ -]level|senior|staff|principal|lead|manager|director)\b", title, re.I)
    return JobDescription(title, company, text, kws, requirements, job_family(title), seniority[0].lower() if seniority else "")
