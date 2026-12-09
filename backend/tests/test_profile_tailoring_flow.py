import base64
from dataclasses import replace
from datetime import date

import httpx
from fastapi.testclient import TestClient

from app import access, main
from app.llm.offline import NO_POSTING_TEXT, OfflineReader
from app.pipeline import run
from app.pipeline.sources import RawListing, ashby
from app.services import profile
from app.services.relevance import ResumeEvidence
from app.tailor.atscheck import pdf_uris
from app.tailor.pdftext import pdf_text
from tests.test_api import client


RESUME = """Mira D'Souza
Pune, India | mira@example.com | +91 90000 12345
EXPERIENCE
Conservation Technician | Urban Museum | May 2022 - Jun 2025
- Catalogued 731 ceramic artifacts and restored 38 terracotta vessels.
- Authored preservation guidelines and trained 12 museum volunteers.
ACHIEVEMENTS
- Recipient of the Heritage Preservation Award in 2025.
"""


def document(out, kind):
    data = base64.b64decode(out["files"][kind]["pdf_base64"])
    assert data.startswith(b"%PDF-")
    return pdf_text(data)


def test_unmatched_resume_is_activated_even_if_automatic_tailoring_falls_back():
    with client() as owner, client() as visitor:
        before = owner.get("/api/v1/me").json()
        upload = owner.post("/api/v1/resumes", data={"text": RESUME, "create_profile": "true"})
        assert upload.status_code == 200, upload.text
        selected = {"X-User-Id": upload.json()["profile"]}
        active = owner.get("/api/v1/me", headers=selected).json()
        assert active["has_resume"] and active["id"] != before["id"]
        assert any(f["field"] == "name" and f["value"]["value"] == "Mira D'Souza" for f in active["facts"])
        assert owner.get("/api/v1/me/inbox", headers=selected).json()["shown"] == 0
        assert owner.get("/api/v1/me").json() == before
        assert not visitor.get("/api/v1/me", headers=selected).json()["has_resume"]
        cross = visitor.post("/api/v1/tailor", data={"use_saved_resume": "true"}, headers=selected)
        assert cross.status_code == 422

        response = owner.post("/api/v1/tailor", data={"use_saved_resume": "true"}, headers=selected)
        assert response.status_code == 200, response.text
        out = response.json()
        assert out["mode"] == "general" and out["job"] is None and not out["keywords"]
        assert out["diagnostics"]["suitable"] == 0 and out["diagnostics"]["insufficient_overlap"] > 0
        resume, report = document(out, "resume"), document(out, "report")
        for snippet in ("Mira D'Souza", "731 ceramic artifacts", "38 terracotta vessels", "trained 12 museum volunteers",
                        "May 2022 - Jun 2025", "Heritage Preservation Award in 2025"):
            assert snippet in resume
        assert "General resume optimization" in report and "Keyword match" not in report


def test_public_demo_and_upload_limits():
    with TestClient(main.app) as anonymous:
        r = anonymous.post("/api/v1/resumes", data={"text": RESUME})
        assert r.status_code == 401
        assert anonymous.get("/api/v1/me", headers={"X-User-Id": "someone"}).status_code == 401
    with client() as signed_in:
        foreign = signed_in.post("/api/v1/resumes", data={"text": RESUME}, headers={"Origin": "https://other.example"})
        assert foreign.status_code == 403
        big = signed_in.post("/api/v1/resumes", files={"file": ("big.txt", b"x" * (access.MAX_FILE_BYTES + 1))})
        assert big.status_code == 413
        streamed = signed_in.post("/api/v1/resumes", content=(b"x" * 1_000_000 for _ in range(6)))
        assert streamed.status_code == 413
        invalid = signed_in.post("/api/v1/resumes", files={"file": ("invalid.pdf", b"%PDF- corrupt")})
        assert invalid.status_code == 422


def test_selection_counts_each_failure_and_uses_demonstrated_skills(session):
    today = date.today()
    good = """Responsibilities
    Build FastAPI services backed by PostgreSQL and maintain reliable APIs in production.
    Preferred qualifications
    React, Svelte, Java, Kubernetes, Terraform, Ruby, and Snowflake.
    """
    irrelevant = "Responsibilities\nRun museum audits and create analytics dashboards with Power BI, Tableau, and Looker for partner institutions."
    resume = "Devi Shah\ndev@example.com\nProjects\nField notes\n- Built FastAPI services backed by PostgreSQL for 70 field researchers."
    rows = [
        ("Good", good, "open"),
        ("Needs experience", good + "\nRequired: 7+ years of professional experience.", "open"),
        ("No text", NO_POSTING_TEXT, "open"),
        ("Irrelevant", irrelevant, "open"),
        ("Unavailable", good, "unknown"),
    ]
    listings = [RawListing("github_india", str(i), f"Backend {name}", "Fixture", "Pune", desc, "https://example.org", today,
                           {"ats": "lever", "ats_status": status}) for i, (name, desc, status) in enumerate(rows)]
    run.run(session, listings, OfflineReader())
    profile.ingest_resume(session, "devi", resume, OfflineReader())
    targets, diagnostics = main._auto_targets(session, profile.get_user(session, "devi"), resume, True)
    assert [job.title for job, _ in targets] == ["Backend Good"]
    assert diagnostics == dict(checked=5, unavailable=1, missing_description=1, eligibility_conflicts=1,
                               eligibility_unconfirmed=0, insufficient_overlap=1, suitable=1)
    evidence = ResumeEvidence.from_text(resume)
    assert {"FastAPI", "PostgreSQL"} <= evidence.demonstrated
    assert not evidence.score("Database engineer", "Responsibilities\nOperate MySQL instances and tune MySQL queries.")[0]


def test_startup_uses_offline_reader(monkeypatch, session):
    def forbidden():
        raise AssertionError("Startup should not initialize an external reader")

    monkeypatch.setattr(main, "get_reader", forbidden)
    main.seed(session)
    assert session.get(main.User, access.PUBLIC_DEMO).resume_text


def test_admin_guard_and_ashby_adapter(monkeypatch, session):
    with TestClient(main.app) as c:
        url = "/api/v1/pipeline/run"
        assert c.post(url, json={}).status_code == 503
        monkeypatch.setattr(access, "settings", replace(access.settings, ingestion_admin_token="test-admin"))
        assert c.post(url, json={}).status_code == 401
        auth = {"Authorization": "Bearer test-admin"}
        assert c.post(url, headers=auth, json={"ashby": ["../invalid"]}).status_code == 422
        assert c.post(url, headers=auth, json={"sources": []}).status_code == 200

    url = "https://jobs.ashbyhq.com/sample/123"
    listing = {"jobUrl": url, "title": "Machine Learning Engineer", "isListed": True, "descriptionPlain": "train models"}
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"jobs": [listing,
                     listing | {"jobUrl": url + "4", "isListed": False}]}))) as c:
        rows, ids = ashby("sample", c)
    assert ids == {"123"} and rows[0].description == "train models"
    run.run(session, rows, OfflineReader(), {"ashby": ids})
    job = session.query(main.CanonicalJob).one()
    assert job.status == "open"
    run.run(session, [], OfflineReader(), complete_boards={("ashby", "another"): set()})
    assert job.status == "open"
    run.run(session, [], OfflineReader(), complete_boards={("ashby", "sample"): set()})
    assert job.status == "closed"


def test_saved_pdf_keeps_links_and_explicit_description_only(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    pdf_path = tmp_path / "resume.pdf"
    pdf = Canvas(str(pdf_path))
    for i, line in enumerate(RESUME.splitlines()):
        pdf.drawString(50, 750 - i * 18, line)
    pdf.drawString(50, 555, "Museum portfolio")
    pdf.linkURL("https://example.org/portfolio", (50, 553, 135, 568))
    pdf.save()
    jd = "Conservation Technician\nResponsibilities\nCoordinate conservation work, record museum exhibits and document preservation workflows for collections."
    with client() as c:
        upload = c.post("/api/v1/resumes", files={"file": ("resume.pdf", pdf_path.read_bytes())}, data={"create_profile": "true"})
        assert upload.status_code == 200, upload.text
        h = {"X-User-Id": upload.json()["profile"]}
        d = c.post("/api/v1/tailor", headers=h, data={"use_saved_resume": "true"}, files={"jd_file": ("jd.txt", jd.encode())})
        assert d.status_code == 200, d.text
        out = d.json()
        assert out["mode"] == "targeted" and out["job"]["source"] == "description file" and not out["targets"]
        assert "https://example.org/portfolio" in pdf_uris(base64.b64decode(out["files"]["resume"]["pdf_base64"]))
        assert "Conservation Technician" in document(out, "report")
