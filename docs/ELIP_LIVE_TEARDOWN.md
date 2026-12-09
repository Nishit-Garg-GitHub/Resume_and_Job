# Elip, used as a job seeker and read as a developer

For Gaurav. By Nishit. Re-checked live on **6 Dec 2026** in my own account (resume `ayushgoyal_resume.pdf`, uploaded 4 Dec;
14 picks across two batches; an existing chat thread). Where something comes from earlier sessions and I did not
re-check it today, it says so.

I also rebuilt the matching core to test each fix: **Verified Picks** (157 backend tests pass).

---

## 1. Matches that make no sense (seen today)

| Pick | What's wrong |
|---|---|
| **Apple, Software Engineer – AI & Data Platforms** ("Strong fit") | The card says **Type: Internship**, but it screens for **"1–3 years industry experience"**. My profile says Fresher, 0 yrs, and my search is set to Internship only. |
| **SAP, Machine Learning Engineer** ("Strong fit") | Same pattern: Type shows Internship, but the only screening line is "Internship or project experience with AI / ML or LLM frameworks". My guess: the word "internship" in a *requirement* is being read as the job *type*. Both roles are titled "Engineer", which fits that guess. |
| **Electronic Arts (EA) / Electronic Arts**, Data Science Intern | Listed **twice**, both "Strong fit". One is "EA" on-site, the other "Electronic Arts" hybrid. The two company spellings defeat de-duplication. |
| **EA (the first listing)** | "They'll screen for": "Passion for complex computing problems", "Passionate team player", "Fast-paced development environment". These are filler, not screening criteria. The real requirements (TensorFlow, imbalanced datasets) are missing. |
| **WEX, Software Development Trainee** ("Fair fit") vs **Trainee-1** ("Good fit") | Same company and near-identical role, different labels, with nothing to explain the difference. |
| **GoKwik, Intern – Software Development** ("Good fit") | Wants Node.js, TypeScript, React, SQL. The reason shown is "meet your **Python** backend skills", and Python isn't in the posting at all. |
| **Alaan, SDE Intern** | Reason: "meets your Python and **FastAPI** skills". The posting's skills are Python, RESTful APIs, SQL, PostgreSQL. FastAPI isn't in it. |
| **Zoetis** | "Strong fit". The chat itself says it needs a fourth-year, second-semester student. The card shows no eligibility check and no warning. |

Pattern: the one-line "Elip's take" is not tied to what the posting says, so it can name skills the job never asked for.

**Chat (seen today, in my thread):**
- On the **Apple** job it said it "can't confirm whether this is remote or on-site". The card on the same screen says **On-site**.
- Asked from the **Pfizer** panel, the reply was about the **Apple** posting.
- I said "I have 3 years of AWS and Terraform", and it replied "I've added AWS and Terraform to your skills". My profile skills list doesn't contain either, and the Apple card still shows AWS and Terraform unchecked. The claim said one thing, and the stored profile said another.
- It told me my resume "does not show AWS". My resume lists **AWS (SageMaker · EC2 · S3)**. It also said "SQL isn't listed in your profile", but my resume lists **SQL**.

## 2. Closed jobs

- From my earlier session: 3 of 10 picks were already closed and one apply link returned 404. **[ADD names and dates]** I did not re-verify these today.
- Today: **no card shows a posted date, a "last checked" time, or an open/closed state.** All 14 picks carry a green dot with no explanation.
- I asked Elip directly whether picks were closed. It answered: "I can't verify whether any are still open from these listings." So the product has no liveness check, and says so.
- I did not press **Apply** on any pick, so I haven't verified liveness by following the links today.

**Fix:** store `status` and `last_checked_at` on every job. Check at the source (HTTP status, redirect to a search page, ATS feed membership). Hide closed jobs, or list them under "set aside" with the date.

## 3. Jobs I could never get, and how to filter them

Seen today:
- **Apple**: "1–3 years industry experience" for a profile that says Fresher.
- **Zoetis**: fourth-year, second-semester students only.
- **Avendus**: "available for Mumbai office" (my Profile says Chandigarh; Elip's own wrong location, see 4).
- My search pane says **Job type: Internship** and **Pay: ₹35,000/month minimum**, yet every card says **Pay: Not listed**, so the pay floor can't be applied to any of them.

| Block | Filter |
|---|---|
| Experience ("1–3 years") | A typed `experience` requirement vs. months worked, compared with the user's stage |
| Degree / year / college | Typed `degree`, `grad_year`, `college`; unsettled → label "check", not "Strong fit" |
| Location / work mode | Typed `location` plus the user's work-mode preference, with the quote |
| Job type | Read from the posting header, never from the words "internship or project experience" |
| Pay | Parse to a monthly figure; unknown pay is shown as unknown, and the pick isn't called "within your floor" |

A model only reads each requirement and must give a verbatim quote. Code then decides eligible / check / not eligible. The card shows the posting's own words beside each verdict.

On a 15-listing snapshot of real Indeed postings (fetched 6 Dec 2026) this took **15 → 13 jobs → 11 open → 10 safe → 8 within pay → 6 qualified**.

## 4. What Elip reads wrong on my resume (resume text vs. Elip profile, today)

| Resume says | Elip shows |
|---|---|
| Location: **Pilani, India** | Location: **Chandigarh, India** |
| Company: **TWI (US-Based)**, Remote / USA | **USTRANS WORLD LOGISTICS LIMITED**, "Formerly TWI (US-Based)". The legal name isn't in my resume. |
| No bio | Bio: "AI & Blockchain Engineer \| Founder \| BITS Pilani \| Building Intelligent, Scalable & Decentralized Systems for the Future". "Blockchain" and "Founder" appear nowhere in my resume. |
| About **50 skills** in 4 groups, including **SQL, TypeScript, C++, React, Next.js, PostgreSQL, Docker, AWS, Kafka, Redis, Prometheus** | **10 skills**: Python, Rust, PyTorch, FastAPI, Kubernetes, deep learning, Machine Learning, LLM Fine-Tuning, Reinforcement Learning, Computer Vision |
| 2 internships, about 13 months (Aug 2025 – May 2026, May – Jul 2025) | Experience **"0 yrs · Fresher"**: "Your profile has no dated full-time jobs yet" |
| "4th Year" | Shows only "2023 – 2027". The fourth-year signal Zoetis asks for is lost. |
| Certifications and achievements section | Not shown |
| Plain bullets | Literal `**` characters in the experience and project text, for example "**ML models for production use cases**" (a Markdown rendering bug). |

Side effect: because skills are missing, the "on your profile" checkmarks are wrong. GoKwik wants TypeScript, React and SQL (all on my resume) and shows none ticked. Alaan wants SQL and PostgreSQL (both on my resume), also unticked. Apple's AWS chip is unticked although AWS is on my resume.

One more: my resume says "LoRA/**QLoFA**". That typo is in my own file (should be QLoRA). Elip copied it, so that part is on me.

**Fix:** every extracted field needs a verbatim quote from the resume, or it's dropped and shown to me as "couldn't verify". Keep every grounded skill with no cap. Compute months per role from the dates.

## 5. Other bugs, small and large

Product (seen today)
- Raw `**` in profile text.
- Chat and card disagree on work mode.
- Chat answers one job's question from another job's panel.
- Chat says it changed the profile when the profile didn't change.
- Duplicate picks (EA).
- The newest picks batch is dated "Fri · 4 Dec" and I checked on 6 Dec, so no new picks arrived in two days. Worth confirming whether that is by design.
- I could not test phone-width layout. The Chrome window would not go narrower than about 1150px, so I haven't seen the phone layout. **[ADD from a real phone]**

Observations from my browser's own network traffic (no probing)
- The app calls `profiles.trytejas.ai` (people on each job's "People to message" card) and `e.trytejas.ai` (analytics). Both are the previous product's domain.
- `alumini-api.tryelip.ai` returns data to the app from a different origin. **[ADD: the CORS header I observed, and how]**
- From earlier: no CSP / X-Frame-Options / HSTS on `app.tryelip.ai`.
- From earlier, not visited: routes named `/chat/debug`, `/resume-coach/debug`, `/admin/tools` appear in the public JS. Presence in client code isn't a vulnerability. Worth confirming the server enforces authorization.

## 6. What the public site promises vs what I saw

Read on 6 Dec 2026 (home, /questions, /fairness, /tools, /about, /agents, /guides, /pricing, /companies, /privacy, /blog). Not opened: /contact, the legal and terms pages, the company dashboard. The site sets the standard; these are the gaps against it.

| The site says | What I saw in my account |
|---|---|
| Home: every "no" has a reason, and each match says what still needs checking. | Apple (asks "1–3 years") was "Strong fit" for a fresher, with nothing flagged. Zoetis (fourth-year students) was "Strong fit" with no eligibility warning. |
| /agents: each morning Elip reads millions of jobs and sends only the ones that fit. | Newest picks batch was dated 4 Dec when I checked on 6 Dec. May be by design; worth confirming. |
| /questions and /agents: a public listing does not mean the company works with Elip, and a resume is sent only to companies hiring through Elip. | So most picks are public listings, where closed jobs matter most. No card has a posted date, a last-checked time or an open/closed state. |
| /privacy s.7: software decides which jobs are sent, and results are checked regularly for accuracy and bias. | Duplicate company (EA), a role typed as an internship that isn't, and reasons that name skills the posting never asked for. |
| /privacy s.9: companies hiring on Elip can view your professional profile, and AI summarises how you fit. | My profile has the wrong company, the wrong city and an invented bio ("Blockchain", "Founder"). By the policy's description, recruiters would see these. **I did not verify what recruiters actually see.** |

Other notes from the public pages
- **Elip's own blog names the problem.** The 28 Aug post on AI/ML jobs for freshers says many "entry-level" listings ask for years of experience. The Apple pick is that case, and the app has no filter for it.
- **MCP raises the stakes.** `mcp.tryelip.ai/mcp` lets a connected AI app search jobs and read and edit the resume (it cannot apply). A resume misread therefore follows the user into every connected app. It is also the natural place to plug in the checks in section 7.
- **/agents tells AI tools not to call Elip "verified" or "guaranteed".** That is the gap section 7 closes: each claim carries a checkable quote.
- **Session recording (to confirm).** /privacy s.4 says PostHog replay can capture what you type into non-password fields, and in the US may be on by default. The policy says "may"; I haven't confirmed it is live. If it is, resumes pasted into the chat are affected.
- **/fairness** (dated 3 Oct 2026) says the system has not been independently audited for bias.
- **Legacy domain.** The legal entity is Freshview Innovations, Inc., while the app still calls `trytejas.ai` (section 5).
- **/guides** lists comparison sites where Elip appears as the publisher's own product. It discloses this.

---

## 7. The one thing I'd build: a "trust layer" in front of the picks

**Problem:** picks that are duplicated, wrongly typed, ungrounded or possibly closed cost a job seeker trust on the first session.
Today's evidence: the same company listed twice, a "1–3 years" role typed as an internship, and match reasons that name skills the job never asked for.

**Sketch** (no rewrite; it sits between the existing scrapers and the matcher):
1. **Canonicalize:** key = company + normalized title + city. Normalize "EA" vs "Electronic Arts", strip numbered suffixes, map city aliases. Repeats attach to one job, and conflicting facts become a visible warning.
2. **Verify:** store `status` and `last_checked_at`. Show the date on every card.
3. **Extract:** typed, quoted requirements (`job_type`, `experience`, `degree`, `grad_year`, `location`, `skills`). Job type comes from the posting header, not from requirement text.
4. **Match:** code decides the label from those requirements. The card's reason must cite a requirement that exists in the posting (so "your FastAPI skills" can't appear on a job that doesn't ask for FastAPI).
5. **Chat:** one thread per (user, job), a prompt holding only that job and its structured facts (work mode included), no tools. Claims become pending proposals, saved only on confirm.

**Rollout:** week 1 shadow mode (log what would change, change nothing); week 2 hide closed and duplicate jobs, per-job chat; week 3 rule-based labels for 20% of users, comparing applies per pick shown.

| Metric | Target |
|---|---|
| Closed or dead links among shown picks | < 1% |
| Duplicate jobs in one user's picks | 0 |
| Reasons and resume fields with a verified quote | 100% |
| Label agreement with human review (200 pairs) | > 90% |
| Cross-job answers in a 50-prompt chat test | 0 |

**Working code:** the repo runs this end to end, plus a resume tailoring tool (resume + JD in, ATS-checked tailored resume and match report out, never adding a skill you don't have).

**Known limits:** the offline reader is rule-based and English-only; the Indeed connector isn't callable from a server, so live ingestion uses Greenhouse and Lever; the snapshot is 15 listings; auth is a stub.
