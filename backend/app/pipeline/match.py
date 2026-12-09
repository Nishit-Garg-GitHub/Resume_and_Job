"""Eligibility: code decides, from typed requirement params and sourced profile facts.

verdict(req, profile) -> ("meets" | "fails" | "unknown", why)
label(verdicts)       -> "eligible" | "check" | "not_eligible"
"""
from __future__ import annotations

import re
from datetime import date

from ..llm.vocab import canon_skill


def degree_level(degree: str | None) -> str | None:
    d = (degree or "").lower()
    if re.search(r"ph\.?\s?d", d):
        return "phd"
    if re.search(r"m\.?\s?tech|m\.?\s?sc|\bms\b|master|mca|m\.?\s?e\b", d):
        return "masters"
    if re.search(r"b\.?\s?e\b|b\.?\s?tech|btech|b\.?\s?sc|bca|bachelor", d):
        return "bachelors"
    return None


def _cs(degree: str | None) -> bool:
    return bool(re.search(r"computer|\bcs\b|cse|information technology|\bit\b|software", (degree or "").lower()))


def verdict(req: dict, p: dict, today: date | None = None) -> tuple[str, str]:
    today = today or date.today()
    k, prm = req["kind"], req.get("params", {})
    gy = p.get("grad_year")
    still_studying = gy is not None and gy >= today.year
    if k == "degree":
        lvl = degree_level(p.get("degree"))
        if lvl is None:
            return "unknown", "Your degree isn't on your profile."
        want = prm.get("level")
        if want == "phd":
            return ("meets", "You're doing a PhD.") if lvl == "phd" else ("fails", f"You're doing a {p.get('degree')}, not a PhD.")
        if prm.get("student"):
            if lvl in ("bachelors", "masters") and (still_studying or gy is None):
                return "meets", f"{p.get('degree')}, in progress."
            return "meets", f"{p.get('degree')}, completed {gy}."
        if prm.get("completed") or want == "bachelors":
            if still_studying:
                return "unknown", f"You finish your degree in {gy}; check whether they'll wait."
            return "meets", f"{p.get('degree')}."
        return "unknown", "The posting's degree rule isn't clear."
    if k == "college":
        inst = p.get("institution") or ""
        if not inst:
            return "unknown", "Your college isn't on your profile."
        if prm.get("allowed"):
            names = {"IIT": r"\bIIT\b|Indian Institute of Technology", "NIT": r"\bNIT\b|National Institute of Technology", "IIIT": r"\bIIIT\b|Indian Institute of Information Technology"}
            ok = any(re.search(names.get(a, re.escape(a)), inst, re.I) for a in prm["allowed"])
            return ("meets", f"{inst} is on their list.") if ok else ("fails", f"{inst} isn't an {' / '.join(prm['allowed'])}.")
        if prm.get("tier"):
            if re.search(r"\bIIT\b|Indian Institute of Technology|\bBITS\b|Birla Institute", inst, re.I):
                return "meets", f"{inst} is usually counted as Tier 1."
            return "unknown", "The posting doesn't say which colleges count as Tier 1."
    if k == "study_year":
        yr = p.get("year_of_study")
        if yr is None:
            return "unknown", "Your year of study isn't on your profile."
        want = prm.get("year")
        return ("meets", f"You're in year {yr}.") if yr == want else ("fails", f"You're in year {yr}; they want year {want}.")
    if k == "grad_year":
        if gy is None:
            return "unknown", "Your graduation year isn't on your profile."
        return ("meets", f"You graduate in {gy}.") if gy in prm.get("years", []) else ("fails", f"You graduate in {gy}; they want {', '.join(map(str, prm.get('years', [])))}.")
    if k == "branch":
        allowed = prm.get("allowed", [])
        if _cs(p.get("degree")) and any(a in ("cs", "it", "circuital") for a in allowed):
            return "meets", "Computer Science counts." if "circuital" not in allowed else "Computer Science counts as a circuital branch."
        return "unknown", "Check whether your branch counts."
    if k == "cgpa":
        c = p.get("cgpa")
        if c is None:
            return "unknown", "Your CGPA isn't on your profile."
        return ("meets", f"Your CGPA is {c}.") if c >= prm.get("min", 0) else ("fails", f"Your CGPA is {c}; they want {prm.get('min')}+.")
    if k == "experience":
        exp = p.get("experience", [])
        total = sum(int(e.get("months") or 0) for e in exp)
        industry = sum(int(e.get("months") or 0) for e in exp if not re.search(r"intern|trainee", e.get("role") or "", re.I))
        need = prm.get("min_years", 0)
        if need <= 0:
            return "meets", "No prior experience needed."
        if industry >= need * 12:
            return "meets", f"You have {industry} months of non-internship experience."
        if total >= need * 12:
            return "unknown", f"All {total} months on your profile are internships; they ask for {need}+ years. Check whether internships count."
        if prm.get("inferred"):
            return "fails", f"The title says Senior/Lead-level and no years are stated; roles like this normally want {need}+ years. You have {total} months (internships included)."
        return "fails", f"You have {total} months of experience (internships included); they want {need}+ years."
    if k == "internship":
        n = sum(1 for e in p.get("experience", []) if "intern" in (e.get("role") or "").lower())
        need = prm.get("min_count", 1)
        return ("meets", f"{n} internship{'s' if n != 1 else ''} on your profile.") if n >= need else ("fails", f"They want {need}; your profile shows {n}.")
    if k == "location":
        mine = (p.get("location") or "").lower()
        city = prm.get("city", "")
        here = city and (city in mine or (city == "bengaluru" and "bangalore" in mine))
        if prm.get("remote_ok"):
            return "meets", "Remote is allowed."
        if here:
            return "meets", f"You're in {p.get('location')}."
        return "unknown", f"You'd need to be in {city.title()}." if city else "Check the location."
    if k == "availability":
        if prm.get("duration_months"):
            return "unknown", f"Confirm you can commit {prm['duration_months']} months."
        if still_studying:
            return "unknown", "You're still studying; confirm your college allows this timing."
        return "meets", "You've finished studying."
    if k == "skill":
        name = canon_skill(prm.get("name") or req.get("label", ""))
        for s in p.get("skills", []):
            if canon_skill(s["name"]).lower() == name.lower():
                src = s.get("source")
                return "meets", "On your resume." if src == "resume" else ("Added by you." if src == "user" else "Self-reported, not on your resume.")
        return "fails", f"{name} isn't on your profile."
    return "unknown", "Not checked automatically."


def label(verdicts: list[dict]) -> str:
    hard = [v for v in verdicts if v["hard"]]
    if any(v["verdict"] == "fails" for v in hard):
        return "not_eligible"
    if any(v["verdict"] == "unknown" for v in hard):
        return "check"
    return "eligible"


def summary(verdicts: list[dict]) -> str:
    hard = [v for v in verdicts if v["hard"]]
    fails = [v["label"] for v in hard if v["verdict"] == "fails"]
    unk = [v["label"] for v in hard if v["verdict"] == "unknown"]
    if fails:
        return "Doesn't meet: " + "; ".join(fails) + "."
    if unk:
        return f"Meets {len(hard) - len(unk)} of {len(hard)} stated requirements. To check: " + "; ".join(unk) + "."
    if len(hard) == 1:
        return "Meets the one stated requirement."
    if hard:
        return f"Meets all {len(hard)} stated requirements."
    return "The posting states no hard requirements."
