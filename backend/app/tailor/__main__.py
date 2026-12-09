"""Command line:

    python -m app.tailor RESUME.pdf JD.pdf [--company Infilect] [--role "Full Stack Intern"]
                         [--confirm "Celery, Docker"] [--pages 1] [--out ./out]

JD can be PDF, DOCX or text. The configured Groq or Anthropic provider proposes and reviews
rewrites. Without a provider, the engine uses evidence-based text restructuring.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import run


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.tailor", description="Tailor a resume to a job description (PDF in, PDF out).")
    ap.add_argument("resume")
    ap.add_argument("jd")
    ap.add_argument("--company", default="")
    ap.add_argument("--role", default="")
    ap.add_argument("--confirm", default="", help="comma-separated skills you genuinely have that the resume doesn't show")
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--out", default=".")
    ap.add_argument("--compact", action="store_true", help="Use the previous compact layout with disclosed omissions")
    ap.add_argument("--offline", action="store_true", help="Use deterministic writing without API calls")
    a = ap.parse_args()
    rp, jp = Path(a.resume), Path(a.jd)
    jd = jp.read_bytes()
    if jp.suffix.lower() == ".docx":
        from .docx import docx_text

        jd = docx_text(jd)
    out = run(rp.read_bytes(), jd, company=a.company, role=a.role,
              confirmed=[x.strip() for x in a.confirm.split(",") if x.strip()], max_pages=a.pages,
              resume_filename=rp.name, jd_filename=jp.name, preserve_content=not a.compact, use_claude=not a.offline)
    d = Path(a.out)
    d.mkdir(parents=True, exist_ok=True)
    (d / out.resume_name).write_bytes(out.resume_pdf)
    (d / out.report_name).write_bytes(out.report_pdf)
    s = out.scores
    print(f"Tailored resume: {d / out.resume_name}")
    print(f"Match report:    {d / out.report_name}")
    if out.result.execution:
        execution = out.result.execution
        print(f"Writing provider: {execution['provider_used']}. Substantive rewrites: {execution['substantive_changes']}/{len(out.result.decisions)}")
        if execution["fallback_reason"]:
            print(execution["fallback_reason"])
    print(f"Keyword match (exact wording): {s['before_exact']:.0f}% -> {s['after_exact']:.0f}%")
    print(f"Required keywords present:     {s['before_req'][0]}/{s['before_req'][1]} -> {s['after_req'][0]}/{s['after_req'][1]}")
    gaps = [x.kw.surface for x in out.result.statuses if x.status == "missing" and not x.kw.soft]
    if gaps:
        print("Missing (add with --confirm only if true): " + ", ".join(gaps))
    print("ATS read-back check: " + ("passed" if out.check["passed"] else "see report"))


if __name__ == "__main__":
    main()
