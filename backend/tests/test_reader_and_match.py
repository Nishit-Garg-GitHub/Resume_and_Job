from datetime import date

from app.llm.grounding import grounded, keep_grounded
from app.llm.offline import extract_requirements, parse_resume
from app.pipeline import match

TODAY = date(2026, 12, 6)
PROFILE = {"degree": "B.E. Computer Science", "institution": "Deccan Institute of Technology, Pune", "grad_year": 2027, "cgpa": 8.4,
           "location": "Bengaluru, Karnataka", "experience": [{"role": "Backend Engineering Intern", "months": 3}, {"role": "Full Stack Intern", "months": 3}],
           "skills": [{"name": "Python", "source": "resume"}, {"name": "AWS", "source": "self_reported"}]}


def v(kind, **params):
    return match.verdict({"kind": kind, "params": params, "label": kind}, PROFILE, TODAY)[0]


def test_grounding_normalises_whitespace_and_quotes():
    assert grounded("Bachelor’s or Master’s", "Currently pursuing a Bachelor's  or\nMaster's degree")
    assert not grounded("Senior Product Manager at USTRANS WORLD LOGISTICS", "Backend intern at Kirana Ledger")
    kept, dropped = keep_grounded([{"quote": "CGPA 8 and above"}, {"quote": "made up"}], "Minimum: CGPA 8 and above")
    assert len(kept) == 1 and dropped == 1


def test_extracts_typed_requirements_with_line_quotes():
    text = "Eligibility\nFinal year (graduating 2027) B.Tech/B.E. students\nFrom IIT / NIT / IIIT only\nCGPA 8 and above\n• Strong fundamentals in Python and object-oriented programming"
    reqs = extract_requirements(text)
    kinds = {r["kind"]: r for r in reqs}
    assert kinds["college"]["params"]["allowed"] == ["IIT", "NIT", "IIIT"]
    assert kinds["grad_year"]["params"]["years"] == [2027]
    assert kinds["cgpa"]["params"]["min"] == 8.0
    assert kinds["skill"]["params"]["name"] == "Python" and kinds["skill"]["hard"] is False
    assert all(grounded(r["quote"], text) for r in reqs)


def test_weeks_are_not_years_of_experience():
    assert not [r for r in extract_requirements("Join us for a 12+ week paid internship") if r["kind"] == "experience"]


def test_resume_parse_keeps_every_skill_and_counts_months():
    with open("app/data/sample_resume.txt", encoding="utf-8") as resume:
        text = resume.read()
    p = parse_resume(text, TODAY)
    assert p["location"]["value"] == "Bengaluru, Karnataka"
    assert p["grad_year"]["value"] == 2027 and p["cgpa"]["value"] == 8.4
    assert [e["months"] for e in p["experience"]] == [3, 3]
    assert len(p["skills"]) >= 20
    for k in ("name", "location", "degree", "institution", "cgpa"):
        assert grounded(p[k]["evidence"], text), k
    assert all(grounded(s["evidence"], text, 1) for s in p["skills"])


def test_resume_without_location_gets_none_not_a_guess():
    p = parse_resume("Priya Nair\npriya@example.com\nEDUCATION\nBITS Pilani\nB.E. Computer Science, 2023 – 2027", TODAY)
    assert "location" not in p   # never inferred from the college


def test_verdicts():
    assert v("degree", level="phd", student=True) == "fails"
    assert v("degree", level="bachelors_or_masters", student=True) == "meets"
    assert v("degree", level="bachelors", completed=True) == "unknown"
    assert v("college", allowed=["IIT", "NIT", "IIIT"]) == "fails"
    assert v("college", tier=1) == "unknown"
    assert v("cgpa", min=8) == "meets" and v("cgpa", min=9) == "fails"
    assert v("grad_year", years=[2027]) == "meets" and v("grad_year", years=[2025]) == "fails"
    assert v("experience", min_years=0) == "meets" and v("experience", min_years=2) == "fails"
    assert v("internship", min_count=1) == "meets"
    assert v("location", city="bengaluru", onsite=True) == "meets" and v("location", city="pune", onsite=True) == "unknown"
    assert v("availability", immediate=True) == "unknown"
    assert v("skill", name="python") == "meets" and v("skill", name="Kotlin") == "fails"


def test_self_reported_skill_is_labelled():
    verdict, why = match.verdict({"kind": "skill", "params": {"name": "AWS"}}, PROFILE, TODAY)
    assert verdict == "meets" and "Self-reported" in why


def test_label_rules():
    assert match.label([{"hard": True, "verdict": "fails"}, {"hard": True, "verdict": "meets"}]) == "not_eligible"
    assert match.label([{"hard": True, "verdict": "unknown"}]) == "check"
    assert match.label([{"hard": False, "verdict": "fails"}, {"hard": True, "verdict": "meets"}]) == "eligible"
