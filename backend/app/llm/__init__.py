"""Reader interface: the three things the system asks a language model to do.

1. parse_resume       -> profile fields, each with verbatim evidence
2. extract_requirements -> typed requirements, each with a verbatim quote and params
3. answer             -> a job-scoped chat reply, quotes, and self-claims (never profile writes)

The model never decides eligibility; app.pipeline.match does, from the typed params.
"""
from __future__ import annotations

from typing import Protocol

from ..config import settings


class Reader(Protocol):
    name: str

    def parse_resume(self, text: str) -> dict: ...

    def extract_requirements(self, title: str, company: str, location: str, text: str) -> dict: ...

    def answer(self, job: dict, profile: dict, history: list[dict], question: str) -> dict: ...


def get_reader() -> Reader:
    from .offline import OfflineReader

    if settings.llm_provider == "anthropic":
        from .anthropic_reader import AnthropicReader
        from .hybrid import HybridReader

        return HybridReader(AnthropicReader(settings.llm_model, settings.anthropic_api_key), OfflineReader())
    if settings.llm_provider == "groq":
        from .groq_reader import GroqReader
        from .hybrid import HybridReader

        return HybridReader(GroqReader(settings.groq_model, settings.groq_api_key), OfflineReader())
    return OfflineReader()
