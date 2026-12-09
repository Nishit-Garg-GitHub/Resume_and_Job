# Verified Picks

A working rebuild of the job-matching core of [Elip](https://tryelip.ai), written after a hands-on teardown of the product.
Same workspace layout and API shape as Elip (picks inbox → job pane → "Ask about this job"), with a pipeline that
only shows a job when it is **one card per opening, still open, safe, within your pay and work mode, and you meet what
it asks**. Each of those checks shows the posting's own words.

> Concept by Nishit. Not affiliated with or endorsed by Elip. It ships with real Indeed listings fetched on
> 6 Dec 2026 and a fictional sample candidate (Aarav Mehta).

![Picks workspace](scripts/screens/desktop_picks.png)

## Run it

```bash
make install        # pip + npm
make build          # builds the web app into frontend/dist
make run            # http://localhost:8000  (API + web app, one origin)
```

Development with hot reload: `make dev-api` in one terminal, `make dev-web` in another, then open http://localhost:5173.
Docker: `docker compose up --build`, then open http://localhost:8000.

### Windows PowerShell

Run from the project directory with Python 3.12 and Node.js 22.12 or newer available on PATH. Keep the virtual environment, npm cache, and temporary files on the same drive as the project.

```powershell
$repo = (Get-Location).Path
$env:TEMP = (New-Item -ItemType Directory -Force (Join-Path $repo '.local-run\tmp')).FullName
$env:TMP = $env:TEMP
$env:npm_config_cache = Join-Path $repo '.npm-cache'

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-cache-dir -r backend\requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open [the workspace](http://127.0.0.1:8000/#picks). To restart after setup, rerun the first four lines and the final command from the project directory. For frontend hot reload, keep FastAPI running and run `npm.cmd --prefix frontend run dev` in a second terminal.

If port 8000 is in use, choose another port when starting Uvicorn and open the same port in your browser. For hot reload, set `$env:VITE_API_PROXY_TARGET = 'http://127.0.0.1:8001'` in the Vite terminal if you started Uvicorn on port 8001.

On first start the API creates `backend/verified_picks.db`, loads the 15-listing Indeed snapshot and reads the
sample resume for the `demo` user. Upload your own resume under **Profile**.

### Using Claude instead of the offline reader

```bash
export LLM_PROVIDER=anthropic
export ANTHROPIC_API_KEY=sk-ant-...
export LLM_MODEL=claude-sonnet-5-5      # any Claude model id
```

With no key, `LLM_PROVIDER=offline` (the default) uses a deterministic rule-based reader with the same contract.
Either way the output is **quote-grounded**: a resume field or job requirement is dropped unless its evidence is
verbatim in the source.

## Measured against Elip (6 Dec 2026, same resume, same day)

Checked by running both on one real resume (a 1-page, 4th-year student resume with 2 internships). Details: [docs/ELIP_LIVE_TEARDOWN.md](docs/ELIP_LIVE_TEARDOWN.md).

| | Elip (live) | Verified Picks |
|---|---|---|
| Skills read from the resume | 10 | **67**, each with the words it came from |
| Location | wrong city | the header's own "City, Country" |
| Company name | a legal name that isn't in the resume | exactly as written |
| Bio | invented | none; nothing is written that isn't in the resume |
| Year of study ("4th Year") | lost | kept, so "fourth-year only" postings can be checked |
| Resume typo ("QLoFA") | copied silently | flagged: "looks like a typo for QLoRA" |
| 1–3 years role for a fresher | "Strong fit" | "Check 1 thing": all 13 months are internships |
| Job typed from "internship or project experience" | Engineer roles shown as internships | type comes from the title and header only |
| "Electronic Arts (EA)" vs "Electronic Arts" | listed twice | one card |
| Match reason names a skill the posting never asks for | yes | not possible: skills come from the posting text |

Not measured: Elip's ranking quality, and applies per pick (that needs real users). Claude mode (`LLM_PROVIDER=anthropic`) merges Claude with the rules and
falls back to the rules if the API fails; it is covered by fake-client tests, not tried live without an API key.

## Resume tailoring

The tailoring workspace accepts an original resume and a target job from Picks, pasted text, a supported employer URL, or a PDF,
DOCX, or TXT job description. It can also optimize a resume generally. Generate a tailored PDF and a match report, then review
individual bullet decisions before downloading. Custom edits are checked again against the original bullet.

```bash
cd backend && python -m app.tailor ../samples/sample_resume_aarav.pdf ../samples/sample_jd_infilect.pdf --company Infilect --out ../samples/out
```

With `LLM_PROVIDER=groq` or `anthropic`, the configured provider writes and reviews batched proposals. Another provider with
configured credentials can serve as a fallback. The report labels deterministic output, records provider and review details,
and explains retained bullets. Keyword coverage measures overlap with the posting. [Tailoring details](docs/TAILORING.md)

Master chat saves and activates a separate profile from the original PDF or text resume before requesting a tailored version.
Picks use that original resume. Use the avatar to switch between profiles created in the same browser session.
Automatic tailoring generates one resume for the top suitable job. Other eligible targets can each generate their own PDF.
When no target qualifies, the result is labeled **General resume optimization** and explains how many listings were unavailable,
missing employer descriptions, blocked by requirements or preferences, or had insufficient overlap. A failed tailoring request can
be retried from the chat using the saved resume.

Use **Tailor my resume for this job** or choose a source in the Actions menu. The workspace confirms the resume and target before
generation. Explicit tailoring can report eligibility gaps for a job that is set aside. Automatic relevance weights demonstrated
tools and permits partially related skills as ranking evidence. Set `RELEVANCE_MIN_COVERAGE` and `RELEVANCE_MIN_SKILLS` to tune selection.

Keywords are grouped by **skill cluster** (DevOps & SRE, Databases, AI & ML ...) from a skill knowledge graph
(`backend/app/data/skill_knowledge_graph.csv`, about 1,450 cluster links, 65 aliases). The graph also widens the vocabulary
from about 120 hand-checked skills to about 1,340, and marks a missing keyword with a related skill the resume does show
("MySQL · you have PostgreSQL", "Azure · you have AWS"). That is a hint, never added to the resume. Details:
[docs/TAILORING.md](docs/TAILORING.md#skill-knowledge-graph).

The web app targets one page and allows extra pages when needed to retain dates, metrics, projects, achievements and clickable
links. The result includes a role-specific headline and summary where the evidence supports them. General optimization focuses on
writing clarity and ATS formatting. The CLI supports `--compact` for the previous compact layout and `--offline` for local-only writing.

**Paste a job link** into the chat to tailor for any posting, not only the ones in your picks. The app reads the posting
from the employer's own job board (Greenhouse, Lever, Ashby, Workday and SmartRecruiters public APIs, where a 404 means the
posting is closed), else from the schema.org JobPosting data most career sites embed, else from the page's readable text.
The card says which ("read via page (JobPosting data)"). LinkedIn, Indeed, Glassdoor and Naukri links are not fetched,
because their terms forbid automated access: the chat asks you to paste the description, or the company's own careers link
from the Apply button. Use the workspace text area to paste the full description. Pages that only load with
JavaScript, or need a login, get the same "paste the description" answer. The server only opens public http(s) addresses on
ports 80/443 and re-checks every redirect. Regular pages are capped at 2 MB. The public Ashby board API has a separate bounded
limit because it returns the entire employer board in one response (`backend/app/tailor/joblink.py`).

## Hiring Potential

Picks are ranked by **Hiring Potential**: how likely an application is to reach an interview, not only how well the resume matches. Nine weighted factors (technical fit 25%, experience 15%, freshness 15%, competition 10%, employer pattern 10%, education 10%, availability 5%, pay 5%, location 5%), hard eligibility first, unknown factors counted as average and shown as unknown, and a coverage figure on every score. It is a score, not a probability. Each job can record its outcome (applied / interview / offer / rejected) for later learning. Details: [docs/HIRING_POTENTIAL.md](docs/HIRING_POTENTIAL.md).

## Live job ingestion

The admin endpoint can refresh employer boards from Greenhouse, Lever and Ashby and ingest the public early-career India list from ASAI
under CC BY 4.0. Add `GREENHOUSE_BOARDS`, `LEVER_BOARDS` or `ASHBY_BOARDS` in the server environment to configure boards for `"live"`.
The API also accepts explicit board names per request. [ASAI source repository](https://github.com/sidtiwari98/india-tech-jobs)

```bash
curl -X POST http://127.0.0.1:8000/api/v1/pipeline/run \
  -H "Authorization: Bearer ${INGESTION_ADMIN_TOKEN}" -H 'Content-Type: application/json' \
  -d '{"sources":["live"],"roles":["ai_ml","data_science","product","backend","full_stack"]}'
```

- The list has no job text. For supported employers, the Workday, Lever, Greenhouse, Ashby or SmartRecruiters adapter checks the listing and fetches its description. Records without a positive employer check stay unverified and appear only in the set-aside view.
- The list's years bracket ("2-4 yrs") is written into the description as a quoted line, so the experience requirement is grounded. A Senior/Lead/Principal/Manager title with no stated years is screened as 3+ years and says it was inferred.
- Ingestion is disabled until `INGESTION_ADMIN_TOKEN` is set. Refresh boards outside app startup before `AVAILABILITY_MAX_DAYS` elapses. Ingestion uses the rules reader by default. Add `"use_model": true` to use the configured model during that run.
- Credit stays on every job from this source (job pane, API response). Each post belongs to its employer.

## What happens to a listing

| Stage | Code | What it does |
|---|---|---|
| Ingest | `app/pipeline/sources` | Indeed snapshot, Greenhouse and Lever public board APIs |
| Canonicalize | `app/pipeline/canonicalize.py` | company + normalized title + city → one job; repeats attach to it |
| Verify | `app/pipeline/verify.py` | still at the source? (ATS feed membership, HTTP status, redirect to search) |
| Screen | `app/pipeline/screen.py` | pay → monthly figure, pay-to-work lines, outside Google Forms, work mode with quote |
| Extract | `app/llm/*` | typed requirements (degree, college, CGPA, years, onsite, joining…), each with a verbatim quote |
| Match | `app/pipeline/match.py` | **code decides** eligibility per requirement type; label = hard fails / unknowns |
| Explain & chat | `app/services/chat.py` | one thread per job, no tools, profile changes only as proposals |

On the snapshot: **15 listings → 13 jobs → 11 open → 10 safe → 8 within pay → 6 you qualify for.**
Set aside: Infilect and Soranova repeats, two postings 201 and 281 days old, one "internship to be paid to the
company", two stipends of ₹1,000 and ₹2,000, an IIT/NIT/IIIT-only role and a PhD-only role.

## API

Route shapes follow Elip's own (`/api/v1/me`, `/me/inbox`, `/resumes`, `/jobs/...`) so they can be compared directly.
Call `POST /api/v1/session` and keep the HttpOnly cookie before writing or uploading. `X-User-Id` selects a profile inside that
visitor session. A resume upload with `create_profile=true` returns the new selector as `profile`. The public sample remains available
for read-only browsing. Visitor sessions are browser-bound and use a secure cookie over HTTPS. Existing shared profiles under the old
header-only scheme are kept in the database and separated from public access. Each resume or job description file is limited to 5 MB
and 20 PDF pages. Startup loads only the bundled fixtures with the offline reader when needed.

| Method | Path | |
|---|---|---|
| GET | `/api/v1/me` | profile facts with source + evidence, preferences, dropped items |
| PATCH | `/api/v1/me/prefs` | `min_pay_month`, `work_modes` |
| POST | `/api/v1/resumes` | multipart `file` (PDF/text) or `text`; returns stored, skills, dropped |
| POST / DELETE | `/api/v1/me/skills` | add (source=user) / remove |
| GET | `/api/v1/me/inbox?include_set_aside=` | picks, counts, funnel stages with named removals |
| GET | `/api/v1/jobs/{id}` | one job judged for this user: verdicts, quotes, warnings, trace |
| GET / POST | `/api/v1/jobs/{id}/chat` | the job's own thread |
| POST | `/api/v1/me/claims/{id}` | `save` (stored as self_reported) or `dismiss` |
| POST | `/api/v1/pipeline/run` | admin bearer token required. Refresh snapshot, employer ATS boards or the GitHub source |

Interactive docs at http://localhost:8000/docs.

## Tests

```bash
make test           # backend tests
make e2e            # drives the real app in Chrome; screenshots in scripts/screens/
```

Each Elip bug found in the teardown has a regression test; see [docs/TEARDOWN_FIXES.md](docs/TEARDOWN_FIXES.md).

## More

- [docs/TAILORING.md](docs/TAILORING.md): resume tailoring, honesty rules, results
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): design decisions, data model, how it slots into Elip's stack
- [docs/TEARDOWN_FIXES.md](docs/TEARDOWN_FIXES.md): finding → fix → test
- [docs/ELIP_LLM_FINDINGS.md](docs/ELIP_LLM_FINDINGS.md): what could and couldn't be learned about Elip's model

## Known limits

- The Indeed connector used to build the snapshot isn't callable from a server, so live ingestion here uses the
  Greenhouse and Lever public APIs; add an Indeed partner feed or employer ATS adapters for production volume.
- "Verify" on the snapshot trusts the fetch date. Age-based staleness (150 days) is applied at read time.
- The offline reader is rule-based and English-only; it reads common Indian campus-hiring phrasing well and
  misses unusual wording. The Claude reader covers that, and grounding keeps it honest.
- SQLite by default; set `DATABASE_URL` to Postgres for anything shared.

## Public pages

The web app also carries a small site (hash routes, no extra server): `#/` home, `#/how`, `#/pricing`, `#/questions`,
`#/fairness`, `#/tools` (seven client-side calculators), `#/blog`, `#/about`, `#/privacy`, `#/agents`.
The app itself is at `#picks` and `#profile` (`#tailor` opens tailoring in the chat). Source: `frontend/src/site/`. All copy is original and describes
what this project actually does. The privacy page is a project note, not a legal policy.

## Workspace

The app opens on a master chat (left) beside the picks list (right), the same two-panel pattern many chat-first job tools use. The master chat
is rule-based: `POST /api/v1/me/chat` answers from the checked picks only (open/closed with date, eligibility, pay, work mode, missing
skills, set-aside reasons), with no model, so it cannot invent a fact. Opening a job swaps in that job's own chat. Bookmarks are kept
in the browser only.

## Theme

One theme for every page and the dashboard, defined once in `frontend/src/styles.css` (`:root`): warm paper `#f4f0e6`, sheet-white cards,
ink `#221c15`, amber `#f5a800`, Newsreader serif headings over Geist, both self-hosted (the CSP only allows the app's own files).
Values were measured from tryelip.ai on 7 Dec 2026. The art, name, mark and copy are my own.

## Groq reader

`LLM_PROVIDER=groq` with `GROQ_API_KEY` (and optional `GROQ_MODEL`, default `openai/gpt-oss-120b`) puts Groq's model in the reader
slot, combined with the rules (`backend/app/llm/groq_reader.py`). Put the key in `.env` (git-ignored, read at start-up), never in code.
Safeguards: quote grounding, nested-params unwrapping, paraphrased duties dropped from skill requirements, 429 retry, and a fall-back
to the rules if a call fails. On the 15-listing snapshot it kept the same labels and set-asides as the rules while finding about
70% more requirements (82 to 140), with 2 ungrounded requirements dropped.
