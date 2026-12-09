"""Hiring Potential: "how likely is this application to turn into an interview and a hire?", not "how well does the resume match?".

MVP of a weighted scoring model (stage 1 of 4). Rules first, then a score:
  * hard eligibility is decided elsewhere (match.label). A job you're ruled out of gets no score at all;
  * each factor below returns a 0..1 value WITH the evidence it used, or None when no source has the data;
  * unknown factors count as average (0.5), never guessed either way, so thin evidence pulls a score toward 50.
    The score always says how much of the total weight is actually known;
  * it is a score, not a probability. There are no hiring outcomes to calibrate against yet; when there are
    (see Outcome / record_outcome), these weights are what a model learns to replace.
Nothing here reads, stores or infers protected characteristics (gender, age, religion, caste, disability, marital status).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Initial weights from the proposal. To be learned from outcomes later (stage 3).
WEIGHTS: dict[str, float] = {
    "technical": 0.25, "experience": 0.15, "freshness": 0.15, "competition": 0.10, "employer": 0.10,
    "education": 0.10, "availability": 0.05, "compensation": 0.05, "location": 0.05,
}
LABELS = {
    "technical": "Technical fit", "experience": "Experience", "freshness": "Freshness", "competition": "Competition",
    "employer": "Employer hiring pattern", "education": "Education", "availability": "Availability",
    "compensation": "Pay", "location": "Location",
}
EDU_KINDS = {"degree", "branch", "college", "grad_year", "study_year", "cgpa"}
PRIOR = 0.5  # what an unknown factor counts as
MIN_OUTCOMES = 5  # below this, an employer's outcomes on this platform are not a pattern


@dataclass
class Factor:
    key: str
    value: float | None  # 0..1, None = unknown
    why: str

    def out(self) -> dict:
        return {"key": self.key, "label": LABELS[self.key], "weight": WEIGHTS[self.key],
                "value": None if self.value is None else round(self.value, 2), "why": self.why}


def _v(verdict: str) -> float:
    return {"meets": 1.0, "unknown": 0.5, "fails": 0.0}[verdict]


def technical(job: dict) -> Factor:
    if job.get("relevance") is not None:
        return Factor("technical", job["relevance"], "Weighted resume evidence against the posting's duties and requirements. Demonstrated skills carry more weight than related tools.")
    js, got = job["skills"], job["matched_skills"]
    if not js:
        return Factor("technical", None, "The posting names no skills we can check.")
    miss = job["missing_skills"]
    return Factor("technical", len(got) / len(js), f"You show {len(got)} of the {len(js)} skills it names" + (f"; missing {', '.join(miss[:4])}." if miss else "."))


def experience(job: dict, p: dict) -> Factor:
    v = next((x for x in job["verdicts"] if x["kind"] == "experience"), None)
    months = sum(int(e.get("months") or 0) for e in p.get("experience", []))
    if v:
        return Factor("experience", _v(v["verdict"]), v["why"])
    if job["job_type"] == "internship":
        return Factor("experience", 1.0 if months else 0.7, f"Internship, no experience asked; you have {months} months." if months else "Internship, no experience asked.")
    return Factor("experience", 0.7, f"No years stated; you have {months} months.")


def freshness(job: dict) -> Factor:
    if job["status"] == "closed":
        return Factor("freshness", 0.0, "Closed at the source.")
    age = job["age_days"]
    if age is None:
        return Factor("freshness", None, "No posting date in any source.")
    v = 1.0 if age <= 7 else 0.8 if age <= 14 else 0.6 if age <= 30 else 0.35 if age <= 60 else 0.15
    note = (job.get("check_note") or "")
    live = job["status"] == "open" and note.startswith(("Confirmed on the employer's", "In the "))
    if live:
        v = min(1.0, v + 0.1)
    checked = (job.get("last_checked_at") or "")[:10]
    return Factor("freshness", v, f"Posted {age} day{'s' if age != 1 else ''} ago" + (f". Confirmed on the employer's job board on {checked}." if live and checked else "."))


def competition(job: dict) -> Factor:
    return Factor("competition", None, "No source gives applicant counts or the number of openings.")


def employer(job: dict, stats: dict | None) -> Factor:
    s = (stats or {}).get(job["company_norm"]) if stats else None
    n = (s or {}).get("applied", 0)
    if n < MIN_OUTCOMES:
        return Factor("employer", None, f"{n} recorded application outcome{'s' if n != 1 else ''} at {job['company']} on this platform; a pattern needs {MIN_OUTCOMES}.")
    rate = s["interview"] / n
    return Factor("employer", min(1.0, rate * 2), f"{s['interview']} of {n} applications recorded here reached an interview.")


def education(job: dict) -> Factor:
    vs = [x for x in job["verdicts"] if x["kind"] in EDU_KINDS]
    if not vs:
        return Factor("education", None, "The posting states no education rule.")
    met = sum(1 for x in vs if x["verdict"] == "meets")
    return Factor("education", sum(_v(x["verdict"]) for x in vs) / len(vs), f"Meets {met} of {len(vs)} education rule{'s' if len(vs) != 1 else ''}.")


def availability(job: dict, p: dict, year: int) -> Factor:
    v = next((x for x in job["verdicts"] if x["kind"] == "availability"), None)
    if v:
        return Factor("availability", _v(v["verdict"]), v["why"])
    gy = p.get("grad_year")
    if gy is None:
        return Factor("availability", None, "Your graduation year isn't on your profile.")
    gy = int(gy)
    if job["job_type"] == "internship":
        return Factor("availability", 1.0 if gy >= year else 0.6, "Internship while you're still studying." if gy >= year else f"Internship, but you graduated in {gy}.")
    if gy > year:
        return Factor("availability", 0.2, f"Full-time role; you graduate in {gy}, so you likely can't join now.")
    if gy == year:
        return Factor("availability", 0.6, f"Full-time role; you graduate this year ({gy}). Check the joining date.")
    return Factor("availability", 1.0, f"Graduated {gy}; free to join.")


def compensation(job: dict, min_pay: int) -> Factor:
    if not job.get("pay_text"):
        return Factor("compensation", None, "Pay isn't stated.")
    hi = job.get("pay_max_month")
    if hi is None:
        return Factor("compensation", None, f"Pay stated as {job['pay_text']}.")
    return Factor("compensation", 1.0 if hi >= min_pay else 0.0, f"{job['pay_text']} against your ₹{min_pay:,}/month minimum.")


def location(job: dict, p: dict, modes: list[str]) -> Factor:
    mode, city = job["work_mode"], (job.get("city") or "").lower()
    mine = (p.get("location") or "").lower()
    if mode == "remote":
        return Factor("location", 1.0 if "remote" in modes else 0.3, "Remote." + ("" if "remote" in modes else " You haven't said you accept remote."))
    if city and mine and (city in mine or mine.split(",")[0].strip() in city):
        return Factor("location", 1.0, f"In {job['location']}, where you are.")
    if city and city not in ("", "unknown"):
        return Factor("location", 0.6, f"{mode.replace('onsite', 'on-site').capitalize() if mode != 'unknown' else 'Work mode not stated'} in {job['location']}; you'd need to relocate" + (f" from {p['location']}." if p.get("location") else "."))
    return Factor("location", None, "Location isn't clear.")


def score(job: dict, p: dict, min_pay: int, modes: list[str], year: int, stats: dict | None = None) -> dict:
    """job: the judged pick dict (labels, verdicts, skills...). Returns the score block the API and UI show."""
    if job["label"] == "not_eligible":
        return {"score": None, "coverage": 0.0, "confidence": "none", "factors": [], "note": "Ruled out by a stated requirement, so no score."}
    fs = [technical(job), experience(job, p), freshness(job), competition(job), employer(job, stats),
          education(job), availability(job, p, year), compensation(job, min_pay), location(job, p, modes)]
    known = [f for f in fs if f.value is not None]
    w = sum(WEIGHTS[f.key] for f in known)
    # unknown factors count as average (0.5) instead of being dropped: thin evidence can't produce an extreme score
    val = round(100 * (sum(WEIGHTS[f.key] * f.value for f in known) + PRIOR * (1 - w))) if w else None
    if job["label"] == "check" and val is not None:
        val = round(val * 0.85)  # an unchecked hard requirement is a real risk to the interview, not a detail
    conf = "good" if w >= 0.7 else "partial" if w >= 0.5 else "thin"
    return {"score": val, "coverage": round(w, 2), "confidence": conf, "factors": [f.out() for f in fs],
            "note": ("One or more requirements still need checking, so the score is reduced by 15%. " if job["label"] == "check" else "")
            + f"A score, not a probability: {round(w * 100)}% of the weighted factors are known; the rest count as average."}


def company_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())
