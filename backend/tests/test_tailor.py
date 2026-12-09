"""Resume tailoring: honesty rules, ATS output, and the PDF round trip."""
import json
from pathlib import Path

import pytest

from app.tailor import run
from app.tailor.engine import offline_rewrite, validate
from app.tailor.jd import analyze
from app.tailor.kb import implied_by
from app.tailor.pdftext import pdf_text
from app.tailor.resume_parse import parse

ROOT = Path(__file__).resolve().parents[2]
RESUME_PDF = ROOT / "samples" / "sample_resume_aarav.pdf"
JD_PDF = ROOT / "samples" / "sample_jd_infilect.pdf"
SNAP = json.loads((ROOT / "backend/app/data/indeed_snapshot.json").read_text(encoding="utf-8"))["jobs"]


@pytest.fixture(scope="module")
def out():
    if not RESUME_PDF.exists():
        pytest.skip("run samples/make_samples.py first")
    return run(RESUME_PDF.read_bytes(), JD_PDF.read_bytes(), company="Infilect", role="Full Stack Development Intern")


def bullets(o):
    return [b.text for e in o.result.resume.experience + o.result.resume.projects for b in e.bullets]


def test_parses_a_latex_style_resume_pdf():
    r = parse(pdf_text(RESUME_PDF.read_bytes()))
    assert r.name == "Aarav Mehta"
    assert [e.title for e in r.experience] == ["Backend Engineering Intern", "Full Stack Intern"]
    assert [e.dates for e in r.experience] == ["May 2025 – Jul 2025", "Jan 2026 – Mar 2026"]
    assert sum(len(e.bullets) for e in r.experience) == 6 and len(r.projects) == 3
    assert r.skills["Tools"][0] == "Postgres"


def test_jd_keywords_keep_the_jds_spelling():
    j = analyze(pdf_text(JD_PDF.read_bytes()))
    by = {k.name: k for k in j.keywords}
    assert by["React"].surface == "React.js" and by["PostgreSQL"].required and by["Celery"].required is False


def test_validator_blocks_invented_numbers_and_tools():
    orig = "Added Redis caching that cut p95 latency from 420 ms to 130 ms"
    assert validate(orig, "Added Redis caching that cut p95 latency from 420 ms to 90 ms", {"Redis"}).startswith("new number")
    assert validate(orig, "Added Redis and Kafka caching that cut p95 latency from 420 ms to 130 ms", {"Redis"}).startswith("skill")
    assert validate(orig, "Implemented Redis caching, cutting p95 latency from 420 ms to 130 ms", {"Redis"}) is None


def test_rewrite_renames_only_tools_the_bullet_names():
    j = analyze("Requirements\nStrong PostgreSQL and React.js skills\nExperience with Kubernetes")
    kws = {k.name: k for k in j.keywords}
    text, notes = offline_rewrite("Worked on REST APIs in FastAPI and Postgres", kws, {"FastAPI", "PostgreSQL", "REST APIs"}, set())
    assert text == "Developed REST APIs in FastAPI and PostgreSQL"
    assert "Kubernetes" not in text and any("JD spelling" in n for n in notes)


def test_implications_are_one_way():
    assert "CI/CD" in implied_by({"GitHub Actions"})
    assert "GitHub Actions" not in implied_by({"CI/CD"})


def test_missing_keywords_never_appear_in_resume(out):
    missing = {s.kw.surface for s in out.result.statuses if s.status == "missing"}
    assert {"DRF", "Celery"} <= missing
    text = out.check["text"]
    assert "Celery" not in text and "DRF" not in text and "Django REST Framework" not in text


def test_no_bullet_gains_a_number(out):
    import re

    for before, after, _ in out.result.bullet_changes:
        assert set(re.findall(r"\d+", after)) <= set(re.findall(r"\d+", before)), (before, after)


def test_confirmed_skill_goes_to_skills_only():
    o = run(RESUME_PDF.read_bytes(), JD_PDF.read_bytes(), company="Infilect", confirmed=["Celery"])
    skills = [x for v in o.result.resume.skills.values() for x in v]
    assert "Celery" in skills
    assert not any("Celery" in b for b in bullets(o))
    assert o.scores["after_exact"] > 84


def test_keyword_match_improves_and_ats_readback_passes(out):
    s = out.scores
    assert s["after_exact"] >= s["before_exact"] + 30
    assert s["after_req"][0] >= s["before_req"][0]
    assert out.check["passed"], [t for ok, t in out.check["items"] if not ok]


def test_output_pdf_reparses_to_the_same_structure(out):
    back = parse(pdf_text(out.resume_pdf))
    assert back.name == "Aarav Mehta"
    assert [e.title for e in back.experience] == [e.title for e in out.result.resume.experience]
    assert [e.title for e in back.projects] == [e.title for e in out.result.resume.projects]
    assert back.order[:3] == ["summary", "skills", "experience"]


def test_one_page_and_plain_filename(out):
    assert out.resume_name == "Aarav_Mehta_Resume_Infilect.pdf"
    from pypdf import PdfReader
    import io

    assert len(PdfReader(io.BytesIO(out.resume_pdf)).pages) == 1
    assert out.report_pdf[:4] == b"%PDF"


@pytest.mark.parametrize("jid", ["JOBSEARCH_147", "JOBSEARCH_148", "JOBSEARCH_166"])
def test_other_real_jds(jid):
    j = next(x for x in SNAP if x["id"] == jid)
    o = run(RESUME_PDF.read_bytes(), j["desc"], company=j["company"], role=j["title"])
    assert o.check["passed"]
    assert o.scores["after_exact"] >= o.scores["before_exact"]
    missing = {s.kw.surface for s in o.result.statuses if s.status == "missing"}
    lower = o.check["text"].lower()
    for m in missing - {"Problem solving", "Communication"}:
        assert m.lower() not in lower or m.lower() in o.check["text"].lower().split("coursework")[-1], m


def test_claude_rewrites_are_validated(monkeypatch):
    """A Claude proposal that invents a metric is rejected and the safe rewrite is kept."""
    from types import SimpleNamespace

    from app.tailor.engine import tailor

    r = parse(pdf_text(RESUME_PDF.read_bytes()))
    j = analyze(pdf_text(JD_PDF.read_bytes()), company="Infilect")
    fake = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(content=[SimpleNamespace(text=json.dumps([
        {"i": 0, "text": "Architected REST APIs in FastAPI and PostgreSQL serving 2 million requests a day for 50 clients"},
        {"i": 1, "text": "Implemented Redis caching, cutting p95 latency from 420 ms to 130 ms"}]))])))
    res = tailor(r, j, claude=fake, model="test")
    texts = [b.text for b in res.resume.experience[0].bullets]
    assert not any("million" in t for t in texts)
    assert any(t.startswith("Implemented Redis caching") for t in texts)
    assert any("new number" in why for _, _, why in res.rejected)


def test_one_line_role_company_city_format():
    """'Backend Engineering Intern, Kirana Ledger, Pune · May 2025 – Jul 2025' on one line."""
    from app.tailor.pdftext import clean

    text = (ROOT / "backend/app/data/sample_resume.txt").read_text(encoding="utf-8")
    r = parse(clean(text))
    assert [(e.title, e.org, e.location) for e in r.experience] == [("Backend Engineering Intern", "Kirana Ledger", "Pune"), ("Full Stack Intern", "CampusLoop", "Remote")]
    o = run(text, SNAP[3]["desc"], company="Infilect", role="Full Stack Development Intern")
    assert "6 months of internship experience (Backend and Full Stack)" in o.result.resume.summary
    assert not o.check["passed"] and any(t == "Phone number in the header" for ok, t in o.check["items"] if not ok)


def test_groq_client_rewrites_pass_the_same_honesty_check(monkeypatch):
    """The Groq-backed client is only a proposer: an invented metric is rejected, a clean rewrite is kept, and the report names the reader."""
    from app.llm import groq_reader
    from app.llm.groq_reader import GroqClient
    from app.tailor.engine import tailor

    class Resp:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps([
                {"i": 0, "text": "Architected REST APIs in FastAPI and PostgreSQL serving 2 million requests a day for 50 clients"},
                {"i": 1, "text": "Implemented Redis caching, cutting p95 latency from 420 ms to 130 ms"}])}}]}

    monkeypatch.setattr(groq_reader.httpx, "post", lambda *a, **k: Resp())
    r = parse(pdf_text(RESUME_PDF.read_bytes()))
    j = analyze(pdf_text(JD_PDF.read_bytes()), company="Infilect")
    res = tailor(r, j, claude=GroqClient("openai/gpt-oss-120b", "k"), model="openai/gpt-oss-120b")
    assert res.reader == "groq:openai/gpt-oss-120b"
    assert not any("million" in b.text for b in res.resume.experience[0].bullets)
    assert any("new number" in why for _, _, why in res.rejected)


def test_model_typography_is_made_pdf_safe():
    from app.tailor.engine import plain

    assert plain("cut p95 latency from 420\u202fms to 130\u202fms with a Redis\u2011backed queue") == "cut p95 latency from 420 ms to 130 ms with a Redis-backed queue"


def test_compound_other_heading_is_not_read_as_a_project():
    from app.tailor.resume_parse import heading_of
    assert heading_of("ACHIEVEMENTS & CERTIFICATIONS") == ("other", "ACHIEVEMENTS & CERTIFICATIONS")
    assert heading_of("Awards, Leadership and Activities")[0] == "other"
    assert heading_of("Projects")[0] == "projects"


def test_wrapped_line_before_a_dated_header_stays_in_its_bullet():
    r = parse("Ayush\nEXPERIENCE\nML Intern — Acme Aug 2025 – May 2026\n• Built models and optimised latency for\nreal-world data volumes.\nAI Intern — TWI (US-Based) Remote / USA | May 2025 – Jul 2025\n• Shipped an app.\nACHIEVEMENTS & CERTIFICATIONS\n• Course A | covering CNNs,\nsequence models\nEDUCATION\nBITS Pilani — B.E. Computer Science | 4th Year Aug 2023 – May 2027")
    assert [(e.title, e.org) for e in r.experience][0] == ("ML Intern", "Acme")
    assert r.experience[0].bullets[0].text.endswith("for real-world data volumes.")
    assert r.experience[1].title == "AI Intern" and r.experience[1].location == "Remote / USA"
    assert r.education[0].org == "BITS Pilani"
    assert r.other["ACHIEVEMENTS & CERTIFICATIONS"] == ["• Course A | covering CNNs, sequence models"]


def test_arrows_and_comparisons_become_pdf_safe_text():
    r = parse("Ayush\nPROJECTS\nP | Python\n• YOLOv8 → TensorRT at ≥95% accuracy, p99 ≤ 25 ms\n")
    assert r.projects[0].bullets[0].text == "YOLOv8 -> TensorRT at >=95% accuracy, p99 <= 25 ms"


def test_rewrite_cannot_turn_fine_tuning_into_something_else():
    from app.tailor.engine import validate
    orig = "Fine-tuned an open-source LLM via LoRA, exported to ONNX (2x speedup), and shipped a React app"
    assert "Fine-tuned" in validate(orig, "Optimized an open-source LLM with LoRA, exported to ONNX achieving 2x speedup, and delivered a React app", set())
    assert validate(orig, "Fine-tuned an open-source LLM with LoRA, exported to ONNX for a 2x speedup, and delivered a React app", set()) is None


def test_user_resume_style_round_trips_through_the_pdf():
    """Wrapped bullet lines starting with a capital must not read back as new roles."""
    from app.tailor.render import resume_pdf
    r = parse("Ayush Goyal\nA | a@b.co\nEXPERIENCE\nAI Intern — TWI Remote / USA | May 2025 – Jul 2025\n"
              "• Fine-tuned an open-source LLM via LoRA, exported to ONNX achieving 2x speedup, and delivered a React/FastAPI Full Stack production app that cut manual effort by ~45%\n"
              "• Built WebSocket streams and REST APIs for 500+ concurrent sessions with Redis caching and JWT auth, P99 under 25 ms, shipped via Docker and GitHub Actions\n")
    pdf, _ = resume_pdf(r)
    back = parse(pdf_text(pdf))
    assert len(back.experience) == 1 and len(back.experience[0].bullets) == 2


def test_pasted_paragraph_is_not_used_as_the_job_title():
    from app.tailor.jd import analyze
    j = analyze("Backend Developer Intern at Acme. We use Node.js, Express and MongoDB to build APIs.")
    assert (j.title, j.company) == ("Backend Developer Intern", "Acme")  # the "<role> at <company>." opening, not the paragraph
    assert analyze("We use Node.js, Express and MongoDB to build APIs for our customers. Join us.").title == "the role"
    assert analyze("Backend Developer Intern\nWe use Node.js").title == "Backend Developer Intern"


def test_github_actions_implies_github():
    from app.tailor import kb
    assert "GitHub" in kb.implied_by({"GitHub Actions"})


def test_one_line_projects_stay_separate():
    r = parse("Asha Rao\nasha@x.com\nPROJECTS\nQueue-Lite: a Redis-backed job queue in Python with retries\n"
              "Shelfie: a React Native app for tracking library books, 1.2k downloads\n"
              "Notes Search | Python, FAISS 2025\nTech: Python, FAISS\n• Indexed 3,000 lecture notes\n")
    assert [p.title for p in r.projects] == ["Queue-Lite", "Shelfie", "Notes Search"]
    assert r.projects[1].bullets[0].text.startswith("A React Native app")
    assert "Shelfie" not in r.projects[0].tech
