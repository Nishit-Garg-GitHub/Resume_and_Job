"""One test per failure seen in Elip on 6 Dec 2026 (see docs/ELIP_LIVE_TEARDOWN.md).

Postings here are written for the tests, not copied from Elip or the employers.
"""
from datetime import date
from pathlib import Path

from app.llm.grounding import grounded
from app.llm.offline import extract_requirements, parse_resume
from app.llm.vocab import near_miss, satisfied
from app.pipeline import match
from app.pipeline.canonicalize import canonical_key
from app.pipeline.screen import job_type

TODAY = date(2026, 12, 6)
RESUME = (Path(__file__).parent / "fixtures" / "resume_systems.txt").read_text(encoding="utf-8")


def names(p):
    return {s["name"] for s in p["skills"]}


def test_header_location_is_the_contact_line_not_a_guess():
    p = parse_resume(RESUME, TODAY)
    assert p["name"]["value"] == "Riya Sen"
    assert p["location"]["value"] == "Pilani, India"          # Elip showed a different city
    assert p["institution"]["value"] == "BITS Pilani"          # not the email domain in the header
    assert p["year_of_study"]["value"] == 4 and p["grad_year"]["value"] == 2027


def test_company_name_is_what_the_resume_says():
    p = parse_resume(RESUME, TODAY)
    roles = {(e["role"], e["company"]) for e in p["experience"]}
    assert ("AI & Full-Stack Engineer Intern", "Fabrikam Systems (US-Based)") in roles   # Elip invented a legal name
    assert ("Machine Learning Intern", "Northwind Labs") in roles
    assert [e["months"] for e in p["experience"]] == [10, 3]


def test_every_skill_in_the_skills_and_project_lines_is_kept():
    n = names(parse_resume(RESUME, TODAY))
    for want in ["Python", "Rust", "C++", "TypeScript", "SQL", "Bash", "PyTorch", "OpenCV", "ONNX", "TensorRT", "Redis", "Kafka", "Prometheus",
                 "Grafana", "React", "Next.js", "FastAPI", "PostgreSQL", "Docker", "Kubernetes", "AWS", "SageMaker", "EC2", "S3",
                 "GitHub Actions", "CI/CD", "Prophet", "LightGBM", "Isolation Forest", "eBPF", "Aya", "Scikit-learn", "Machine Learning",
                 "Deep Learning", "Computer Vision"]:
        assert want in n, want
    assert len(n) >= 40            # Elip kept about 10 of this kind of list


def test_nothing_is_invented():
    text = RESUME.lower()
    p = parse_resume(RESUME, TODAY)
    assert "bio" not in p and "headline" not in p
    for k in ("name", "location", "degree", "institution", "year_of_study"):
        assert grounded(p[k]["evidence"], RESUME), k
    assert all(grounded(s["evidence"], RESUME, 1) for s in p["skills"])
    assert "blockchain" not in text and not any("blockchain" in s["name"].lower() for s in p["skills"])


def test_typos_are_reported_not_rewritten():
    p = parse_resume(RESUME, TODAY)
    assert any("QLoFA" in f["issue"] and "QLoRA" in f["issue"] for f in p["flags"])
    assert not near_miss("PyTorch, Kubernetes, Scikit-learn.")     # correct spellings, even with trailing punctuation


def test_umbrella_terms_are_met_by_concrete_skills():
    mine = {"pytorch", "aws"}
    assert satisfied("AI / ML frameworks", mine)           # a posting that wants "ML frameworks" accepts PyTorch
    assert satisfied("Cloud technologies", mine)
    assert not satisfied("LLM frameworks", mine)


def test_internship_months_are_not_industry_experience():
    profile = {"experience": [{"role": "ML Intern", "months": 10}, {"role": "Full Stack Intern", "months": 3}]}
    req = {"kind": "experience", "params": {"min_years": 1}, "label": "1+ years"}
    verdict, why = match.verdict(req, profile, TODAY)
    assert verdict == "unknown" and "internships" in why     # Elip: "Strong fit" for a fresher on a 1-3 year role
    assert match.verdict({**req, "params": {"min_years": 3}}, profile, TODAY)[0] == "fails"
    senior = {"experience": [{"role": "Software Engineer", "months": 30}]}
    assert match.verdict(req, senior, TODAY)[0] == "meets"


def test_year_one_to_three_experience_is_extracted_from_the_requirement_line():
    reqs = extract_requirements("Computer Science or Engineering degree\n1-3 years industry experience")
    e = [r for r in reqs if r["kind"] == "experience"]
    assert e and e[0]["params"]["min_years"] == 1


def test_study_year_requirement():
    reqs = extract_requirements("Currently a student in the fourth year, second semester of a B.Tech programme")
    s = [r for r in reqs if r["kind"] == "study_year"]
    assert s and s[0]["params"]["year"] == 4
    prof = {"year_of_study": 4}
    assert match.verdict({"kind": "study_year", "params": {"year": 4}, "label": ""}, prof, TODAY)[0] == "meets"
    assert match.verdict({"kind": "study_year", "params": {"year": 3}, "label": ""}, prof, TODAY)[0] == "fails"


def test_internship_wording_in_a_requirement_does_not_make_the_job_an_internship():
    body = "Builds production AI initiatives.\nInternship or project experience with AI / ML or LLM frameworks"
    assert job_type("Machine Learning Engineer", body) != "internship"       # Elip typed this as an internship
    assert job_type("Data Science Intern", "Builds models.") == "internship"
    assert job_type("Senior Software Engineer", "Builds platforms.") == "full_time"
    assert job_type("Software Engineer - AI Platforms", "Applies Kubernetes.\n1-3 years industry experience") == "full_time"


def test_same_company_spelled_two_ways_is_one_job():
    a = canonical_key("Electronic Arts (EA)", "Data Science Intern", "Hyderabad")
    b = canonical_key("Electronic Arts", "Data Science Intern", "Hyderabad, Telangana")
    c = canonical_key("EA", "Data Science Intern", "Hyderabad")
    assert a == b == c                                         # Elip listed this role twice, both "Strong fit"
    assert canonical_key("WEX", "Software Development Trainee-1", "Bengaluru") == canonical_key("WEX", "Software Development Trainee", "Bangalore")


def test_reason_skills_come_only_from_the_posting():
    from app.llm.vocab import skills_in
    posting = "Builds REST APIs with Node.js, React and SQL. Applies TypeScript."
    got = set(skills_in(posting))
    assert "Python" not in got and "FastAPI" not in got       # Elip's "meets your Python and FastAPI skills" on a posting that names neither
    assert {"Node.js", "React", "SQL", "TypeScript"} <= got


def test_hybrid_reader_adds_recall_and_survives_a_dead_model():
    from app.llm.hybrid import HybridReader
    from app.llm.offline import OfflineReader

    class Fake:
        name = "fake"
        def parse_resume(self, t): return {"location": {"value": "Mumbai, India", "evidence": "x"}, "skills": [{"name": "Zig", "evidence": "Zig"}, {"name": "Rust", "evidence": "Rust"}]}
        def extract_requirements(self, *a): return {"reqs": [{"kind": "cgpa", "hard": True, "label": "CGPA 8+", "quote": "CGPA 8", "params": {"min": 8.0}}]}
        def answer(self, *a): return {"answer": "from model", "quotes": [], "profile_claims": []}

    class Dead(Fake):
        def parse_resume(self, t): raise TimeoutError("down")
        def extract_requirements(self, *a): raise TimeoutError("down")
        def answer(self, *a): raise TimeoutError("down")

    h = HybridReader(Fake(), OfflineReader())
    p = h.parse_resume(RESUME)
    assert p["location"]["value"] == "Pilani, India"           # the rules' grounded value is not overridden by the model
    assert "Zig" in {s["name"] for s in p["skills"]} and [s["name"] for s in p["skills"]].count("Rust") == 1
    assert any(r["kind"] == "cgpa" for r in h.extract_requirements("t", "c", "l", "CGPA 8")["reqs"])
    d = HybridReader(Dead(), OfflineReader())
    assert len(d.parse_resume(RESUME)["skills"]) >= 40
    assert d.answer({"title": "t", "company": "c", "description": "Remote role", "work_mode": "remote", "location": "Remote"}, {}, [], "is it remote?")["answer"]
