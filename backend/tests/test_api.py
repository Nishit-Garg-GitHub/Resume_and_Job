"""HTTP-level checks, including the two header problems found on app.tryelip.ai / alumini-api."""
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import SECURITY_HEADERS, app


class SnapshotDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 10)


@contextmanager
def client():
    with patch("app.main.date", SnapshotDate), patch("app.services.picks.date", SnapshotDate), TestClient(app) as c:
        assert c.post("/api/v1/session").status_code == 200
        yield c


def test_security_headers_on_every_response():
    with client() as c:
        for path in ("/api/v1/health", "/api/v1/me/inbox", "/api/v1/jobs/99999"):
            r = c.get(path)
            for k, v in SECURITY_HEADERS.items():
                assert r.headers.get(k) == v, (path, k)
            assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_cors_echoes_allowed_origin_with_credentials_never_wildcard():
    with client() as c:
        ok = c.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
        assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert ok.headers["access-control-allow-credentials"] == "true"
        bad = c.get("/api/v1/health", headers={"Origin": "https://evil.example"})
        assert "access-control-allow-origin" not in bad.headers
        pre = c.options("/api/v1/me/inbox", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
        assert pre.headers["access-control-allow-origin"] != "*"


def test_inbox_job_chat_and_claim_flow():
    with client() as c:
        ib = c.get("/api/v1/me/inbox").json()
        assert ib["shown"] == len(ib["picks"]) and ib["stages"][0]["count"] == 15
        jid = next(p["id"] for p in ib["picks"] if p["company"] == "Rubrik")
        job = c.get(f"/api/v1/jobs/{jid}").json()
        assert job["verdicts"] and all("quote" in v for v in job["verdicts"])
        th = c.post(f"/api/v1/jobs/{jid}/chat", json={"text": "I know GraphQL"}).json()
        claim = th["messages"][-1]["claims"][0]
        assert claim["item"] == "GraphQL"
        me = c.get("/api/v1/me").json()
        assert not any(f["field"] == "skill" and f["value"]["name"] == "GraphQL" for f in me["facts"])
        assert c.post(f"/api/v1/me/claims/{claim['id']}", json={"action": "save"}).json()["status"] == "saved"
        me = c.get("/api/v1/me").json()
        g = [f for f in me["facts"] if f["field"] == "skill" and f["value"]["name"] == "GraphQL"]
        assert g and g[0]["source"] == "self_reported"


def test_users_are_isolated():
    with client() as c:
        c.post("/api/v1/me/skills", json={"name": "Haskell"}, headers={"X-User-Id": "alice"})
        bob = c.get("/api/v1/me", headers={"X-User-Id": "bob"}).json()
        assert not any(f["value"].get("name") == "Haskell" for f in bob["facts"])


def test_resume_upload_text_and_validation():
    with client() as c:
        assert c.post("/api/v1/resumes", data={"text": "too short"}).status_code == 422
        text = open("app/data/sample_resume.txt").read()
        r = c.post("/api/v1/resumes", data={"text": text}, headers={"X-User-Id": "carol"}).json()
        assert r["skills"] >= 20 and r["dropped"] == []


def test_prefs_validation():
    with client() as c:
        assert c.patch("/api/v1/me/prefs", json={"min_pay_month": -5}).status_code == 422
        r = c.patch("/api/v1/me/prefs", json={"work_modes": ["remote", "teleport"]}, headers={"X-User-Id": "dan"}).json()
        assert r["work_modes"] == ["remote"]


def test_tailor_endpoint_with_pick_and_saved_resume():
    import base64

    with client() as c:
        ib = c.get("/api/v1/me/inbox").json()
        jid = next(p["id"] for p in ib["picks"] if p["company"] == "Infilect")
        r = c.post("/api/v1/tailor", data={"job_id": str(jid), "use_saved_resume": "true"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert base64.b64decode(d["files"]["resume"]["pdf_base64"])[:4] == b"%PDF"
        assert d["scores"]["after_exact"] >= d["scores"]["before_exact"]
        assert any(k["status"] == "missing" for k in d["keywords"])
        assert c.post("/api/v1/tailor", data={"jd_text": "short"}).status_code == 422


def test_tailor_endpoint_with_pdf_uploads():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "samples"
    with client() as c:
        files = {"resume": ("r.pdf", (root / "sample_resume_aarav.pdf").read_bytes(), "application/pdf"),
                 "jd_file": ("jd.pdf", (root / "sample_jd_infilect.pdf").read_bytes(), "application/pdf")}
        d = c.post("/api/v1/tailor", files=files, data={"company": "Infilect", "confirm": "Celery"}).json()
        assert d["files"]["resume"]["name"] == "Aarav_Mehta_Resume_Infilect.pdf"
        assert any(k["keyword"] == "Celery" and k["status"] == "confirmed" for k in d["keywords"])


def test_upload_wins_over_saved_resume_and_the_pdf_is_the_uploaded_persons():
    """The download must be the resume that was uploaded, never the one saved on the profile."""
    import base64
    from app.tailor.pdftext import pdf_text

    other = ("Priya Nair\nPune, India | priya.nair@example.com | +91 90000 11111\nEXPERIENCE\nBackend Intern — Zeta Labs, Pune | Jun 2025 – Aug 2025\n"
             "• Built REST APIs in Node.js and Express serving 2,000 requests per minute with MongoDB storage.\nSKILLS\nLanguages: JavaScript, Python\n")
    jd = "Backend Developer Intern. We use Node.js, Express, MongoDB and Git. You will build REST APIs and write tests. " * 2
    with client() as c:
        saved = c.get("/api/v1/me").json()
        d = c.post("/api/v1/tailor", files={"resume": ("priya.txt", other.encode(), "text/plain")}, data={"jd_text": jd}).json()
        assert d["candidate"] == "Priya Nair" and d["source"] == {"kind": "upload", "name": "priya.txt"}
        text = pdf_text(base64.b64decode(d["files"]["resume"]["pdf_base64"]))
        assert "Priya Nair" in text and "Zeta Labs" in text
        assert d["files"]["resume"]["name"].startswith("Priya_Nair_Resume")
        # and with nothing uploaded, the profile's resume is used and says so
        d2 = c.post("/api/v1/tailor", data={"jd_text": jd, "use_saved_resume": "true"}).json()
        assert d2["source"]["kind"] == "profile" and d2["candidate"] != "Priya Nair"


def test_sample_profile_is_separate_and_never_replaces_another_profile():
    with client() as c:
        before = [f["value"].get("value") for f in c.get("/api/v1/me", headers={"X-User-Id": "mine"}).json()["facts"] if f["field"] == "name"]
        r = c.post("/api/v1/me/sample", headers={"X-User-Id": "sample"})
        assert r.status_code == 200 and r.json()["skills"] > 5
        names = lambda uid: [f["value"].get("value") for f in c.get("/api/v1/me", headers={"X-User-Id": uid}).json()["facts"] if f["field"] == "name"]
        assert names("sample") == ["Aarav Mehta"]
        assert names("mine") == before  # untouched
        assert "Aarav" in c.get("/api/v1/sample/resume").text


def test_tailor_with_only_a_resume_targets_the_best_real_picks():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "samples"
    with client() as c:
        d = c.post("/api/v1/tailor", files={"resume": ("r.pdf", (root / "sample_resume_aarav.pdf").read_bytes(), "application/pdf")}).json()
        assert d["targets"] and all(t["score"] is not None for t in d["targets"])
        assert d["job"]["id"] == d["targets"][0]["id"] and d["mode"] == "targeted"
        assert d["files"]["resume"]["name"].startswith("Aarav_Mehta_Resume_")
        assert "Aarav Mehta" in d["tailored_text"] and "Applying for the the role" not in d["summary"]
        # A direct tailoring upload does not change the active profile.
        assert c.get("/api/v1/me/inbox").status_code == 200


def test_parallel_first_requests_for_a_new_user():
    """The app's first page load sends /me and /inbox at once; both must succeed for a brand-new user."""
    from concurrent.futures import ThreadPoolExecutor

    h = {"X-User-Id": "brand-new-parallel"}
    with client() as c, ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(lambda path: c.get(path, headers=h), ["/api/v1/me", "/api/v1/me/inbox", "/api/v1/me", "/api/v1/me/inbox"]))
    assert [r.status_code for r in rs] == [200, 200, 200, 200]
    assert rs[0].json()["has_resume"] is False


def test_tailoring_for_one_job_says_what_changed_for_it():
    """Per-job tailoring reports the job, which projects were kept (with the job's keywords each shows) and which were left out."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "samples"
    with client() as c:
        ib = c.get("/api/v1/me/inbox").json()
        p = next(p for p in ib["picks"] if p["company"] == "Infilect")
        d = c.post("/api/v1/tailor", files={"resume": ("r.pdf", (root / "sample_resume_aarav.pdf").read_bytes(), "application/pdf")},
                   data={"job_id": str(p["id"])}).json()
        assert d["job"] == {"id": p["id"], "title": p["title"], "company": "Infilect"}
        kept = [x for x in d["projects"] if x["kept"]]
        assert 1 <= len(kept) <= 3 and any(x["matches"] for x in kept)
        assert all(m in {k["keyword"] for k in d["keywords"]} for x in kept for m in x["matches"])  # only the job's own keywords
        assert d["targets"] == []


def test_tailor_for_a_pasted_job_link_or_text(monkeypatch):
    from pathlib import Path

    from app.tailor import joblink

    long = ("Backend Intern at Acme. You will build REST APIs with Python, FastAPI and PostgreSQL, write Pytest tests, "
            "use Docker and Redis, and ship through GitHub Actions. ") * 3
    monkeypatch.setattr(joblink, "fetch", lambda url: joblink.Posting(url, "Backend Intern", "Acme", "Pune", long, "page (JobPosting data)"))
    root = Path(__file__).resolve().parents[2] / "samples"
    resume = {"resume": ("r.pdf", (root / "sample_resume_aarav.pdf").read_bytes(), "application/pdf")}
    with client() as c:
        d = c.post("/api/v1/tailor", files=resume, data={"job_url": "https://careers.acme.example/jobs/42"}).json()
        assert d["job"]["title"] == "Backend Intern" and d["job"]["company"] == "Acme" and d["job"]["url"] == "https://careers.acme.example/jobs/42"
        assert d["targets"] == [] and any(k["status"] == "present" for k in d["keywords"])
        d2 = c.post("/api/v1/tailor", files=resume, data={"jd_text": long}).json()
        assert d2["job"]["source"] == "pasted text" and d2["job"]["url"] is None

    def refuse(url):
        raise joblink.JobLinkError("LinkedIn doesn't allow apps to read its pages automatically")
    monkeypatch.setattr(joblink, "fetch", refuse)
    with client() as c:
        r = c.post("/api/v1/tailor", files=resume, data={"job_url": "https://www.linkedin.com/jobs/view/1"})
        assert r.status_code == 422 and "LinkedIn" in r.json()["detail"]
