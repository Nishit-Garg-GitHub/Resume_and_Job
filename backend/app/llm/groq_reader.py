"""Groq reader (OpenAI-compatible chat API). Same contract and same prompts as the Claude reader.

Whatever comes back is filtered by app.llm.grounding before it is stored or shown, so a weaker or faster model can
only lose recall (fewer requirements kept), never add an ungrounded fact.
"""
from __future__ import annotations

import time
from types import SimpleNamespace

import httpx

from .anthropic_reader import AnthropicReader, _json

URL = "https://api.groq.com/openai/v1/chat/completions"
STRICT_JSON_MODELS = {"openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b", "meta-models/muse-spark-open"}


class GroqReader(AnthropicReader):
    def __init__(self, model: str, api_key: str | None):
        if not api_key:
            raise RuntimeError("LLM_PROVIDER=groq needs GROQ_API_KEY")
        self.api_key = api_key
        self.model = model
        self.name = f"groq:{model}"

    def _ask(self, prompt: str, max_tokens: int = 2000) -> dict:
        reasoning = "gpt-oss" in self.model  # reasoning models spend completion tokens on thinking: keep it short, leave headroom
        body = {"model": self.model, "max_tokens": max_tokens + (2000 if reasoning else 0), "temperature": 0,
                "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}}
        if reasoning:
            body["reasoning_effort"] = "low"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        r = self._post(body, headers)
        if r.status_code == 400:  # some models reject JSON mode; retry as plain text and parse leniently
            body.pop("response_format")
            r = self._post(body, headers)
        r.raise_for_status()
        return _json(r.json()["choices"][0]["message"]["content"] or "")

    @staticmethod
    def _post(body: dict, headers: dict, tries: int = 4, timeout: float = 60) -> httpx.Response:
        """POST, waiting out Groq's per-minute rate limit (429) using its Retry-After header."""
        for i in range(tries):
            r = httpx.post(URL, json=body, headers=headers, timeout=timeout)
            if r.status_code != 429 or i == tries - 1:
                return r
            try:
                wait = float(r.headers.get("retry-after", "") or 0)
            except ValueError:
                wait = 0
            time.sleep(min(max(wait, 2 * (i + 1)), 30))
        return r


class GroqClient:
    """Just enough of the Anthropic client's `messages.create` for the tailor's bullet rewriter, backed by Groq.

    The tailor validates every rewrite itself (same numbers, no new skills, only the role's own skills), so the model
    is only a proposer here, exactly as with Claude."""

    def __init__(self, model: str, api_key: str, timeout: float = 60, tries: int = 4):
        self.model, self.api_key = model, api_key
        self.label = f"groq:{model}"
        self.messages = self
        self.timeout, self.tries = timeout, tries

    def create(self, model: str | None = None, max_tokens: int = 1500, messages: list[dict] | None = None,
               response_schema: dict | None = None, **_):
        m = model or self.model
        reasoning = "gpt-oss" in m
        body = {"model": m, "max_tokens": max_tokens + (2000 if reasoning else 0), "temperature": 0.2, "messages": messages or []}
        if reasoning:
            body["reasoning_effort"] = "low"
        if response_schema:
            body["response_format"] = ({"type": "json_schema", "json_schema": response_schema} if m in STRICT_JSON_MODELS
                                       else {"type": "json_object"})
            if reasoning:
                body["reasoning_format"] = "hidden"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        r = GroqReader._post(body, headers, self.tries, self.timeout)
        if r.status_code == 400 and response_schema and m in STRICT_JSON_MODELS:
            body["response_format"] = {"type": "json_object"}
            r = GroqReader._post(body, headers, self.tries, self.timeout)
        r.raise_for_status()
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=r.json()["choices"][0]["message"]["content"] or "")])
