"""Resume tailoring: resume PDF + job description -> tailored ATS-friendly resume PDF + match report PDF.

    from app.tailor import run
    out = run(resume_bytes, jd_bytes_or_text, company="Infilect", role="Full Stack Development Intern", confirmed=["Celery"])
    out["resume_pdf"], out["report_pdf"], out["summary"]
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from . import atscheck, render
from .engine import TailorResult, tailor
from .intelligence import Writer
from .jd import analyze
from . import links as links_mod
from .pdftext import clean, pdf_links, read_any
from .resume_parse import parse


@dataclass
class Output:
    resume_pdf: bytes
    report_pdf: bytes
    resume_name: str
    report_name: str
    result: TailorResult
    scores: dict
    check: dict


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:40] or "Resume"


def _claude():
    """The optional model for bullet rewrites: Claude or Groq, from the same LLM_PROVIDER switch as the rest of the app."""
    from .. import config  # noqa: F401  (loads .env so the CLI sees the same keys as the server)

    provider = os.getenv("LLM_PROVIDER")
    if provider == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
        import anthropic

        return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"]), os.getenv("LLM_MODEL", "claude-sonnet-5-5")
    if provider == "groq" and os.getenv("GROQ_API_KEY"):
        from ..llm.groq_reader import GroqClient

        model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        return GroqClient(model, os.environ["GROQ_API_KEY"]), model
    return None, ""


def _writers(configured: str) -> list[Writer]:
    if configured not in {"anthropic", "groq"}:
        return []
    providers = [configured, "groq" if configured == "anthropic" else "anthropic"]
    ready = []
    for provider in providers:
        if provider == "groq" and (key := os.getenv("GROQ_API_KEY")):
            from ..llm.groq_reader import GroqClient

            model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
            ready.append(Writer(GroqClient(model, key, timeout=16, tries=1), provider, model))
        elif provider == "anthropic" and (key := os.getenv("ANTHROPIC_API_KEY")):
            import anthropic

            model = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
            ready.append(Writer(anthropic.Anthropic(api_key=key, max_retries=0, timeout=16), provider, model))
    return ready


def run(resume: bytes | str, jd: bytes | str | None, company: str = "", role: str = "", confirmed: list[str] | None = None,
        max_pages: int = 1, resume_filename: str = "resume.pdf", jd_filename: str = "jd.pdf", use_claude: bool | None = None,
        links: list[dict] | None = None, preserve_content: bool = False, overrides: dict[str, str] | None = None,
        regenerate: str | None = None, prior: dict | None = None) -> Output:
    """`links`: the clickable links of the resume's original PDF, when the resume is given as text (a saved profile)."""
    resume_text = read_any(resume, resume_filename) if isinstance(resume, (bytes, bytearray)) else clean(resume)
    jd_text = read_any(jd, jd_filename) if isinstance(jd, (bytes, bytearray)) else clean(jd or "")
    original = parse(resume_text)
    if isinstance(resume, (bytes, bytearray)) and bytes(resume[:4]) == b"%PDF":
        links_mod.assign(original, pdf_links(bytes(resume)))  # clickable links go back on the same words
    elif links:
        links_mod.assign(original, links)
    general = jd is None
    job = analyze(jd_text, title="General resume optimization" if general else role, company="" if general else company)
    client, model = _claude() if use_claude is not False and not general and not preserve_content else (None, "")
    configured = os.getenv("LLM_PROVIDER", "offline") if use_claude is not False else "offline"
    writers = _writers(configured) if preserve_content and not general else []
    res = tailor(original, job, confirmed=None if general else confirmed, claude=client, model=model,
                 preserve_content=preserve_content, general=general, writers=writers, configured_provider=configured,
                 overrides=overrides, regenerate=regenerate, prior=prior)
    tag = _slug("General" if general else company or ("Tailored" if job.title == "the role" else job.title))
    names = {"resume": f"{_slug(original.name)}_Resume_{tag}.pdf", "report": f"{_slug(original.name)}_Match_Report_{tag}.pdf"}
    pdf, pages = render.resume_pdf(res.resume, max_pages=max_pages, dropped=res.dropped, preserve_content=preserve_content)
    if preserve_content and original.source_links:
        got = set(atscheck.pdf_uris(pdf))
        missing = {link["uri"]: link["anchor"] for link in original.source_links if link["uri"] not in got}
        if missing:
            for i, (uri, anchor) in enumerate(missing.items(), 1):
                label = f"{anchor or 'Original hyperlink'} ({i})"
                res.resume.other.setdefault("Additional links", []).append(label)
                res.resume.line_links[label] = {label: uri}
            pdf, pages = render.resume_pdf(res.resume, max_pages=max_pages, preserve_content=True)
    chk = atscheck.check(pdf, res.resume, job, pages, max_pages, names["resume"], original=original)
    chk["pages"] = pages
    before, after = atscheck.coverage(resume_text, job), atscheck.coverage(chk["text"], job)
    scores = {"before_exact": before["exact"], "after_exact": after["exact"], "before_any": before["any"], "after_any": after["any"],
              "before_req": before["req"], "after_req": after["req"]}
    report = render.report_pdf(res, scores, chk, names, general=general)
    return Output(pdf, report, names["resume"], names["report"], res, scores, chk)
