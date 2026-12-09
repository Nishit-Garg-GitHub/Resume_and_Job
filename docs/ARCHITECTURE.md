# Architecture

## Principles

1. **Code decides, the model reads.** A language model turns text into typed data (requirements, resume fields)
   and writes explanations. Whether a candidate is eligible is decided by `app/pipeline/match.py`, one rule per
   requirement type, so the same inputs always give the same label and every label has a reason.
2. **No quote, no fact.** Every requirement and every resume field must carry evidence that is a verbatim substring
   of its source (`app/llm/grounding.py`). Ungrounded output is dropped and, for resumes, listed back to the user.
3. **One canonical job per opening.** Listings from any source attach to a canonical job keyed on company + normalized
   title + city. Conflicting facts between listings (Soranova's two pay ranges) become visible warnings.
4. **Liveness is a stored fact.** `status` and `last_checked_at` live on the job, and age is applied at read time.
5. **Profile facts have provenance.** `resume` (with evidence), `user` (typed in Profile), or `self_reported`
   (proposed in chat, confirmed by the user). Chat can never write the profile directly.
6. **Chat is scoped by construction.** `POST /jobs/{id}/chat` builds a prompt from that job only. Threads are
   unique per (user, job). The reader has no tools, so it can't start searches or edit anything.

## Data model (`backend/app/models.py`)

```
canonical_job ─┬─< listing          (source, source_id, url, raw)
               └─< requirement      (kind, hard, label, quote, params)
app_user ──────┬─< profile_fact     (field, value, source, evidence)
               ├─< chat_thread ─< chat_message (quotes, dropped_quotes)
               └─< profile_claim    (item, user_words, status: pending|saved|dismissed)
```

## Requirement contract

`kind` is one of `degree, branch, college, grad_year, cgpa, experience, internship, location, availability, skill, other`,
with fixed `params` keys (see `app/llm/prompts.py`). Hard kinds decide eligibility; skills don't.

| Label | Rule |
|---|---|
| eligible | no hard requirement fails or is unsettled |
| check | at least one hard requirement is unsettled (e.g. "Tier 1 college", joining dates for a student) |
| not eligible | at least one hard requirement fails |

## Readers (`backend/app/llm`)

| Reader | When | Notes |
|---|---|---|
| `OfflineReader` | default, tests, no key | regex rules for Indian campus-hiring phrasing; deterministic |
| `AnthropicReader` | `LLM_PROVIDER=anthropic` | Claude via the Anthropic API; prompts in `prompts.py` |

Both pass through the same grounding filter, so switching readers can't introduce invented facts.

## Security defaults (`backend/app/main.py`)

- CORS: explicit origin list with credentials; never `*` (the misconfiguration seen on `alumini-api.tryelip.ai`).
- API responses: `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, HSTS with preload,
  `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`.
- The web app gets a page CSP (`default-src 'self'`, `frame-ancestors 'none'`), closing the clickjacking gap
  seen on `app.tryelip.ai`.
- Upload limit 5 MB; inputs validated with Pydantic; links rendered only when `https://`.

## Fitting into Elip's stack

Elip today: React Native Web app (`app.tryelip.ai`), API at `alumini-api.tryelip.ai/api/v1/...`, PostHog, Sentry,
LinkedIn-sourced jobs, chat at `/api/v1/jobs/chat` with sessions under `/api/v1/pipeline/session/...`.

This doesn't need a rewrite. It can run in front of Elip's existing scrapers and matcher:

1. **Week 1, shadow mode.** Feed scraped listings through Canonicalize and Verify. Log what would be removed; change nothing.
2. **Week 2.** Hide closed and duplicate jobs for everyone. Move per-job chat to `/jobs/{id}/chat` with its own thread.
3. **Week 3.** Requirement extraction + rule-based labels for 20% of users. Compare apply rate per pick shown.

## Metrics

| Metric | Target |
|---|---|
| Closed or dead links among shown picks | < 1% |
| Duplicate canonical jobs in one user's picks | 0 |
| Requirements / resume fields with a verified quote | 100% (enforced) |
| Eligibility label agreement with human review (200 pairs) | > 90% |
| Cross-job answers in a 50-prompt chat regression suite | 0 |
| Applies per pick shown | up vs. baseline |
