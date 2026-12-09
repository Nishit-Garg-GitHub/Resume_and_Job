"""Prompts for the Claude reader. Each asks for verbatim evidence; the app rejects anything ungrounded."""

RESUME = """Extract a candidate profile from the resume below.
Rules:
- Every value needs "evidence" copied character-for-character from the resume (a short span, under 15 words).
- If something isn't stated, leave it out. Never guess. Never infer a location from a college or a company.
- List every skill mentioned anywhere, with no limit: skills sections, project tech lines, bullets and coursework. Split
  "AWS (SageMaker · EC2 · S3)" into AWS, SageMaker, EC2, S3 and "Prometheus/Grafana" into two; keep "CI/CD" whole.
- location is the city in the header contact line only. Never infer it from the college or an employer.
- company is the name exactly as written. Never expand it into a legal or full company name.
- year_of_study is 1-4 if the resume says e.g. "4th Year".
- For each role, give months worked computed from its dates.
- grad_year is the expected or actual graduation year as a number.
- flags: likely typos or inconsistencies visible in the text, each with evidence.
Return only JSON:
{{"name":{{"value":"","evidence":""}},"location":{{"value":"","evidence":""}},"degree":{{"value":"","evidence":""}},
"institution":{{"value":"","evidence":""}},"grad_year":{{"value":0,"evidence":""}},"year_of_study":{{"value":0,"evidence":""}},"cgpa":{{"value":0,"evidence":""}},
"experience":[{{"role":"","company":"","months":0,"evidence":""}}],"skills":[{{"name":"","evidence":""}}],"flags":[{{"issue":"","evidence":""}}]}}

RESUME:
\"\"\"{resume}\"\"\""""

EXTRACT = """Read this job posting and list the requirements that decide who can apply, plus up to 5 main required skills.
For each requirement give:
- "kind": one of degree, branch, college, grad_year, study_year, cgpa, experience, internship, location, availability, skill, other
- "hard": true for degree, branch, college, grad_year, study_year, cgpa, experience, internship, location and joining dates; false for skills and preferences
- "label": a short plain label
- "quote": copied character-for-character from the posting, under 30 words
- "params", using exactly these keys:
  degree {{"level":"phd"|"masters"|"bachelors"|"bachelors_or_masters","student":bool,"completed":bool}}
  branch {{"allowed":["cs","it","circuital","ece",...]}}
  college {{"allowed":["IIT","NIT","IIIT",...]}} or {{"tier":1}}
  grad_year {{"years":[2027]}}
  study_year {{"year":4}}
  cgpa {{"min":8.0}}
  experience {{"min_years":0}}
  internship {{"min_count":1}}
  location {{"city":"bengaluru","onsite":bool,"remote_ok":bool}}
  availability {{"immediate":bool}} or {{"window":["January 2027","May 2027"]}} or {{"duration_months":3}}
  skill {{"name":"Python"}}
"params" is the inner object only. For a degree write "params":{{"level":"bachelors","student":true}}, never {{"degree":{{...}}}}.
Only include what the posting states. Do not judge the candidate.
"Internship or project experience with X" is a skill requirement, not a statement that the job is an internship.
Return only JSON: {{"reqs":[{{"kind":"","hard":true,"label":"","quote":"","params":{{}}}}]}}

POSTING: {title} at {company}, {location}
\"\"\"{posting}\"\"\""""

ANSWER = """You answer questions about ONE job for ONE candidate.
JOB: {title} at {company}
Facts from structured fields (trust these over anything else): {facts}
Requirement checks already computed by the app: {verdicts}
POSTING TEXT:
\"\"\"{posting}\"\"\"
CANDIDATE (each item tagged with its source): {profile}
EARLIER IN THIS THREAD:
{history}
QUESTION: {question}

Rules:
- Use only this job and this candidate. Never mention or rely on any other job or company.
- If the posting doesn't say, answer "The posting doesn't say" and suggest how to find out.
- Say the candidate is missing or lacks something ONLY if a requirement check above says fails or unknown, or a skill in missing_skills is named. Never infer a gap from the posting's general duties. If nothing fails or is unknown, say no requirement is known to be unmet.
- You cannot change the profile, search for jobs, or take any action. Never claim you did.
- If the candidate states a new fact about themselves (a skill, experience, or preference), add it to profile_claims so they can decide whether to save it.
Return only JSON: {{"answer":"","quotes":["up to 3 snippets copied exactly from the posting text"],"profile_claims":[{{"item":"short label","user_words":"what they said"}}]}}"""
