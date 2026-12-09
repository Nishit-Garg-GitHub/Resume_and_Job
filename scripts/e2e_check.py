"""End-to-end smoke test: starts the API (which serves the built web app), drives it in Chrome.

Usage:  python scripts/e2e_check.py   (needs `pip install playwright` and a Chrome/Chromium)
Screenshots go to scripts/screens/.
"""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scripts" / "screens"
CHROME = os.getenv("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")


async def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    db = Path(tempfile.mkdtemp()) / "e2e.db"
    env = os.environ | {"DATABASE_URL": f"sqlite:///{db}", "LLM_PROVIDER": "offline"}
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=ROOT / "backend", env=env,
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
                urllib.request.urlopen("http://localhost:8000/api/v1/health", timeout=1)
                break
            except Exception:
                time.sleep(0.25)
        async with async_playwright() as p:
            b = await p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else await p.chromium.launch()
            pg = await b.new_page(viewport={"width": 1440, "height": 900})
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
            await pg.goto("http://localhost:8000/#picks")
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
            await pg.fill(".composer2 input", "I also know AWS from a college project")
            await pg.click(".composer2 .send")
            await pg.wait_for_selector(".claim button")
            expect("AWS" in await pg.locator(".claim").last.inner_text(), "chat proposes AWS instead of writing it")
            await pg.screenshot(path=str(OUT / "desktop_picks.png"))
            await pg.click(".claim button:has-text('Save as self-reported')")
            await pg.wait_for_selector(".claim.muted")
            await pg.click(".pick:has-text('TECELL')")
            await pg.wait_for_selector(".chat .sugg")
            expect(await pg.locator(".chat .msg").count() == 0, "TECELL chat starts empty (no bleed from Rubrik)")
            await pg.click(".toggle input")
            expect(await pg.locator(".pick").count() == 13, "13 jobs with set-aside shown")
            await pg.click(".pick:has-text('NGFO')")
            expect("paid to the company" in await pg.inner_text(".job"), "pay-to-work quote shown")
            await pg.goto("http://localhost:8000/#picks")
            await pg.wait_for_selector(".pick")
            await pg.click(".pick:has-text('Infilect')")
            await pg.click("a:has-text('Tailor my resume for this job')")
            await pg.wait_for_selector("text=from your picks")
            await pg.click("button:has-text('Tailor my resume')")
            await pg.wait_for_selector(".scores")
            score_text = await pg.inner_text(".scores")
            expect("→" in score_text, f"tailor: keyword score shown ({score_text.splitlines()[0]})")
            fails_txt = await pg.inner_text(".ats-fails") if await pg.locator(".ats-fails").count() else ""
            expect("Passed" in score_text or "Phone" in fails_txt, "tailor: ATS read-back passes or names what failed (demo resume has no phone)")
            expect(await pg.locator("a[download$='Resume_Infilect.pdf']").count() == 1, "tailor: resume PDF download offered")
            expect(await pg.locator("a[download*='Match_Report']").count() == 1, "tailor: match report download offered")
            before = score_text.splitlines()[0]
            await pg.click(".tailor .checks label:has-text('Celery') input")
            await pg.wait_for_function("b => document.querySelector('.scores b').innerText !== b", arg=before, timeout=10000)
            expect(await pg.locator("td:text-is('You confirmed it: added to Skills')").count() == 1, "tailor: confirmed skill re-run")
            await pg.screenshot(path=str(OUT / "desktop_tailor.png"), full_page=True)
            await pg.goto("http://localhost:8000/#profile")
            await pg.wait_for_selector(".sk")
            expect(await pg.locator(".sk.self_reported:has-text('AWS')").count() == 1, "AWS saved as self-reported")
            expect("Bengaluru, Karnataka" in await pg.inner_text("table"), "profile location with evidence")
            await pg.screenshot(path=str(OUT / "desktop_profile.png"), full_page=True)
            m = await b.new_page(viewport={"width": 390, "height": 844})
            m.on("pageerror", lambda e: errors.append("mobile " + str(e)))
            await m.goto("http://localhost:8000/#picks")
            await m.wait_for_selector(".pick")
            await m.screenshot(path=str(OUT / "phone_list.png"))
            await m.click(".pick:has-text('Infilect')")
            await m.wait_for_selector(".job h2")
            await m.screenshot(path=str(OUT / "phone_job.png"), full_page=True)
            expect(await m.evaluate("document.documentElement.scrollWidth") <= 390, "no sideways scroll on phone")
            h = await pg.request.get("http://localhost:8000/")
            expect("frame-ancestors 'none'" in h.headers.get("content-security-policy", ""), "web app sends CSP with frame-ancestors")
            expect(h.headers.get("x-frame-options") == "DENY", "web app sends X-Frame-Options")
            await b.close()
    finally:
        srv.terminate()
    expect(not errors, f"no browser errors {errors if errors else ''}")
    print(f"\n{'ALL PASSED' if not fails else str(len(fails)) + ' FAILED'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
