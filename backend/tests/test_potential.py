"""Hiring Potential: rules first, unknowns left out (never guessed), a score that says its coverage, outcomes recorded."""
from app.pipeline import potential

P = {"skills": [], "experience": [{"role": "ML Intern", "company": "A", "months": 6}], "grad_year": 2027, "location": "Pilani, India", "degree": "B.E. Computer Science"}


def job(**kw):
    base = {"label": "eligible", "verdicts": [], "skills": ["Python", "React", "Docker", "Go"], "matched_skills": ["Python", "React", "Docker"],
            "missing_skills": ["Go"], "job_type": "internship", "status": "open", "age_days": 3, "check_note": "Confirmed on the employer's lever job board; listed",
            "company": "Acme", "company_norm": "acme", "pay_text": None, "pay_max_month": None, "work_mode": "remote", "city": "", "location": "Remote"}
    return base | kw


def test_fresh_fitting_internship_scores_high_and_reports_coverage():
    out = potential.score(job(), P, 5000, ["remote", "onsite"], 2026)
    assert 70 <= out["score"] <= 100  # unknown factors count as average, so even a perfect known fit stays below 100
    keys = {f["key"]: f for f in out["factors"]}
    assert keys["competition"]["value"] is None and keys["employer"]["value"] is None  # no data -> unknown, never guessed
    assert keys["compensation"]["value"] is None
    assert out["coverage"] < 1 and "not a probability" in out["note"]


def test_ruled_out_jobs_get_no_score():
    assert potential.score(job(label="not_eligible"), P, 5000, ["remote"], 2026)["score"] is None


def test_better_match_can_rank_below_a_more_realistic_job():
    """The proposal's point: a higher skill match on a stale full-time role you can't join loses to a fresh internship."""
    a = potential.score(job(matched_skills=["Python", "React", "Docker", "Go"], missing_skills=[], job_type="full_time", age_days=50, check_note=""), P, 5000, ["remote"], 2026)
    b = potential.score(job(), P, 5000, ["remote"], 2026)
    assert b["score"] > a["score"]
    why = {f["key"]: f["why"] for f in a["factors"]}
    assert "graduate in 2027" in why["availability"]


def test_unchecked_requirement_lowers_the_score():
    ok = potential.score(job(), P, 5000, ["remote"], 2026)["score"]
    chk = potential.score(job(label="check"), P, 5000, ["remote"], 2026)["score"]
    assert chk < ok


def test_employer_pattern_only_counts_with_enough_outcomes():
    few = potential.employer(job(), {"acme": {"applied": 3, "interview": 3}})
    many = potential.employer(job(), {"acme": {"applied": 10, "interview": 2}})
    assert few.value is None and many.value == 0.4


def test_outcomes_endpoint_and_inbox_sort():
    from tests.test_api import client
    with client() as c:
        ib = c.get("/api/v1/me/inbox").json()
        scores = [p["potential"]["score"] for p in ib["picks"]]
        assert all(x is not None for x in scores) and scores == sorted(scores, reverse=True)  # ranked by potential
        jid = ib["picks"][0]["id"]
        assert c.post(f"/api/v1/jobs/{jid}/outcome", json={"stage": "applied"}).status_code == 200
        assert c.post(f"/api/v1/jobs/{jid}/outcome", json={"stage": "bribed"}).status_code == 422
        assert c.get(f"/api/v1/jobs/{jid}").json()["outcome"] == "applied"


def test_thin_evidence_is_pulled_toward_average():
    thin = job(skills=[], matched_skills=[], missing_skills=[], age_days=None, work_mode="unknown", city="")
    out = potential.score(thin, {"skills": [], "experience": []}, 5000, ["remote"], 2026)
    assert out["confidence"] == "thin" and 40 <= out["score"] <= 75
