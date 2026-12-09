"""Resume claims are kept separate from employer qualifications."""
from __future__ import annotations

import re

from . import kb
from .jd import YEARS
from .model import JobDescription, Resume

SEEKING = re.compile(r"\b(?:seeking|looking for|open to|interested in|aspiring)\b", re.I)
PRACTICAL = {"language", "framework", "database", "tool", "cloud", "ml"}


def candidate_summary(resume: Resume, jd: JobDescription, general: bool, evidence: list[dict]) -> tuple[str, str, str]:
    if general:
        return resume.headline, resume.summary, "Original summary retained for general optimization."
    relevant = [ev for ev in evidence if ev["requirement_ids"]]
    shown = {skill for ev in relevant for skill in ev["technologies"]}
    top = [keyword.surface for keyword in jd.keywords if keyword.name in shown and keyword.category in PRACTICAL][:4]
    headline = " · ".join(top[:3]) if top else resume.headline
    # Preserve stated tenure and other factual summary sentences, including degree status.
    sentences = re.split(r"(?<=[.!?])\s+", resume.summary.strip()) if resume.summary else []
    facts = []
    for sentence in sentences:
        seeking = SEEKING.search(sentence)
        if seeking:
            sentence = sentence[:seeking.start()].rstrip(" ,;–-")
        if len(sentence.split()) >= 3:
            facts.append(sentence.rstrip(".") + ".")
    if relevant:
        ev = max(relevant, key=lambda item: (len(item["requirement_ids"]), bool(item["metrics"]), item["section"] == "experience"))
        # A verbatim extract conveys the scope and any metric without introducing a new claim.
        if len(ev["text"].split()) <= 35 and not any(ev["text"][:25].lower() in fact.lower() for fact in facts):
            facts.append(ev["text"].rstrip(".") + ".")
    if not facts and top:
        facts.append(f"Project and experience evidence includes {', '.join(top)}.")
    return headline, " ".join(facts), "Prioritized demonstrated work relevant to the target responsibilities."


def assessments(resume: Resume, jd: JobDescription, confirmed: set[str], evidence: list[dict]) -> list[dict]:
    shown = {skill for ev in evidence for skill in kb.find(ev["text"])}
    listed = set(kb.find(" ".join(" ".join(items) for items in resume.skills.values())))
    evidence_lines = [sentence for sentence in re.split(r"\n|(?<=[.!?])\s+", resume.raw_text) if sentence.strip()]
    experience_lines = [(line, YEARS.search(line), set(kb.find(line))) for line in evidence_lines if YEARS.search(line)]
    out = []
    for req in jd.requirements:
        reason = ""
        state = "informational"
        if req.kind in {"experience", "technology_experience"} and req.min_years is not None:
            tools = set(req.skills)
            # A date range on a role is not evidence that every tool was used for that entire range.
            applicable = [(line, float(years[1])) for line, years, skills in experience_lines if years and tools <= skills
                          and re.search(r"\b(?:experience|worked|working|production|used|using)\b", line, re.I)]
            if applicable:
                line, years = max(applicable, key=lambda item: item[1])
                state = "met" if years >= req.min_years else "shortfall"
                reason = f"Original resume: {line}"
            else:
                state = "unresolved"
                documented = next((line for line, _, _ in experience_lines if re.search(r"\b(?:experience|production)\b", line, re.I)), "")
                reason = "The resume does not document this duration" + (" for each named technology." if tools else ".")
                if documented:
                    reason += f" Separately stated in the resume: {documented}"
        elif req.kind == "education":
            degree = " ".join(" ".join(entry.header) for entry in resume.education)
            tied = bool(re.search(r"\b(?:pursuing|ongoing|expected|present|candidate)\b", degree, re.I))
            types = [(r"\b(?:bachelor|b\.?\s*(?:tech|sc|e\b))", "bachelor"), (r"\b(?:master|m\.?\s*(?:tech|sc|e\b))", "master"), (r"\bph\.?\s*d\b", "doctoral")]
            needed = {label for pattern, label in types if re.search(pattern, req.evidence, re.I)}
            actual = {label for pattern, label in types if re.search(pattern, degree, re.I)}
            state = "unresolved"
            if needed & actual and not tied and re.search(r"\b(?:completed|graduated|awarded|conferred)\b", degree, re.I):
                state = "met"
            reason = f"Original education: {degree}" if degree else "No education evidence was found."
        elif req.kind == "skill" and req.skills:
            tools = set(req.skills)
            present = tools & shown
            relevant_listed = (tools & listed) - shown
            reported = (tools & confirmed) - shown - listed
            state = "demonstrated" if tools <= shown else "listed" if tools <= shown | listed | confirmed else "unresolved"
            notes = []
            if present:
                notes.append("Demonstrated: " + ", ".join(sorted(present)))
            if relevant_listed:
                notes.append("Listed by the candidate: " + ", ".join(sorted(relevant_listed)))
            if reported:
                notes.append("Self-reported: " + ", ".join(sorted(reported)))
            if missing := tools - (shown | listed | confirmed):
                notes.append("No direct evidence: " + ", ".join(sorted(missing)))
            reason = ". ".join(notes)
        elif req.kind in {"responsibility", "practice"}:
            mapped = [ev["id"] for ev in evidence if req.id in ev["requirement_ids"]]
            state = "related_evidence" if mapped else "unresolved"
            reason = "Related original bullets: " + ", ".join(mapped) if mapped else "No original bullet was mapped to this duty."
        elif req.priority in {"mandatory", "preferred"}:
            state, reason = "unresolved", "Review this qualification against the original resume."
        out.append({"id": req.id, "kind": req.kind, "priority": req.priority, "evidence": req.evidence,
                    "skills": list(req.skills), "min_years": req.min_years, "status": state, "reason": reason})
    return out
