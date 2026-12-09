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

The web API previously passed the preservation flag into model selection and wording changes. That prevented both Groq and Anthropic from rewriting bullets, limited the deterministic path to spelling substitutions, and kept existing summaries verbatim. The PDF already rendered the engine's proposed bullet field. The earlier validator also checked small sets of words and numbers without an independent review of responsibilities, ownership, or missing original facts.

1. Parse the original into named sections, dated entries, and individual bullets. Each bullet gets an evidence ID, source line when recoverable, action, method, ownership, tools, quantities, and relevant requirement IDs.
2. Classify job text as responsibilities, mandatory or preferred qualifications, role details, or boilerplate. Duration tied to a technology is assessed only against resume evidence that documents duration for that technology.
3. When configured, a writer proposes edits in batches. A separate reviewer checks each candidate using quoted evidence from the original bullet. The engine also checks numbers, qualifiers, known technologies, claim scope, and hyperlink labels. One refinement pass per batch is allowed. Provider failures and rejected variants are visible in the report.
4. The local writer can restructure action, method and outcome clauses using the existing wording. It retains a bullet when a stronger supported revision is unavailable. The summary and capability headline draw from relevant original experience and preserve stated duration.
5. The workspace separates original resume, target and mode. It stores editable results inside the visitor session. Accepting, rejecting or editing a bullet creates a revision, and edited text is validated before export. General optimization and explicit tailoring remain available even when no verified job qualifies for recommendations.
6. Render a single-column resume and read it back to check complete bullet text, dates, education status, page count and links. Certification links are scoped to their individual line. The layout targets the requested length and adds pages when needed to preserve material content.

Career gaps are shown in the match report. Related technologies and self-reported skills have distinct labels. Keyword coverage and the bullet relevance signals describe internal comparisons against a posting.

## Historical compact-mode results (sample candidate)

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

## Model configuration

Use the existing `LLM_PROVIDER=groq` and `GROQ_API_KEY`, or `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY`. Model selection uses the existing `GROQ_MODEL` or `LLM_MODEL` settings. The web app sends original bullet excerpts and mapped duties to the configured model on targeted requests. When both providers have credentials, the engine can switch after failure. Use `LLM_PROVIDER=offline` or CLI `--offline` for local writing. General optimization uses deterministic processing. Server startup uses the offline reader.

## Limits

- Two-column resumes extract in the wrong order with any PDF reader; convert to one column first.
- Scanned (image-only) PDFs have no text; the read-back check will flag this.
- The rule-based rewriter changes wording modestly by design. A model gives fuller rewrites under the same rules.
- No tool can guarantee a shortlist. This removes keyword and formatting as reasons for rejection.
