"""Claude reader (Anthropic API). Same contract as the offline reader.

Whatever comes back is filtered by app.llm.grounding before it is stored or shown.
"""
from __future__ import annotations

import json
import re

from .grounding import norm, unwrap_params
from .prompts import ANSWER, EXTRACT, RESUME
from .vocab import VOCAB, canon_skill


def _json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0) if m else text)
    except (json.JSONDecodeError, AttributeError):
        return {}


def _real_skill(r: dict) -> bool:
    """A model-proposed skill must be a known technology, or appear word for word in its own quote.
    This drops paraphrased duties ("Software development" from "Develop applications") that no profile can ever 'have'."""
    if r.get("kind") != "skill":
        return True
    name = str((r.get("params") or {}).get("name") or r.get("label") or "").strip()
    return bool(name) and (canon_skill(name) in VOCAB or norm(name) in norm(r.get("quote")))


class AnthropicReader:
    def __init__(self, model: str, api_key: str | None):
        import anthropic

        if not api_key:
            raise RuntimeError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY")
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.name = f"anthropic:{model}"

    def _ask(self, prompt: str, max_tokens: int = 2000) -> dict:
        msg = self.client.messages.create(model=self.model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
        return _json("".join(b.text for b in msg.content if getattr(b, "type", "") == "text"))

    def parse_resume(self, text: str) -> dict:
        return self._ask(RESUME.format(resume=text[:20000]))

    def extract_requirements(self, title: str, company: str, location: str, text: str) -> dict:
        out = self._ask(EXTRACT.format(title=title, company=company, location=location, posting=text[:15000]))
        out["reqs"] = [r for r in (unwrap_params(r) for r in out.get("reqs", []) if isinstance(r, dict)) if _real_skill(r)]
        return out

    def answer(self, job: dict, profile: dict, history: list[dict], question: str) -> dict:
        hist = "\n".join(f"{'Candidate' if m['role'] == 'user' else 'You'}: {m['text']}" for m in history[-8:]) or "(none)"
        facts = {k: job.get(k) for k in ("location", "work_mode", "pay_text", "posted", "age_days", "check_note", "listings_merged", "matched_skills", "missing_skills")}
        return self._ask(ANSWER.format(title=job["title"], company=job["company"], facts=json.dumps(facts, default=str),
                                       posting=job["description"][:15000], profile=json.dumps(profile, default=str),
                                       verdicts=json.dumps(job.get("verdicts", []), default=str), history=hist, question=question), 1200)
