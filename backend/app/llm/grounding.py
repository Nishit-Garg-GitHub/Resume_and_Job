"""Quote grounding: model output is accepted only if its evidence is verbatim in the source.

This is the single rule that prevents invented resume fields (Elip's made-up bio and
company name) and invented job requirements.
"""
from __future__ import annotations

import re


def norm(s: str) -> str:
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def grounded(quote: str | None, source: str, min_len: int = 3) -> bool:
    q = norm(quote or "")
    return len(q) >= min_len and q in norm(source)


def keep_grounded(items: list[dict], source: str, key: str = "quote") -> tuple[list[dict], int]:
    kept = [i for i in items if isinstance(i, dict) and grounded(i.get(key), source)]
    return kept, len(items) - len(kept)


def unwrap_params(req: dict) -> dict:
    """Some models nest params under the kind name ({"degree": {...}}). The matcher wants the inner object."""
    prm, k = req.get("params"), req.get("kind")
    if isinstance(prm, dict) and len(prm) == 1 and isinstance(prm.get(k), dict):
        return {**req, "params": prm[k]}
    return req
