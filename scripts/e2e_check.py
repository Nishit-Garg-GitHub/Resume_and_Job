"""End-to-end smoke test: starts the API (which serves the built web app), drives it in Chrome.

Usage:  python scripts/e2e_check.py   (needs `pip install playwright` and a Chrome/Chromium)
Screenshots go to scripts/screens/.
"""
import asyncio
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.async_api import async_playwright
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.getenv("E2E_OUTPUT", str(ROOT / "scripts" / "screens")))
CHROME = os.getenv("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")


async def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp())
    db = work / "e2e.db"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    demo_clock = (
        "from datetime import date; import uvicorn; from app import main; "
        "DemoDate = type('DemoDate', (date,), {'today': classmethod(lambda cls: cls(2026, 12, 10))}); "
        "main.date = main.picks_svc.date = DemoDate; "
        f"uvicorn.run(main.app, host='127.0.0.1', port={port})"
    )
    env = os.environ | {"DATABASE_URL": f"sqlite:///{db}", "LLM_PROVIDER": "offline"}
    srv = subprocess.Popen([sys.executable, "-c", demo_clock], cwd=ROOT / "backend", env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    errors: list[str] = []
    fails: list[str] = []

    def expect(cond, what):
        print(("PASS " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    try:
        for _ in range(40):
            try:
                import urllib.request
                urllib.request.urlopen(base + "/api/v1/health", timeout=1)
                break
            except Exception:
                time.sleep(0.25)
        else:
            raise RuntimeError("The test API did not start.")
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else await p.chromium.launch()
            pg = await b.new_page(viewport={"width": 1440, "height": 900})
            pg.set_default_timeout(10000)
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("console", lambda m: m.type == "error" and "503" not in m.text and errors.append(m.text))
            await pg.goto(base + "/#picks")
            await pg.wait_for_selector(".pick")
            expect(await pg.locator(".pick").count() == 6, "6 picks shown")
            expect("6 you can apply to" in await pg.inner_text(".pane-head"), "headline counts picks")
            await pg.click(".funnel-row")
            expect("Merkle Science" in await pg.inner_text(".fdetail"), "funnel names removed listings")
            await pg.click(".pick:has-text('Rubrik')")
            await pg.wait_for_selector(".req")
            expect("CGPA 8 and above" in await pg.inner_text(".job"), "Rubrik shows quoted CGPA requirement")
            await pg.click(".sugg button:has-text('Is this remote?')")
            await pg.wait_for_selector(".msg.a .src")
            expect("onsite" in await pg.locator(".msg.a").last.inner_text(), "chat answers work mode from structured field")
            await pg.get_by_label("Question about Rubrik").fill("I know GraphQL from a college project")
            await pg.locator(".chat").get_by_role("button", name="Send").click()
            await pg.wait_for_selector(".claim button")
            expect("GraphQL" in await pg.locator(".claim").last.inner_text(), "chat proposes GraphQL as a profile fact")
            await pg.screenshot(path=str(OUT / "desktop_picks.png"))
            await pg.click(".claim button:has-text('Save as self-reported')")
            await pg.wait_for_selector(".claim.muted")
            await pg.get_by_role("button", name="Back to your picks").click()
            await pg.click(".pick:has-text('TECELL')")
            await pg.wait_for_selector(".chat .sugg")
            expect(await pg.locator(".chat .msg").count() == 0, "TECELL chat starts empty (no bleed from Rubrik)")
            await pg.get_by_role("button", name="Back to your picks").click()
            await pg.click(".toggle input")
            expect(await pg.locator(".pick").count() == 13, "13 jobs with set-aside shown")
            await pg.click(".pick:has-text('NGFO')")
            expect("paid to the company" in await pg.inner_text(".job"), "pay-to-work quote shown")
            await pg.get_by_role("button", name="Back to your picks").click()
            await pg.wait_for_selector(".pick")
            await pg.click(".pick:has-text('Infilect')")
            await pg.click("a:has-text('Tailor my resume for this job')")
            card = pg.locator(".tcard").first
            await card.wait_for(timeout=20000)
            expect("Infilect" in await card.inner_text(), "selected job produces an Infilect-only result")

            async def download(link):
                async with pg.expect_download() as pending:
                    await link.click()
                file = await pending.value
                path = work / file.suggested_filename
                await file.save_as(path)
                pages = PdfReader(path).pages
                return "\n".join(page.extract_text() for page in pages), pages

            text, _ = await download(card.get_by_role("link", name="Download PDF"))
            report, _ = await download(card.get_by_role("link", name="Match report"))
            expect("Aarav Mehta" in text and "Infilect" in report, "selected job resume and match report PDFs download and parse")
            await pg.screenshot(path=str(OUT / "desktop_tailor.png"), full_page=True)
            facts = await (await pg.request.get(base + "/api/v1/me")).json()
            expect(any(f["value"].get("name") == "GraphQL" and f["source"] == "self_reported" for f in facts["facts"]),
                   "GraphQL persists as self-reported after tailoring")

            resume = work / "mira.pdf"
            pdf = Canvas(str(resume))
            lines = ["Mira D'Souza", "Pune, India | mira@example.com | +91 90000 12345", "EXPERIENCE",
                     "Conservation Technician | Urban Museum | May 2022 - Jun 2025",
                     "- Catalogued 731 ceramic artifacts and restored 38 terracotta vessels.",
                     "- Authored preservation guidelines and trained 12 museum volunteers.",
                     "ACHIEVEMENTS", "- Heritage Preservation Award in 2025.", "Museum portfolio"]
            for i, line in enumerate(lines):
                pdf.drawString(50, 750 - i * 18, line)
            pdf.linkURL("https://example.org/portfolio", (50, 603, 135, 616))
            pdf.save()

            async def fail_once(route):
                await route.fulfill(status=503, content_type="application/json", body='{"detail":"Temporary tailoring error"}')

            await pg.route("**/api/v1/tailor", fail_once, times=1)
            await pg.get_by_label("Resume file").set_input_files(resume)
            await pg.get_by_text("Temporary tailoring error", exact=True).wait_for()
            await pg.get_by_role("button", name="Profile: Mira D'Souza").wait_for()
            expect(await pg.locator(".pick").count() == 0, "new candidate activated despite a tailoring error")
            await pg.get_by_role("button", name="Retry", exact=True).click()
            general = pg.locator(".tcard").filter(has_text="general resume optimization")
            await general.wait_for(timeout=20000)
            expect("No suitable job found" in await general.inner_text(), "automatic fallback explains why no job was selected")
            general_resume, pages = await download(general.get_by_role("link", name="Download PDF"))
            general_report, _ = await download(general.get_by_role("link", name="Match report"))
            uris = {str(annotation.get_object().get("/A", {}).get("/URI")) for page in pages for annotation in page.get("/Annots", [])}
            expect("731 ceramic artifacts" in general_resume and "May 2022 - Jun 2025" in general_resume and "2025" in general_resume,
                   "general PDF retains metrics and dates")
            expect("https://example.org/portfolio" in uris and "General resume optimization" in general_report,
                   "general PDF keeps the hyperlink and its report is labeled")

            jd = work / "description.txt"
            jd.write_text("Conservation Technician\nResponsibilities\nCatalog museum ceramics and document preservation workflows. Coordinate conservation with museum staff and track artifacts.", encoding="utf-8")
            await pg.get_by_role("button", name="Actions").click()
            async with pg.expect_file_chooser() as chooser:
                await pg.get_by_role("menuitem", name="Upload a job description").click()
            await (await chooser.value).set_files(jd)
            targeted = pg.locator(".tcard").filter(has_text="tailored for Conservation Technician")
            await targeted.wait_for(timeout=20000)
            text, _ = await download(targeted.get_by_role("link", name="Download PDF"))
            report, _ = await download(targeted.get_by_role("link", name="Match report"))
            expect("Mira D'Souza" in text and "Conservation Technician" in report, "uploaded job description produces both targeted PDFs")
            await pg.get_by_role("button", name="Profile: Mira D'Souza").click()
            await pg.get_by_role("menuitem", name="Saved profile").click()
            await pg.get_by_role("button", name="Profile: Aarav Mehta").wait_for()
            m = await b.new_page(viewport={"width": 390, "height": 844})
            m.on("pageerror", lambda e: errors.append("mobile " + str(e)))
            await m.goto(base + "/#picks")
            await m.get_by_role("tab", name=re.compile(r"^Picks")).click()
            await m.wait_for_selector(".pick")
            await m.screenshot(path=str(OUT / "phone_list.png"))
            await m.click(".pick:has-text('Infilect')")
            await m.wait_for_selector(".job h2")
            await m.screenshot(path=str(OUT / "phone_job.png"), full_page=True)
            expect(await m.evaluate("document.documentElement.scrollWidth") <= 390, "no sideways scroll on phone")
            h = await pg.request.get(base + "/")
            expect("frame-ancestors 'none'" in h.headers.get("content-security-policy", ""), "web app sends CSP with frame-ancestors")
            expect(h.headers.get("x-frame-options") == "DENY", "web app sends X-Frame-Options")
            await b.close()
    finally:
        srv.terminate()
        srv.wait(timeout=10)
    expect(not errors, f"no browser errors {errors if errors else ''}")
    print(f"\n{'ALL PASSED' if not fails else str(len(fails)) + ' FAILED'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
