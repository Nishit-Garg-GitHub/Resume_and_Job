"""Claude + rules, merged. Neither can lower the other's accuracy.

* Resume: the rule parser is deterministic and cheap, so its scalar fields win when it found one;
  Claude fills the gaps and adds skills the rules missed (union, de-duplicated).
* Requirements: union of both, de-duplicated by (kind, params).
* Chat: Claude answers; if the call fails the offline answer is returned instead of an error.
* If Claude is down or returns junk, the result is the rule parser's, never empty.

Everything still passes through app.llm.grounding before it is stored, so a model can add recall but never invent a fact.
"""
from __future__ import annotations

from .grounding import norm

import logging

from .vocab import canon_skill, near_miss

log = logging.getLogger("verified_picks.llm")
SCALARS = ("name", "location", "degree", "institution", "grad_year", "year_of_study", "cgpa")


class HybridReader:
    def __init__(self, llm, rules):
        self.llm, self.rules = llm, rules
        self.name = f"{llm.name}+rules"

    def _try(self, fn, *a):
        try:
            return fn(*a) or {}
        except Exception as e:  # network, quota, malformed JSON: degrade to rules, don't fail the upload
            log.warning("LLM call failed, using rules only: %s: %s", type(e).__name__, e)
            return {}

    def parse_resume(self, text: str) -> dict:
        base = self.rules.parse_resume(text)
        extra = self._try(self.llm.parse_resume, text)
        out = dict(base)
        for k in SCALARS:
            v = base.get(k)
            if not (isinstance(v, dict) and v.get("value") not in (None, "", 0)):
                if isinstance(extra.get(k), dict):
                    out[k] = extra[k]
        if not base.get("experience") and isinstance(extra.get("experience"), list):
            out["experience"] = extra["experience"]
        seen = {canon_skill(s["name"]).lower() for s in base.get("skills", [])}
        skills = list(base.get("skills", []))
        for s in extra.get("skills") or []:
            if isinstance(s, dict) and s.get("name") and canon_skill(str(s["name"])).lower() not in seen and not near_miss(str(s["name"])):  # a typo ("QLoFA") is flagged to the user, never stored as a skill
                seen.add(canon_skill(str(s["name"])).lower())
                skills.append(s)
        out["skills"] = skills
        out["flags"] = (base.get("flags") or []) + [f for f in (extra.get("flags") or []) if isinstance(f, dict)]
        return out

    def extract_requirements(self, title: str, company: str, location: str, text: str) -> dict:
        base = self.rules.extract_requirements(title, company, location, text).get("reqs", [])
        extra = self._try(self.llm.extract_requirements, title, company, location, text).get("reqs", [])
        key = lambda r: (r.get("kind"), repr(sorted((r.get("params") or {}).items())))

        def sig(r: dict) -> tuple:  # the same requirement worded differently by the model: same kind + same quoted line, or same skill
            p = r.get("params") or {}
            if r.get("kind") == "skill":
                return ("skill", str(p.get("name") or r.get("label") or "").strip().lower())
            return (r.get("kind"), norm(r.get("quote")))

        seen = {key(r) for r in base} | {sig(r) for r in base}
        out = list(base)
        for r in extra:
            if isinstance(r, dict) and key(r) not in seen and sig(r) not in seen:
                out.append(r)
                seen |= {key(r), sig(r)}
        return {"reqs": out}

    def answer(self, job: dict, profile: dict, history: list[dict], question: str) -> dict:
        got = self._try(self.llm.answer, job, profile, history, question)
        return got if got.get("answer") else self.rules.answer(job, profile, history, question)
