# Resume tailoring

Resume (PDF or text) + job description (PDF or text) → **tailored, ATS-friendly resume PDF** + **match report PDF**.

```bash
cd backend
python -m app.tailor ../samples/sample_resume_aarav.pdf ../samples/sample_jd_infilect.pdf \
    --company Infilect --role "Full Stack Development Intern" --out ../samples/out
# add skills you genuinely have that the resume doesn't show:
#   --confirm "Celery, Docker"
```

Also available as `POST /api/v1/tailor` and in the Master chat of the web app, including a
"Tailor my resume for this job" button on every pick.

## What it does

1. **Reads the resume** (`tailor/pdftext.py`, `tailor/resume_parse.py`): pdfplumber keeps word spacing in LaTeX
   PDFs; headings, roles, dates, wrapped bullets, projects with tech lines, and `Category: a, b` skills.
2. **Reads the JD** (`tailor/jd.py`): every skill and concept from the knowledge base (`tailor/kb.py`: about 120
   hand-checked skills plus about 1,200 from the skill knowledge graph, see below),
   weighted by section (required 3, responsibilities 2, preferred 1.5), repetition and the title, and recorded
   **in the JD's own spelling** ("React.js", "PostgreSQL", "DRF").
3. **Tailors** (`tailor/engine.py`):
   - renames tools the resume already names into the JD's spelling (Postgres → PostgreSQL);
   - adds one honest implication per bullet where a tool proves a concept the JD asks for
     (Pytest → "(unit testing)", OpenAI embeddings → "(GenAI)");
   - replaces weak openers ("Worked on" → "Developed", "Responsible for writing" → "Wrote");
   - orders bullets and projects by JD relevance (most relevant first; nothing dropped here);
   - **Skills** keeps the resume's own categories and wording ("JavaScript (ES6+)", "Next.js 15"): items the job asks
     for move to the front of their category, tools are renamed in place to the posting's spelling, and a job keyword
     the resume proves elsewhere is added to a fitting category (concepts to "Concepts", never to Coursework);
   - **Summary**: an existing summary keeps its sentences in order, in the posting's spelling, plus a closing
     "Applying for the <role> role at <company>, with hands-on <skills the resume shows>". With no summary, one is
     written from facts in the resume (degree, graduation year, roles, skills shown). An LLM summary is used only if
     every number (digits or words: "six months") and skill in it is in the resume and it states no new duration;
     otherwise the rule-based one is kept. The card says which ("Summary" line).
4. **Renders** (`tailor/render.py`) a **one-page**, single-column PDF: built-in Helvetica, real text only, standard
   headings, no tables or text boxes, dates on the role's line. To fit, it first steps type size and spacing down
   (10.6 pt to 9.0 pt), then drops, in order: projects with no job keyword (never the top two), the least relevant
   bullets (never an entry's last bullet; bullets with numbers last), then extra projects beyond two. Anything left
   out is listed on the card and in the match report. Dates, headings, contact details and education are never dropped.
   **Hyperlinks are kept**: `pdftext.pdf_links` reads every link annotation in the uploaded PDF with its anchor
   words and line, `links.assign` ties each to the contact line, its own project or role header, or its bullet
   (so a project's "GitHub" link stays with that project after reordering), and the renderer writes them back as
   clickable links. For the saved resume the links are stored with it (`app_user.resume_links`).
5. **Reads the PDF back** (`tailor/atscheck.py`) the way an ATS does and checks: text extracts, name first,
   headings recognised, every role/project/bullet intact, email and phone present, page count, plain file name,
   every date kept, and every link from the uploaded PDF still clickable (read from the output's annotations).
   Then scores keyword coverage before and after.

## The honesty rules (enforced in code, tested)

| Never | How it's enforced |
|---|---|
| Add a skill or tool the resume doesn't show | Missing keywords are reported, not written. `test_missing_keywords_never_appear_in_resume` |
| Move a tool into a role where it wasn't used | Each bullet may only name skills from its own role (plus one-way implications). `validate()` |
| Change or invent a number | Any number in a rewrite must exist in the original bullet. `test_no_bullet_gains_a_number` |
| Let an LLM bypass the rules | Model rewrites (Claude or Groq) go through the same `validate()`; failures fall back and are listed in the report. `test_claude_rewrites_are_validated` |
| Put confirmed-but-unproven skills into experience | `--confirm` adds to Skills only. `test_confirmed_skill_goes_to_skills_only` |

Why: a keyword-stuffed resume gets through the ATS and then fails the technical interview or background check.
The report lists gaps as learning targets instead.

## Results on real JDs (sample candidate)

| Job (real Indeed posting) | Exact-wording keyword match | Required keywords | ATS read-back |
|---|---|---|---|
| Infilect, Full Stack Development Intern | 40% → 78% (82% with Celery confirmed) | 9/12 → 11/12 | passed |
| Merkle Science, Backend Intern | 42% → 69% | 11/13 → 11/13 | passed |
| Rubrik, UI Winter Intern | 39% → 39% | 1/2 → 1/2 | passed |

The ceiling is what the candidate has actually done; the rest shows up as gaps in the report. Re-measured on 8 Dec 2026
after the skill knowledge graph was added: the graph finds more of each posting's keywords (Rubrik's "prompt engineering",
"UI development", "visualization"), so the percentages are lower than before but measure against more of the posting.
Rubrik gains nothing because the sample candidate shows none of its missing skills.

## Skill knowledge graph

`backend/app/data/skill_knowledge_graph.csv` (provided by Nishit): 1,452 cluster links (24 domains → groups →
member skills), 65 aliases and 113 cross-cluster links. Loaded by `tailor/skillgraph.py` into `tailor/kb.py` at start-up
(about 0.25 s). It is used for four things:

| Use | Example | Where |
|---|---|---|
| More job keywords | RAG, Pinecone, Snowflake, dbt, Grafana, Test Plans, SAFe, Aspen HYSYS | `kb.SKILLS` (1,339 skills, 122 hand-checked) |
| Aliases | "CICD" → CI/CD, "HuggingFace" → Hugging Face, "Full-Stack Development" → one skill | `kb._load_graph` |
| A cluster for every keyword | Kubernetes → DevOps & SRE · Container Orchestration | `kb.cluster`, `keywords[].cluster` in the API, chip groups in the chat |
| Related skills for a missing keyword | MySQL → "you have PostgreSQL"; Azure → AWS; Pinecone → FAISS | `kb.related`, `keywords[].related`, the card and the match report |

What it is **not** used for: adding skills. A related skill is a hint ("not the same skill") and is never written into
the resume (`test_related_skills_are_shown_and_never_written_into_the_resume`). The CSV says the same: cluster membership
"does not establish proficiency". Its proposed match weights are marked "not empirically validated" and aren't used,
and neither is parent/child inference: some groups list parts, not kinds (MERN Stack → MongoDB), so "has MongoDB" can't
mean "has MERN". The one-way inferences the tailor may write stay the hand-checked `implies` lists.

Safeguards against false keywords:
- Single words common in job-ad prose are not skills (Design, Testing, Growth, Fluent, Strategy, LinkedIn ...; the list is in `skillgraph.GENERIC`).
- Acronyms and short mixed-case names match their exact case ("RAG" not "rag", "SAFe" not "safe", "VaR" not "var").
- Words ending in -ics keep their s ("Genetics" doesn't match "genetic information" in an equal-opportunity paragraph).
- A job keyword inside a longer one counts once, as the longer one ("Spark SQL", not also Spark and SQL). A resume that
  says Spark SQL still shows Spark.
- Related tools are only suggested from groups of alternatives (at least 70% tools), so Docker is not offered for Kubernetes
  just because both are listed under DevOps.

Checked on all 202 stored postings: the most frequent new keywords were Software Engineering (counted as a soft skill),
DevOps, Observability, Data Pipelines, RAG, AI Agents, Root Cause Analysis and Grafana.

## Using an LLM for deeper rewrites

Set `LLM_PROVIDER` and the Tailor page uses the model automatically; the report's "Rewritten by" line names it.

- Anthropic: `LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... LLM_MODEL=claude-sonnet-5-5`
- Groq: `LLM_PROVIDER=groq GROQ_API_KEY=... GROQ_MODEL=openai/gpt-oss-120b` (put these in the git-ignored `.env`)

The model rewrites each role's bullets with the role's allowed skills and the JD's spellings. It only proposes:
every proposal is validated individually (same numbers, only that role's own skills, no new skills), and the text is
reduced to characters the PDF font can print. The report's "Rewrites rejected by the honesty check" section lists
anything refused and why. If the model call fails, the rule-based rewrite is used.

Sample run (Aarav resume vs Infilect JD, Groq `openai/gpt-oss-120b`): exact-wording keywords 45.5% → 80.2%,
required 9/12 → 11/12, ATS read-back passed, 11 bullets rewritten, 2 proposals rejected (skills not shown in that role).
The rule-based rewriter scored 84.3% on the same pair with smaller wording changes.

## Limits

- Two-column resumes extract in the wrong order with any PDF reader; convert to one column first.
- Scanned (image-only) PDFs have no text; the read-back check will flag this.
- The rule-based rewriter changes wording modestly by design. A model gives fuller rewrites under the same rules.
- No tool can guarantee a shortlist. This removes keyword and formatting as reasons for rejection.
