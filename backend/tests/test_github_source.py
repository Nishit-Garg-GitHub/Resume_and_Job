"""The GitHub jobs source: parsing the list, grounding the years line, ATS detection, liveness. No network."""
from app.llm.offline import OfflineReader
from app.pipeline.sources import github_india as g
from app.pipeline.verify import verify_listing

MD = """# Tech jobs in India: 0 to 2 years
- Generated 2026-12-07 07:42 UTC (2026-12-07 13:12 IST). Roles that close are removed at each run.

## Backend Engineering

| Company | Role (years asked) | Apply | Location | First posted |
| --- | --- | --- | --- | --- |
| [Entrata](https://www.asaitech.in/companies/entrata-jobs?utm=x) | [Software Engineer - (PHP, Node.js & React)](https://www.asaitech.in/jobs/7e3697a5-4ed7-4f19-a73c-ee3637adee91/software-engineer?utm=x) (2+ yrs) | [Apply](https://jobs.lever.co/entrata/7e3697a5-4ed7-4f19-a73c-ee3637adee91) | Pune | 2026-09-09 (reopened 2026-12-02) |
| Convin | [Backend Intern](https://www.asaitech.in/jobs/convin_155671/backend-intern?utm=x) (0-1 yrs) | [Apply](https://convin.keka.com/careers/jobdetails/155671) | Bengaluru | 2026-11-27 |
| Acme | [Junior Developer](https://www.asaitech.in/jobs/acme_1/junior-developer) (Entry level) | [Apply](https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/Pune/Junior-Developer_R1) | Pune | 2026-12-03 |
"""


def test_parse_rows_dates_years_and_generated_stamp():
    rows, gen = g.parse(MD)
    assert gen == "2026-12-07 07:42 UTC" and len(rows) == 3
    a, b, c = rows
    assert (a["company"], a["title"], a["years"], a["first_posted"], a["reopened"], a["family"]) == ("Entrata", "Software Engineer - (PHP, Node.js & React)", "2+ yrs", "2026-09-09", "2026-12-02", "Backend Engineering")
    assert b["company"] == "Convin" and b["years"] == "0-1 yrs" and b["apply_url"].startswith("https://convin.keka.com")
    assert c["level"] == "Entry level" and c["years"] is None


def test_ats_detection():
    assert g._ats("https://jobs.lever.co/entrata/7e3697a5-4ed7-4f19-a73c-ee3637adee91") == ("lever", "entrata", "7e3697a5-4ed7-4f19-a73c-ee3637adee91")
    assert g._ats("https://job-boards.greenhouse.io/acme/jobs/12345")[0] == "greenhouse"
    assert g._ats("https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/Pune/Junior-Developer_R1") == ("workday", "acme.wd3|Careers", "job/Pune/Junior-Developer_R1")
    assert g._ats("https://convin.keka.com/careers/jobdetails/155671") is None


def test_years_become_a_quoted_requirement_the_reader_grounds():
    import httpx
    with httpx.Client() as c:
        jobs = g.load(c, text=MD, enrich=False)
    by = {j.company: j for j in jobs}
    assert by["Entrata"].posted_on.isoformat() == "2026-09-09" and by["Entrata"].source == "github_india"
    req = OfflineReader().extract_requirements(by["Entrata"].title, "Entrata", "Pune", by["Entrata"].description)["reqs"]
    exp = [r for r in req if r["kind"] == "experience"]
    assert exp and exp[0]["params"]["min_years"] == 2 and "2+ years" in exp[0]["quote"]
    assert "not available to this app" in by["Convin"].description  # honest about not having the posting text
    r2 = OfflineReader().extract_requirements("Backend Intern", "Convin", "Bengaluru", by["Convin"].description)["reqs"]
    todo = [x for x in r2 if x["kind"] == "other" and "weren't read" in x["label"]]
    assert todo and todo[0]["hard"] and todo[0]["quote"] in by["Convin"].description  # surfaces as "to check", never as "no requirements"
    assert "Entry level" not in by["Acme"].description  # the list's default bucket is not a promise


def test_liveness_uses_the_employer_board_when_it_has_one():
    gone = verify_listing("github_india", "https://x", {"ats": "lever", "ats_status": "closed", "generated": "t"})
    assert gone.status == "closed" and "lever" in gone.note
    ok = verify_listing("github_india", "https://x", {"ats": "lever", "ats_status": "open", "generated": "2026-12-07 07:42 UTC"})
    assert ok.status == "open" and "Confirmed on the employer's lever job board" in ok.note
    listed = verify_listing("github_india", "https://x", {"ats": None, "ats_status": "unknown", "generated": "2026-12-07 07:42 UTC"})
    assert listed.status == "unknown" and "india-tech-jobs" in listed.note


def test_senior_titles_are_screened_even_when_the_list_says_entry_level():
    r = OfflineReader()
    desc = "Senior Software Engineer I at American Express\nLocation: Bengaluru\n\n(The employer's posting text was not available to this app.)"
    reqs = r.extract_requirements("Senior Software Engineer I", "American Express", "Bengaluru", desc)["reqs"]
    e = [x for x in reqs if x["kind"] == "experience"]
    assert e and e[0]["params"]["min_years"] == 3 and e[0]["params"]["inferred"] and e[0]["quote"] in desc
    # an explicit years statement wins; the title is not used to guess
    d2 = "Lead Engineer at X\nExperience asked: 1-2 years"
    e2 = [x for x in r.extract_requirements("Lead Engineer", "X", "Pune", d2)["reqs"] if x["kind"] == "experience"]
    assert len(e2) == 1 and e2[0]["params"]["min_years"] == 1
