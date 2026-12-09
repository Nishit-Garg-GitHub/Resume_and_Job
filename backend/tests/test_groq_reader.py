"""The Groq reader without network: stub httpx.post, check request shape, parsing, fallback and provider wiring."""
import pytest

from app.llm import groq_reader
from app.llm.groq_reader import GroqReader


class Resp:
    headers: dict = {}

    def __init__(self, code, content=""):
        self.status_code, self._c = code, content

    def json(self):
        return {"choices": [{"message": {"content": self._c}}]}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_request_shape_and_parse(monkeypatch):
    seen = {}

    def post(url, json, headers, timeout):
        seen.update(url=url, body=json, auth=headers["Authorization"])
        return Resp(200, '```json\n{"reqs": []}\n```')

    monkeypatch.setattr(groq_reader.httpx, "post", post)
    r = GroqReader("llama-test", "k-test")
    assert r.extract_requirements("t", "c", "l", "text") == {"reqs": []}
    assert seen["url"].startswith("https://api.groq.com/") and seen["auth"] == "Bearer k-test"
    assert seen["body"]["temperature"] == 0 and seen["body"]["response_format"] == {"type": "json_object"}
    assert r.name == "groq:llama-test"


def test_retries_without_json_mode_on_400(monkeypatch):
    calls = []

    def post(url, json, headers, timeout):
        calls.append("response_format" in json)
        return Resp(400) if len(calls) == 1 else Resp(200, '{"ok": true}')

    monkeypatch.setattr(groq_reader.httpx, "post", post)
    assert GroqReader("m", "k")._ask("p") == {"ok": True}
    assert calls == [True, False]


def test_needs_a_key():
    with pytest.raises(RuntimeError):
        GroqReader("m", None)


def test_provider_wiring(monkeypatch):
    from app import llm
    from app.llm.hybrid import HybridReader

    monkeypatch.setattr(llm.settings.__class__, "llm_provider", "groq", raising=False)
    object.__setattr__(llm.settings, "llm_provider", "groq")
    object.__setattr__(llm.settings, "groq_api_key", "k")
    try:
        assert isinstance(llm.get_reader(), HybridReader)
    finally:
        object.__setattr__(llm.settings, "llm_provider", "offline")


def test_waits_out_rate_limit(monkeypatch):
    seq = [Resp(429), Resp(200, '{"ok": 1}')]
    monkeypatch.setattr(groq_reader.httpx, "post", lambda *a, **k: seq.pop(0))
    monkeypatch.setattr(groq_reader.time, "sleep", lambda s: None)
    assert GroqReader("m", "k")._ask("p") == {"ok": 1}


def test_nested_params_are_unwrapped_and_not_duplicated(monkeypatch):
    from app.llm.hybrid import HybridReader

    nested = '{"reqs":[{"kind":"grad_year","hard":true,"label":"2027","quote":"graduating 2027","params":{"grad_year":{"years":[2027]}}},' \
             '{"kind":"skill","hard":false,"label":"Python","quote":"Strong Python","params":{"skill":{"name":"Python"}}}]}'
    monkeypatch.setattr(groq_reader.httpx, "post", lambda *a, **k: Resp(200, nested))
    llm = GroqReader("m", "k")
    assert llm.extract_requirements("t", "c", "l", "x")["reqs"][0]["params"] == {"years": [2027]}

    class Rules:
        def extract_requirements(self, *a):
            return {"reqs": [{"kind": "grad_year", "hard": True, "label": "Graduating 2027", "quote": "Graduating 2027", "params": {"years": [2027]}},
                             {"kind": "skill", "hard": False, "label": "Python", "quote": "Python", "params": {"name": "Python"}}]}

    got = HybridReader(llm, Rules()).extract_requirements("t", "c", "l", "x")["reqs"]
    assert len(got) == 2  # the model's same-looking requirements are not added a second time


def test_paraphrased_duties_are_not_skill_requirements(monkeypatch):
    payload = '{"reqs":[{"kind":"skill","hard":false,"label":"Software development","quote":"Develop applications (coding, programming)","params":{"name":"Software development"}},' \
              '{"kind":"skill","hard":false,"label":"Debugging and testing","quote":"Debug and test code","params":{"name":"Debugging and testing"}},' \
              '{"kind":"skill","hard":false,"label":"Figma","quote":"Hands-on with Figma","params":{"name":"Figma"}},' \
              '{"kind":"skill","hard":false,"label":"PyTorch","quote":"deep learning frameworks","params":{"name":"PyTorch"}}]}'
    monkeypatch.setattr(groq_reader.httpx, "post", lambda *a, **k: Resp(200, payload))
    names = [r["params"]["name"] for r in GroqReader("m", "k").extract_requirements("t", "c", "l", "x")["reqs"]]
    assert names == ["Figma", "PyTorch"]  # Figma: in its quote. PyTorch: a known technology. The two duties are dropped.


def test_typo_is_flagged_not_stored_as_a_skill():
    from app.llm.hybrid import HybridReader

    class Rules:
        def parse_resume(self, text):
            return {"skills": [{"name": "Python", "evidence": "Python"}], "flags": []}

    class Llm:
        name = "llm"

        def parse_resume(self, text):
            return {"skills": [{"name": "QLoFA", "evidence": "LoRA/QLoFA"}, {"name": "SHAP", "evidence": "SHAP"}]}

    got = HybridReader(Llm(), Rules()).parse_resume("Python LoRA/QLoFA SHAP")
    assert [s["name"] for s in got["skills"]] == ["Python", "SHAP"]
