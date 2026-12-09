"""Synthetic resumes exercise the same workflow used for arbitrary candidates."""
import base64
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import httpx
import pytest
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from app.tailor import run
from app.tailor.atscheck import pdf_uris
from app.tailor.intelligence import collect, guard, substantive
from app.tailor.jd import analyze
from app.tailor.pdftext import pdf_links
from app.tailor.resume_parse import parse
from tests.test_api import client

FIXTURES = Path(__file__).parent / "fixtures"
RESUME = (FIXTURES / "resume_full_stack_synthetic.txt").read_text(encoding="utf-8")
JD = (FIXTURES / "jd_full_stack_synthetic.txt").read_text(encoding="utf-8")
REACT = "https://example.org/credential/frontend"
API = "https://example.org/credential/api"


def original_pdf():
    buffer = BytesIO()
    pdf = Canvas(buffer)
    pdf.setFont("Helvetica", 10)
    for i, line in enumerate(RESUME.splitlines()):
        y = 810 - i * 15
        pdf.drawString(35, y, line)
        if line.endswith("Certificate"):
            left = 35 + stringWidth(line.removesuffix("Certificate"), "Helvetica", 10)
            pdf.linkURL(REACT if line.startswith("Frontend") else API,
                        (left, y - 2, left + stringWidth("Certificate", "Helvetica", 10), y + 9))
    pdf.save()
    return buffer.getvalue()


def test_deloitte_style_regression_and_hyperlink_destinations():
    out = run(original_pdf(), JD, preserve_content=True, use_claude=False)
    assert len(out.result.decisions) == 12
    assert sum(row["change_type"] == "substantive_rewrite" for row in out.result.decisions if row["section"] == "experience") >= 7
    assert any(row["section"] == "projects" and row["change_type"] == "substantive_rewrite" for row in out.result.decisions)
    assert out.check["pages"] == 1
    text = " ".join(out.check["text"].split())
    for expected in ("15+ websites", "about 20%", "150+ page ERP", "2+ projects", "Jul 2024 - Dec 2025", "pursuing", "1.5 years"):
        assert expected in text
    assert "Seeking software engineering" not in out.result.resume.summary and "React" in out.result.resume.headline
    for decision in out.result.decisions:
        assert " ".join(decision["rewritten_text"].split()).rstrip(".") in text
    details = out.result.qualifications
    req = next(q for q in details if q["kind"] == "technology_experience")
    assert req["min_years"] == 2.0 and set(req["skills"]) >= {"React", "Node.js"} and req["status"] == "unresolved"
    assert "1.5 years" in req["reason"]
    assert any(q["priority"] == "preferred" and "Jest" in q["reason"] and q["status"] == "unresolved" for q in details)
    assert {"Frontend Engineering", "API Design"} <= {tag for tag, uri in [("Frontend Engineering", REACT), ("API Design", API)]
                                                     if any(tag in link["line"] and link["uri"] == uri for link in pdf_links(out.resume_pdf))}
    assert "Additional links" not in text
    assert any(ok and "line-specific hyperlink" in label for ok, label in out.check["items"])


@pytest.mark.parametrize(("old", "new"), [
    ("Assisted with developing a REST API in Python.", "Led the backend engineering team and built a REST API in Python."),
    ("Used Docker for a local data pipeline.", "Managed production Kubernetes infrastructure for a local data pipeline."),
    ("Documented 1.5 years of production experience with React.", "Documented 2+ years of production experience with React."),
    ("Integrated REST APIs into a project.", "Designed and implemented enterprise REST APIs for a project."),
    ("Supported two engineers who developed tests.", "Developed tests and supported two engineers in production."),
    ("Built dashboards using PostgreSQL.", "Built dashboards using MySQL."),
    ("Converted Figma designs into reusable Next.js components.", "Transformed Figma mockups into a library of reusable Next.js components."),
    ("Updated reusable page templates using React and CSS.", "Refactored page templates with React and CSS to create reusable components."),
    ("Reduced API calls using centralized Axios interceptors.", "Reduced API calls by centralizing Axios interceptors."),
    ("Reduced API calls by about 20% using React Query caching and centralized Axios interceptors.",
     "Applied React Query caching to cut API calls by roughly 20% and employed shared Axios interceptors for consistent request handling."),
    ("Reduced API calls by about 20%.", "Reduced API calls by 20%."),
    ("Built 15+ websites and a prototype for 2+ projects.", "Built 15+ projects and a prototype for 2+ websites."),
])
def test_rejects_fabricated_claims(old, new):
    text = "Example Candidate\nExperience\nEngineer | Company | 2025\n- " + old
    row = collect(parse(text), analyze(JD))[0]
    assert guard(row[0], new, row[2].links)


def test_substantive_metric_ignores_copy_editing():
    assert not substantive("Built React dashboards.", "Built React.js dashboards")
    assert not substantive("Implemented basic workflows for customer data.", "Created basic workflows for customer data.")


class ScriptedModel:
    def __init__(self, mode="rewrite"):
        self.mode = mode
        self.calls = []

    def reply(self, prompt):
        directive, raw = prompt.split("INPUT JSON:\n", 1)
        rows = json.loads(raw)
        self.calls.append((directive, rows))
        record = next((r for r in rows if "API calls by about" in r["original"]), rows[0])
        if "Independently audit" in directive:
            return {"reviews": [{"bullet_id": record["bullet_id"], "faithful": True, "complete": True, "improved": True,
                                 "quotes": [record["original"]], "reason": "The methods and measurable outcome are retained."}]}
        if self.mode == "bad_json":
            return "not json"
        if record["original"].startswith("Reduced API calls"):
            proposal = "Used React Query caching and centralized Axios interceptors to reduce API calls by approximately 20%."
            if self.mode == "retry" and not record["feedback"]:
                proposal = proposal.replace("20%", "67%")
        else:
            return {"proposals": []}
        return {"proposals": [{"bullet_id": record["bullet_id"], "text": proposal, "reason": "Lead with the performance methods."}]}


@pytest.mark.parametrize("provider", ["groq", "anthropic"])
def test_provider_path_with_review_feedback_and_structured_json(monkeypatch, provider):
    from app.llm import groq_reader
    import anthropic

    model = ScriptedModel("retry")
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")

    def as_json(prompt):
        return json.dumps(model.reply(prompt))

    if provider == "groq":
        def post(url, *, json, headers, timeout):
            assert url.startswith("https://api.groq.com/") and timeout <= 16
            schema = json["response_format"]
            assert schema["type"] == "json_schema" and schema["json_schema"]["strict"]
            assert schema["json_schema"]["schema"]["additionalProperties"] is False
            return httpx.Response(200, json={"choices": [{"message": {"content": as_json(json["messages"][0]["content"])}}]},
                                  request=httpx.Request("POST", url))
        monkeypatch.setattr(groq_reader.httpx, "post", post)
    else:
        def create(**kwargs):
            return SimpleNamespace(content=[SimpleNamespace(text=as_json(kwargs["messages"][0]["content"]))])
        monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: SimpleNamespace(messages=SimpleNamespace(create=create)))

    out = run(RESUME, JD, preserve_content=True)
    changed = next(row for row in out.result.decisions if row["original_text"].startswith("Reduced API calls"))
    assert changed["processing_mode"] == provider and "approximately 20%" in changed["rewritten_text"]
    assert out.result.execution["provider_used"] == provider
    assert out.result.execution["validation_rejections"] > 0 and out.result.execution["refinement_attempts"] > 0
    assert any(row["feedback"] for _, rows in model.calls for row in rows)
    assert all("casey@example.com" not in json.dumps(rows) for _, rows in model.calls)


@pytest.mark.parametrize("mode", ["bad_json", "rate_limit"])
def test_provider_failure_has_an_honest_offline_fallback(monkeypatch, mode):
    from app.llm import groq_reader

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "fake")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    requests = []
    def post(url, **kwargs):
        requests.append(url)
        return httpx.Response(429 if mode == "rate_limit" else 200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": "invalid schema"}}]})
    monkeypatch.setattr(groq_reader.httpx, "post", post)
    out = run(RESUME, JD, preserve_content=True)
    assert out.result.execution["provider_used"] == "offline"
    assert out.result.execution["fallback_reason"]
    assert 0 < len(requests) <= 4
    assert out.result.execution["substantive_changes"] >= 7


def test_requires_own_profile_and_revalidates_edits_in_saved_draft():
    with client() as c, client() as outsider:
        original = original_pdf()
        uploaded = c.post("/api/v1/resumes", files={"file": ("casey.pdf", original, "application/pdf")}, data={"create_profile": "true"})
        assert uploaded.status_code == 200
        header = {"X-User-Id": uploaded.json()["profile"]}
        assert c.get("/api/v1/me", headers=header).json()["resume_filename"] == "casey.pdf"
        assert c.get("/api/v1/me/resume/original", headers=header).content == original
        response = c.post("/api/v1/tailor", headers=header, data={"use_saved_resume": True, "editable": True, "jd_text": JD})
        assert response.status_code == 200, response.text
        draft = response.json()
        assert draft["original_pdf_available"]
        decision = next(row for row in draft["decisions"] if "150+ page ERP" in row["original_text"])
        path = "/api/v1/tailor/" + draft["draft"]["id"] + "/review"
        args = {"bullet_id": decision["bullet_id"], "version": draft["draft"]["version"]}
        assert outsider.post(path, headers=header, json=args | {"action": "restore"}).status_code == 404
        bad = c.post(path, headers=header, json=args | {"action": "edit", "text": "Led enterprise ERP work managing production Kubernetes for a 150+ page ERP application."})
        assert bad.status_code == 422
        restored = c.post(path, headers=header, json=args | {"action": "restore"}).json()
        assert restored["draft"]["version"] == args["version"] + 1
        assert next(row for row in restored["decisions"] if row["bullet_id"] == decision["bullet_id"])["change_type"] == "retained"
        assert c.post(path, headers=header, json=args | {"action": "restore"}).status_code == 409
        assert API in pdf_uris(base64.b64decode(restored["files"]["resume"]["pdf_base64"]))
        edited = c.post(path, headers=header, json=args | {"version": restored["draft"]["version"], "action": "edit",
                        "text": decision["original_text"].rstrip(".")}).json()
        assert next(row for row in edited["decisions"] if row["bullet_id"] == decision["bullet_id"])["change_type"] == "copy_edit"
        accepted = c.post(path, headers=header, json=args | {"version": edited["draft"]["version"], "action": "accept"}).json()
        assert next(row for row in accepted["decisions"] if row["bullet_id"] == decision["bullet_id"])["change_reason"].startswith("Accepted by")


def test_explicit_closed_listing_and_docx_remain_tailorable():
    with client() as c:
        picks = c.get("/api/v1/me/inbox?include_set_aside=true").json()["picks"]
        stale = next(p for p in picks if p["set_aside"] == "stale")
        result = c.post("/api/v1/tailor", data={"use_saved_resume": True, "job_id": stale["id"]})
        assert result.status_code == 200 and result.json()["listing_warning"]
        doc = BytesIO()
        with ZipFile(doc, "w") as zipfile:
            zipfile.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                             + "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in JD.splitlines())
                             + "</w:body></w:document>")
        result = c.post("/api/v1/tailor", data={"use_saved_resume": True}, files={"jd_file": ("job.docx", doc.getvalue())})
        assert result.status_code == 200 and result.json()["job"]["source"] == "description file"


@pytest.mark.parametrize(("role", "bullet", "responsibility", "marker"), [
    ("Machine Learning Engineer", "Using Python and PyTorch, trained a classifier on 30 labeled batches.",
     "Train image classifiers with PyTorch and document model experiments.", "trained a classifier"),
    ("Product Analyst", "Using SQL, analyzed 24 purchase funnels and documented customer drop-off.",
     "Analyze customer funnels and report drop-off with SQL.", "analyzed 24 purchase funnels"),
])
def test_same_engine_applies_to_different_resume_families(role, bullet, responsibility, marker):
    text = f"Candidate Example\ncandidate@example.com\nProjects\nEvidence Project\n- {bullet}"
    job = f"{role} at Example Employer\nResponsibilities\n{responsibility}"
    out = run(text, job, use_claude=False, preserve_content=True)
    decision = out.result.decisions[0]
    assert decision["change_type"] == "substantive_rewrite"
    assert marker in decision["rewritten_text"].lower() and decision["matched_requirement_ids"]
