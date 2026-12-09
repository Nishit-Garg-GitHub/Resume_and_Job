# Teardown finding → fix → test

Findings are from using Elip as a job seeker on 4–6 Dec 2026 (see the teardown doc).

| Found in Elip | Fix | Code | Test |
|---|---|---|---|
| 3 of 10 picks already closed; one apply link 404 | Verify stage stores status + check note; stale after 150 days; closed/stale set aside with the date | `pipeline/verify.py`, `services/picks.py` | `test_funnel_matches_the_teardown` |
| Same EA role shown twice with different fit labels; WEX "Trainee" vs "Trainee-1" | Canonical key; numbered suffixes and city aliases normalized; listings merge | `pipeline/canonicalize.py` | `test_duplicates_share_a_key`, `test_numbered_suffix_and_city_alias` |
| Duplicate listings disagreeing silently | Pay conflict warning on the merged job | `pipeline/run.py::_screen` | `test_funnel_matches_the_teardown` |
| "Good fit" labels with no reason; roles I could never get | Typed requirements with quotes; rule-based verdicts; label from hard fails/unknowns | `pipeline/match.py` | `test_verdicts`, `test_label_rules` |
| Pay-to-work and ₹1,000 stipends shown as opportunities | Red-flag line detection; pay parsed to monthly and compared to the user's floor | `pipeline/screen.py` | `test_pay_to_work_flag_returns_the_line`, `test_pay_floor_is_a_user_setting` |
| Resume: invented bio, wrong city, fabricated legal company name | Every field needs verbatim evidence or is dropped and listed | `llm/grounding.py`, `services/profile.py` | `test_grounding_normalises_whitespace_and_quotes`, `test_resume_without_location_gets_none_not_a_guess` |
| Resume: 10 of ~50 skills kept | No cap; every grounded skill stored | `services/profile.py` | `test_resume_parse_keeps_every_skill_and_counts_months` |
| Resume: 0 years despite 2 internships | Months per role from dates; internships counted | `llm/offline.py::parse_resume` | same |
| Pfizer panel answered about Apple (3 reproductions) | Thread per (user, job); prompt holds only that job | `services/chat.py` | `test_chat_never_crosses_jobs` |
| Chat denied the "On-site" the card showed | Structured facts passed to the reader | `services/chat.py`, `llm/offline.py::answer` | `test_chat_uses_structured_work_mode` |
| "I have 3 years of AWS" became a skill chip | Claims become pending proposals; saved only on confirm, as self_reported | `services/chat.py::resolve_claim` | `test_claims_are_proposals_not_profile_writes` |
| A status question started a new search and added 4 jobs | Reader has no tools; whatever it says, nothing else changes | `services/chat.py` | `test_ungrounded_quotes_and_tool_claims_are_dropped` |
| CORS `*` with credentials on alumini-api | Explicit origins, credentials allowed | `main.py` | `test_cors_echoes_allowed_origin_with_credentials_never_wildcard` |
| app.tryelip.ai sends no CSP / X-Frame-Options / HSTS | Security headers on every response; page CSP for the web app | `main.py` | `test_security_headers_on_every_response`, e2e |
