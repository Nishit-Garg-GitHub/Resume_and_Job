"""Builds the sample inputs: a resume PDF in a common untailored layout (fictional person)
and a JD PDF from Infilect's real Indeed posting (fetched 6 Dec 2026).

    python samples/make_samples.py
"""
import json
from pathlib import Path

from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = Path(__file__).resolve().parent

RESUME = {
    "name": "Aarav Mehta",
    "contact": "Bengaluru, Karnataka | +91 98765 43210 | aarav.mehta@example.com | github.com/aarav-sample | linkedin.com/in/aarav-sample",
    "education": [("Deccan Institute of Technology, Pune", "Aug 2023 – May 2027", "B.E. in Computer Science; CGPA: 8.4/10", "")],
    "experience": [
        ("Kirana Ledger", "May 2025 – Jul 2025", "Backend Engineering Intern", "Pune", [
            "Worked on REST APIs in FastAPI and Postgres for invoice reconciliation, serving 40k requests a day",
            "Added Redis caching that cut p95 latency from 420 ms to 130 ms",
            "Responsible for writing database migrations and fixing production bugs reported by the support team"]),
        ("CampusLoop", "Jan 2026 – Mar 2026", "Full Stack Intern", "Remote", [
            "Shipped React and TypeScript dashboard features backed by Node.js endpoints",
            "Wrote Jest and Pytest tests; set up Docker-based CI on GitHub Actions",
            "Helped the team move slow report generation to background jobs on a task queue"]),
    ],
    "projects": [
        ("Shelfie | React Native, Firebase", "2024", ["Built a React Native app for tracking library books; 1.2k downloads on the Play Store"]),
        ("Queue-Lite | Python, Redis, Django", "2025", [
            "Built a Redis-backed job queue in Python with retries, dead-letter handling and a Django admin UI",
            "Load-tested to 2,000 jobs per minute on a single worker"]),
        ("LLM Notes Search | Python, OpenAI API, FAISS", "2025", [
            "Indexed 3,000 lecture notes with OpenAI embeddings and FAISS for semantic search",
            "Exposed a search endpoint and a small React UI for classmates"]),
    ],
    "skills": [("Languages", "Python, TypeScript, JavaScript, Java, SQL"), ("Frameworks", "FastAPI, Django, React, Node.js, Express"),
               ("Tools", "Postgres, Redis, Docker, Git, GitHub Actions, Linux, Firebase"),
               ("Coursework", "Data Structures and Algorithms, Operating Systems, DBMS, Computer Networks")],
    "achievements": ["Top 5% in CodeChef Starters 112 (rating 1820)", "Winner, DIT Hack Night 2025 (team of 3)"],
}

st = dict(
    name=ParagraphStyle("n", fontName="Times-Bold", fontSize=20, leading=24, alignment=1),
    contact=ParagraphStyle("c", fontName="Times-Roman", fontSize=9.5, leading=12, alignment=1),
    h=ParagraphStyle("h", fontName="Times-Bold", fontSize=11.5, leading=14, spaceBefore=8),
    b=ParagraphStyle("b", fontName="Times-Roman", fontSize=10, leading=12.5),
    bi=ParagraphStyle("bi", fontName="Times-Italic", fontSize=10, leading=12.5),
    bold=ParagraphStyle("bb", fontName="Times-Bold", fontSize=10, leading=12.5),
    right=ParagraphStyle("r", fontName="Times-Roman", fontSize=10, leading=12.5, alignment=TA_RIGHT),
    bullet=ParagraphStyle("bl", fontName="Times-Roman", fontSize=10, leading=12.5, leftIndent=12, bulletIndent=3),
)


def row(left, right, ls="bold", rs="right"):
    t = Table([[Paragraph(left, st[ls]), Paragraph(right, st[rs])]], colWidths=[125 * mm, 55 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def heading(t):
    return [Paragraph(t, st["h"]), HRFlowable(width="100%", thickness=0.6, spaceBefore=1, spaceAfter=3)]


def resume_pdf(path):
    r, f = RESUME, []
    f += [Paragraph(r["name"], st["name"]), Paragraph(r["contact"], st["contact"])]
    f += heading("EDUCATION")
    for inst, dates, deg, _ in r["education"]:
        f += [row(inst, dates), Paragraph(deg, st["bi"])]
    f += heading("EXPERIENCE")
    for org, dates, role, loc, bullets in r["experience"]:
        f += [row(org, dates), row(role, loc, "bi", "right")]
        f += [Paragraph(b, st["bullet"], bulletText="•") for b in bullets]
        f.append(Spacer(1, 3))
    f += heading("PROJECTS")
    for head, date, bullets in r["projects"]:
        f += [row(head, date)] + [Paragraph(b, st["bullet"], bulletText="•") for b in bullets]
    f += heading("TECHNICAL SKILLS")
    f += [Paragraph(f"<b>{c}:</b> {v}", st["b"]) for c, v in r["skills"]]
    f += heading("ACHIEVEMENTS")
    f += [Paragraph(a, st["bullet"], bulletText="•") for a in r["achievements"]]
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                      title="Aarav Mehta Resume").build(f)


def jd_pdf(path):
    snap = json.loads((HERE.parent / "backend/app/data/indeed_snapshot.json").read_text())
    j = next(x for x in snap["jobs"] if x["id"] == "JOBSEARCH_150")
    body = ParagraphStyle("jb", fontName="Helvetica", fontSize=10, leading=13)
    f = [Paragraph(f"<b>{j['title']}</b>", ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=15, leading=19)),
         Paragraph(f"{j['company']} · {j['location']} · posted {j['posted']} (Indeed)", body), Spacer(1, 8)]
    for line in j["desc"].split("\n"):
        f.append(Paragraph(line.replace("&", "&amp;").replace("●", "•") or "&nbsp;", body))
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                      title="Infilect - Full Stack Development Intern").build(f)


if __name__ == "__main__":
    resume_pdf(HERE / "sample_resume_aarav.pdf")
    jd_pdf(HERE / "sample_jd_infilect.pdf")
    print("wrote samples/sample_resume_aarav.pdf and samples/sample_jd_infilect.pdf")
