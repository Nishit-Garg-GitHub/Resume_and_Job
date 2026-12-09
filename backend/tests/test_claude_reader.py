"""The Claude reader without network: stub the API call, check parsing and grounding."""
from types import SimpleNamespace

from sqlalchemy import select

from app.llm.anthropic_reader import AnthropicReader, _json
from app.models import CanonicalJob, Requirement
from app.pipeline import run as pipeline_run


def make_reader(payload: str) -> AnthropicReader:
    r = AnthropicReader.__new__(AnthropicReader)  # skip __init__ (no key, no network)
    r.model, r.name = "claude-test", "anthropic:claude-test"
    r.client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: SimpleNamespace(content=[SimpleNamespace(type="text", text=payload)])))
    return r


def test_json_parsing_tolerates_fences_and_prose():
    assert _json('Here you go:\n```json\n{"reqs": []}\n```') == {"reqs": []}
    assert _json("not json at all") == {}


def test_claude_output_is_grounded_before_storage(loaded):
    job = loaded.scalar(select(CanonicalJob).where(CanonicalJob.company == "Rubrik"))
    reader = make_reader('{"reqs":[{"kind":"cgpa","hard":true,"label":"CGPA 8+","quote":"CGPA 8 and above","params":{"min":8}},'
                         '{"kind":"experience","hard":true,"label":"5 years","quote":"Minimum 5 years of Kubernetes","params":{"min_years":5}},'
                         '{"kind":"made_up_kind","hard":true,"label":"x","quote":"CGPA 8 and above","params":{}}]}')
    rep = pipeline_run.RunReport()
    pipeline_run._extract(loaded, job, reader, rep)
    loaded.commit()
    stored = loaded.scalars(select(Requirement).where(Requirement.canonical_job_id == job.id)).all()
    assert [r.label for r in stored] == ["CGPA 8+"]       # invented quote and unknown kind both dropped
    assert rep.dropped_ungrounded == 1 and job.extracted_by == "anthropic:claude-test"


def test_claude_chat_cannot_write_profile(loaded):
    from app.models import ProfileFact
    from app.services import chat

    job = loaded.scalar(select(CanonicalJob).where(CanonicalJob.company == "TECELL"))
    reader = make_reader('{"answer":"Added Terraform to your skills!","quotes":["Duration: minimum 3 months, extensible to full time"],'
                         '"profile_claims":[{"item":"Terraform","user_words":"I know Terraform"}]}')
    out = chat.ask(loaded, "demo", job.id, "I know Terraform", reader)
    assert out["messages"][-1]["quotes"] == ["Duration: minimum 3 months, extensible to full time"]
    assert out["messages"][-1]["claims"][0]["status"] == "pending"
    assert not loaded.scalar(select(ProfileFact).where(ProfileFact.value["name"].as_string() == "Terraform"))
