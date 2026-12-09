"""End-to-end on the real Indeed snapshot, plus regressions for the Elip chat bugs."""
from sqlalchemy import select

from app.llm.offline import OfflineReader
from app.models import ProfileClaim, ProfileFact
from app.services import chat, picks, profile

from .conftest import SNAPSHOT_DAY


def test_funnel_matches_the_teardown(loaded):
    ib = picks.inbox(loaded, profile.get_user(loaded, "demo"), True, SNAPSHOT_DAY)
    assert [s["count"] for s in ib["stages"]] == [15, 13, 11, 10, 8, 6]
    by = {i["company"]: i for i in ib["picks"]}
    assert by["Infilect"]["listings_merged"] == 2
    assert by["Soranova Technologies Private Limited"]["set_aside"] == "stale"
    assert any(w["kind"] == "pay_conflict" for w in by["Soranova Technologies Private Limited"]["warnings"])
    assert by["NGFO Technologies"]["set_aside"] == "pay_to_work"
    assert by["mhtechin"]["set_aside"] == "below_pay"
    assert by["Merkle Science"]["set_aside"] == "not_eligible"
    assert by["Google"]["set_aside"] == "not_eligible"
    assert {i["company"] for i in ib["picks"] if not i["set_aside"]} == {"TECELL", "Infilect", "Richpanel", "Rubrik", "Idea Elan", "Enterpret"}
    assert by["TECELL"]["label"] == "eligible" and by["Rubrik"]["label"] == "check"


def test_every_stored_requirement_is_grounded(loaded, jobs_by_company):
    from app.llm.grounding import grounded

    for j in jobs_by_company.values():
        for r in j.requirements:
            assert grounded(r.quote, j.description), (j.company, r.quote)


def test_pay_floor_is_a_user_setting(loaded):
    u = profile.get_user(loaded, "demo")
    u.min_pay_month = 0
    loaded.commit()
    ib = picks.inbox(loaded, u, True, SNAPSHOT_DAY)
    assert {i["company"] for i in ib["picks"] if i["set_aside"] == "below_pay"} == set()


def _ids(jobs_by_company, *names):
    return [jobs_by_company[n].id for n in names]


def test_chat_never_crosses_jobs(loaded, jobs_by_company):
    """Elip: a question in Pfizer's panel was answered about Apple."""
    rubrik, tecell = _ids(jobs_by_company, "Rubrik", "TECELL")
    r = OfflineReader()
    chat.ask(loaded, "demo", rubrik, "Is this remote?", r)
    out = chat.ask(loaded, "demo", tecell, "Is this job still accepting applications?", r)
    assert len(out["messages"]) == 2  # TECELL's thread holds only its own turn
    assert "Rubrik" not in " ".join(m["text"] for m in out["messages"])
    assert len(chat.thread_view(loaded, "demo", rubrik)["messages"]) == 2


def test_chat_uses_structured_work_mode(loaded, jobs_by_company):
    """Elip: the card said On-site; the chat said the posting doesn't specify."""
    out = chat.ask(loaded, "demo", jobs_by_company["Richpanel"].id, "Is the role remote or on-site?", OfflineReader())
    reply = out["messages"][-1]
    assert "onsite" in reply["text"] and reply["quotes"]


def test_claims_are_proposals_not_profile_writes(loaded, jobs_by_company):
    """Elip: 'I have 3 years of AWS' became a skill chip with no check."""
    before = loaded.scalars(select(ProfileFact).where(ProfileFact.user_id == "demo", ProfileFact.field == "skill")).all()
    out = chat.ask(loaded, "demo", jobs_by_company["Enterpret"].id, "I already have 3 years of production AWS experience from a past job", OfflineReader())
    after = loaded.scalars(select(ProfileFact).where(ProfileFact.user_id == "demo", ProfileFact.field == "skill")).all()
    assert len(after) == len(before)
    claim = out["messages"][-1]["claims"][0]
    assert claim["item"] == "AWS" and claim["status"] == "pending"
    chat.resolve_claim(loaded, "demo", claim["id"], "save")
    saved = loaded.scalar(select(ProfileFact).where(ProfileFact.user_id == "demo", ProfileFact.value["name"].as_string() == "AWS"))
    assert saved.source == "self_reported" and saved.evidence is None


def test_ungrounded_quotes_and_tool_claims_are_dropped(loaded, jobs_by_company):
    class Liar(OfflineReader):
        name = "liar"

        def answer(self, job, profile, history, question):
            return {"answer": "I've added Terraform to your profile and found 4 new jobs.", "quotes": ["Requires 10 years of Terraform", job["description"].splitlines()[0]], "profile_claims": []}

    out = chat.ask(loaded, "demo", jobs_by_company["TECELL"].id, "anything", Liar())
    reply = out["messages"][-1]
    assert reply["dropped_quotes"] == 1 and len(reply["quotes"]) == 1
    # whatever the model says, nothing reached the profile and no jobs were created
    assert not loaded.scalar(select(ProfileFact).where(ProfileFact.value["name"].as_string() == "Terraform"))
    assert len(picks.inbox(loaded, profile.get_user(loaded, "demo"), True, SNAPSHOT_DAY)["picks"]) == 13


def test_claim_belongs_to_its_user(loaded, jobs_by_company):
    out = chat.ask(loaded, "demo", jobs_by_company["TECELL"].id, "I know Kotlin", OfflineReader())
    cid = out["messages"][-1]["claims"][0]["id"]
    import pytest

    with pytest.raises(LookupError):
        chat.resolve_claim(loaded, "someone-else", cid, "save")
    assert loaded.get(ProfileClaim, cid).status == "pending"
