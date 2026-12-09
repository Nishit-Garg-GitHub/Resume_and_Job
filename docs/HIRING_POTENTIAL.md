# Hiring Potential (MVP)

Ranks picks by "how likely is this application to reach an interview?", not only "how well does the resume match?".
Code: `backend/app/pipeline/potential.py`. Tests: `backend/tests/test_potential.py`.

## How it works

1. **Hard eligibility first.** A job ruled out by a stated requirement (closed, pay-to-work, below your pay, wrong work mode, a requirement you fail) gets no score.
2. **Nine factors**, each 0–100 with the evidence it used, or *unknown* when no source has the data:

| Factor | Weight | Source today |
|---|---|---|
| Technical fit | 25% | Skills the posting names vs skills on your profile (with implied skills) |
| Experience | 15% | The experience requirement's verdict; internships with no years asked count as a fit |
| Freshness | 15% | Days since first posted; +10 if confirmed open on the employer's own job board today |
| Competition | 10% | **Unknown**: no source gives applicant counts or openings |
| Employer hiring pattern | 10% | Interview rate from outcomes recorded here; unknown until 5 outcomes at that employer |
| Education | 10% | Degree, branch, college, graduation-year and CGPA verdicts |
| Availability | 5% | Internship while studying, or a full-time role you can't join before graduating |
| Pay | 5% | Stated pay vs your minimum; unknown if not stated |
| Location | 5% | Remote, same city, or relocation needed |

3. **Missing data is explicit.** Unknown factors count as average (50), so thin evidence can't produce an extreme score. Every score says what share of the weight is actually known, with a confidence of good / partial / thin.
4. **Unchecked requirements cost 15%.** A "check" job has a hard requirement nobody could settle.
5. **It is a score, not a probability.** There are no outcomes to calibrate against yet.
6. **No protected characteristics** are read, stored or inferred.

## Learning loop (stage 2 started)

Each job pane has **Track this application: Applied / Interview / Offer / Rejected** (`POST /api/v1/jobs/{id}/outcome`, table `outcome`).
These rows feed the employer factor now and are the labels for stage 3: replace the fixed weights with a model
(e.g. LightGBM) trained on P(interview | apply), then P(hire | interview), and calibrate before ever showing a percentage.

## Stages

| Stage | Status |
|---|---|
| MVP: weighted score + deterministic eligibility filters | Done |
| Collect application, interview and hiring outcomes | Recording works; needs real users |
| Train a supervised model | Needs outcome data |
| Calibrate and evaluate against outcomes | After stage 3 |
