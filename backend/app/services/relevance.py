"""Evidence-weighted relevance for recommendations and automatic tailoring."""
from __future__ import annotations

from dataclasses import dataclass

from ..config import settings
from ..llm.offline import NO_POSTING_TEXT
from ..tailor import kb
from ..tailor.jd import analyze
from ..tailor.resume_parse import parse


def readable(description: str) -> bool:
    return len(description.split()) >= 12 and NO_POSTING_TEXT not in description


@dataclass(frozen=True)
class ResumeEvidence:
    shown: set[str]
    demonstrated: set[str]
    implied: set[str]

    @classmethod
    def from_text(cls, text: str) -> ResumeEvidence:
        try:
            resume = parse(text)
        except ValueError:
            shown = set(kb.find(text))
            return cls(shown, set(), set(kb.implied_by(shown)))
        body = text
        for line in resume.contact:
            body = body.replace(line, " ")
        shown = set(kb.find(body))
        demonstrated = set(kb.find("\n".join(
            " ".join(entry.header + [entry.tech] + [bullet.text for bullet in entry.bullets])
            for entry in resume.experience + resume.projects
        )))
        return cls(shown, demonstrated, set(kb.implied_by(shown)))

    def score(self, title: str, description: str) -> tuple[bool, float]:
        keywords = [k for k in analyze(description, title=title).keywords if not k.soft]
        if not keywords:
            return False, 0.0
        exact, weighted = 0, 0.0
        for skill in keywords:
            if skill.name in self.shown:
                exact += 1
                credit = 1.0 if skill.name in self.demonstrated else 0.8
            elif skill.name in self.implied:
                credit = 0.55
            else:
                credit = 0.2 if kb.related(skill.name, self.shown, limit=1) else 0.0
            weighted += credit * skill.weight
        coverage = weighted / sum(k.weight for k in keywords)
        minimum = min(max(1, settings.relevance_min_skills), len(keywords))
        return exact >= minimum and coverage >= settings.relevance_min_coverage, coverage
