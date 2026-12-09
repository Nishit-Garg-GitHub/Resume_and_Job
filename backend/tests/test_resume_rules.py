"""The tailored resume: one page, links and dates kept, a job-specific summary, the resume's own skills section, nothing important lost."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.tailor import run
from app.tailor.atscheck import pdf_uris
from app.tailor.engine import build_summary, tailor
from app.tailor.jd import analyze
from app.tailor.pdftext import pdf_links, pdf_text
from app.tailor.resume_parse import parse

JD = """Full Stack Engineer Intern
Requirements
- TypeScript, React, Next.js, Node.js and PostgreSQL
- REST APIs, Redis queues, Docker, AWS
Nice to have: LangGraph, RAG, Kubernetes"""

LINES = [
    ("Asha Rao", None),
    ("+91 98765 43210 | asha@example.com | linkedin.com/in/asha-rao | github.com/asharao", None),
    ("SUMMARY", None),
    ("Full-stack developer focused on reliable backend systems and clean React interfaces.", None),
    ("TECHNICAL SKILLS", None),
    ("Languages: JavaScript (ES6+), TypeScript, Python", None),
    ("Frontend: Next.js 15, React.js, Tailwind CSS", None),
    ("Backend: Node.js, Express.js, Server-Sent Events (SSE)", None),
    ("Coursework: DBMS, Operating Systems", None),
    ("PROJECTS", None),
    ("MailFlow | GitHub | Project Link | Email Delivery Platform", None),
    ("• Built a cold email platform with a BullMQ and Redis queue sustaining 500 concurrent job submissions, with retries and a", None),
    ("Dead Letter Queue (5,000 threshold) for audit resilience.", None),
    ("• Designed PostgreSQL data models across 4 entities with 11 indexes.", None),
    ("Notes | GitHub | Study notes site", None),
    ("• Wrote a static site generator for course notes in Python.", None),
    ("EDUCATION", None),
    ("CMR Institute of Technology Bengaluru, India", None),
    ("Bachelor of Engineering, Electronics & Communication Engineering | CGPA: 8.04/10 Sep 2023 – Jun 2027 (Expected)", None),
    ("LEADERSHIP & EXPERIENCE", None),
    ("Chair, IEEE Student Branch Sep 2025 – Feb 2026", None),
    ("• Scaled branch membership 3.5x (30 -> 106 members) and organised a national project exhibition.", None),
]
LINKS = {  # (line index, anchor) -> url; the LinkedIn target differs from its text, as it often does
    (1, "asha@example.com"): "mailto:asha@example.com",
    (1, "linkedin.com/in/asha-rao"): "https://www.linkedin.com/in/asha-rao-12ab34/",
    (1, "github.com/asharao"): "https://github.com/asharao",
    (10, "GitHub"): "https://github.com/asharao/mailflow",
    (10, "Project Link"): "https://mailflow.example.app/",
    (14, "GitHub"): "https://github.com/asharao/notes",
}


def _pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = A4[1] - 50
    for i, (text, _) in enumerate(LINES):
        c.setFont("Helvetica", 8.5)
        c.drawString(40, y, text)
        for (li, anchor), url in LINKS.items():
            if li == i:
                x0 = 40 + c.stringWidth(text[:text.index(anchor)], "Helvetica", 8.5)
                c.linkURL(url, (x0, y - 2, x0 + c.stringWidth(anchor, "Helvetica", 8.5), y + 8), relative=0)
        y -= 14
    c.save()
    return buf.getvalue()


PDF = _pdf()


def test_links_are_read_with_their_words():
    got = {(l["anchor"], l["uri"]) for l in pdf_links(PDF)}
    assert ("linkedin.com/in/asha-rao", "https://www.linkedin.com/in/asha-rao-12ab34/") in got
    assert ("GitHub", "https://github.com/asharao/mailflow") in got and ("GitHub", "https://github.com/asharao/notes") in got


def test_every_link_stays_clickable_and_with_its_own_project():
    o = run(PDF, JD, company="Acme", role="Full Stack Engineer Intern", use_claude=False)
    assert set(LINKS.values()) <= set(pdf_uris(o.resume_pdf))
    assert any(ok and "All 6 links" in t for ok, t in o.check["items"])
    by_title = {e.title: e.links for e in o.result.resume.projects}
    assert by_title["MailFlow"]["GitHub"].endswith("/mailflow") and by_title["Notes"]["GitHub"].endswith("/notes")
    assert o.result.resume.links["linkedin.com/in/asha-rao"].endswith("asha-rao-12ab34/")


def test_saved_resume_text_reuses_the_pdfs_links():
    o = run(pdf_text(PDF), JD, company="Acme", role="Full Stack Engineer Intern", use_claude=False, links=pdf_links(PDF))
    assert set(LINKS.values()) <= set(pdf_uris(o.resume_pdf))


def test_one_page_with_every_date_and_bullet_kept():
    o = run(PDF, JD, company="Acme", role="Full Stack Engineer Intern", use_claude=False)
    text = o.check["text"]
    assert len(__import__("pypdf").PdfReader(io.BytesIO(o.resume_pdf)).pages) == 1 and o.result.dropped == []
    for d in ("Sep 2023 – Jun 2027", "Sep 2025 – Feb 2026"):
        assert d in text
    assert "Dead Letter Queue (5,000 threshold)" in text and "national project exhibition" in text
    assert any(ok and "dates kept" in t for ok, t in o.check["items"])


def test_wrapped_bullet_starting_with_a_capital_stays_one_bullet():
    r = parse(pdf_text(PDF))
    assert [p.title for p in r.projects] == ["MailFlow", "Notes"]
    assert r.projects[0].bullets[0].text.endswith("Dead Letter Queue (5,000 threshold) for audit resilience.")


def test_leadership_and_experience_is_read_as_roles():
    r = parse(pdf_text(PDF))
    assert [(e.title, e.org, e.dates) for e in r.experience] == [("Chair", "IEEE Student Branch", "Sep 2025 – Feb 2026")]
    assert len(r.education) == 1


def test_existing_summary_is_kept_and_made_job_specific():
    o = run(PDF, JD, company="Acme", role="Full Stack Engineer Intern", use_claude=False)
    s = o.result.resume.summary
    assert s.startswith("Full-stack developer focused on reliable backend systems and clean React interfaces.")
    assert "Applying for the Full Stack Engineer Intern role at Acme" in s
    assert "your summary, tailored" in o.result.summary_note


def test_missing_summary_is_written_from_the_resume_only():
    r = parse(pdf_text(PDF).replace("SUMMARY\nFull-stack developer focused on reliable backend systems and clean React interfaces.\n", ""))
    assert r.summary == ""
    res = tailor(r, analyze(JD, "Full Stack Engineer Intern", "Acme"))
    assert res.resume.summary.startswith("Electronics & Communication Engineering student (graduating 2027)")
    assert "Acme" in res.resume.summary and "no summary" in res.summary_note
    for absent in ("Kubernetes", "LangGraph", "AWS"):  # asked for, not in the resume
        assert absent not in res.resume.summary


class _Model:
    label = "fake"

    def __init__(self, text):
        self.text = text
        self.messages = self

    def create(self, **_):
        return type("M", (), {"content": [type("B", (), {"text": self.text})()]})()


def test_model_summary_is_used_only_if_it_adds_nothing():
    r = parse(pdf_text(PDF))
    jd = analyze(JD, "Full Stack Engineer Intern", "Acme")
    kws = {k.name: k for k in jd.keywords}
    good = "Full-stack developer building TypeScript, Next.js and Node.js apps with PostgreSQL and Redis queues, seeking the Full Stack Engineer Intern role at Acme."
    s, how = build_summary(r, jd, kws, {"TypeScript", "Next.js", "Node.js", "PostgreSQL", "Redis"}, r.summary, _Model(good), "m")
    assert s == good and "model" in how
    bad = "Full-stack developer with 3 years of Kubernetes and AWS experience shipping Next.js apps to 1M users at scale for Acme."
    s, how = build_summary(r, jd, kws, {"Next.js"}, r.summary, _Model(bad), "m")
    assert s != bad and "Kubernetes" not in s


def test_skills_keep_the_resumes_own_categories_and_wording():
    o = run(PDF, JD, company="Acme", role="Full Stack Engineer Intern", use_claude=False)
    sk = o.result.resume.skills
    assert {"Languages", "Frontend", "Backend", "Coursework"} <= set(sk)
    flat = [x for v in sk.values() for x in v]
    assert "JavaScript (ES6+)" in flat and "Next.js 15" in flat and "Server-Sent Events (SSE)" in flat
    assert sk["Coursework"] == ["DBMS", "Operating Systems"]  # job keywords never land in Coursework
    assert sk["Languages"][0] == "TypeScript"  # the job asks for it first
    assert not ({"Kubernetes", "LangGraph", "AWS", "Docker"} & set(flat))  # asked for, not shown: not added


def test_long_header_lines_wrap_instead_of_being_cut():
    long = "Asha\na@b.co | +91 98765 43210\nPROJECTS\nAtlas | " + ", ".join(f"Tool{i}" for i in range(40)) + "\n• Built a thing in Python.\n"
    o = run(long, JD, use_claude=False)
    assert "Tool39" in o.check["text"] and "…" not in o.check["text"]


def test_model_summary_cannot_invent_a_duration_in_words():
    r = parse(pdf_text(PDF))
    jd = analyze(JD, "Full Stack Engineer Intern", "Acme")
    kws = {k.name: k for k in jd.keywords}
    bad = "Electronics student with six months of full-stack development experience, building Node.js and PostgreSQL backends with Redis queues."
    s, how = build_summary(r, jd, kws, {"Node.js", "PostgreSQL", "Redis"}, r.summary, _Model(bad), "m")
    assert s != bad and "six months" not in s and "model" not in how  # the Chair role is not work experience


def test_title_and_company_from_a_pasted_paragraph():
    j = analyze("Full Stack Engineer Intern at Acme. Requirements: TypeScript, React and Node.js. You will ship weekly.")
    assert (j.title, j.company) == ("Full Stack Engineer Intern", "Acme")
    assert analyze("We are hiring engineers. You will build things with Python at scale.").title == "the role"
