from app.services import master, picks, profile

from .conftest import SNAPSHOT_DAY


def ask(loaded, q):
    return master.reply(loaded, profile.get_user(loaded, "demo"), q, SNAPSHOT_DAY)


def test_realistic_lists_only_shown_jobs(loaded):
    r = ask(loaded, "Which of these can I realistically get?")
    ib = picks.inbox(loaded, profile.get_user(loaded, "demo"), True, SNAPSHOT_DAY)
    shown_ids = {p["id"] for p in ib["picks"] if not p["set_aside"]}
    assert r["picks"] and set(r["picks"]) <= shown_ids
    assert "set aside" in r["text"]  # tells the user what was removed


def test_set_aside_gives_each_reason(loaded):
    r = ask(loaded, "Why were some jobs set aside?")
    assert "set aside" in r["text"] and "•" in r["text"]
    assert all(":" in line for line in r["text"].splitlines() if line.startswith("•"))


def test_open_status_is_not_overclaimed(loaded):
    r = ask(loaded, "Are any of these already closed?")
    assert "does not prove" in r["text"]


def test_pay_unknown_stays_unknown(loaded):
    r = ask(loaded, "What does each one pay?")
    assert "pay not listed" in r["text"] or "₹" in r["text"]
    assert "I don't guess" in r["text"]


def test_missing_skills_come_from_postings(loaded):
    r = ask(loaded, "Which skills am I missing?")
    assert "aren't on your profile" in r["text"] or "Every skill" in r["text"]


def test_fallback_says_what_it_can_answer(loaded):
    r = ask(loaded, "tell me a joke")
    assert "checked pick" in r["text"] and r["suggestions"]


def test_empty_database(session):
    u = profile.get_user(session, "demo")
    assert master.reply(session, u, "hi")["picks"] == []


def test_reads_pay_and_work_mode_from_the_question():
    from app.services.master import parse_ask
    a = parse_ask("tell me the best with good pay lets say more than 20 lakhs per annum and is remote or even hybrid", set())
    assert a.pay_op == "min" and round(a.pay_month) == 166667 and a.modes == {"remote", "hybrid"}
    assert round(parse_ask("internships above 25k per month", set()).pay_month) == 25000
    b = parse_ask("jobs under 6 lpa onsite in bangalore", {"bengaluru"})
    assert b.pay_op == "max" and round(b.pay_month) == 50000 and b.modes == {"onsite"} and "bengaluru" in b.places
    assert not parse_ask("top 5 picks for 2027", set()).any()  # bare numbers are not pay


def test_asked_pay_and_mode_filter_the_answer(loaded):
    """A stated pay below the ask or a stated non-matching mode rules a job out; unstated ones stay, marked as unknown."""
    u = profile.get_user(loaded, "demo")
    shown = [p for p in picks.inbox(loaded, u, True, SNAPSHOT_DAY)["picks"] if not p["set_aside"]]
    r = ask(loaded, "best jobs paying more than 20 lakhs per annum, remote or hybrid")
    assert r["text"].startswith("You asked for: pay above 20 lakh a year (₹1,66,667 a month) · remote or hybrid")
    by_id = {p["id"]: p for p in shown}
    for i in r["picks"]:
        p = by_id[i]
        assert p["pay_max_month"] is None or p["pay_max_month"] >= 166667
        assert p["work_mode"] in ("remote", "hybrid", "unknown")
    assert "can't confirm" in r["text"]


def test_ncr_and_city_names_are_places():
    from app.services.master import parse_ask
    a = parse_ask("tell me based on ncr location based job", set())
    assert a.city == "Delhi NCR" and {"gurugram", "noida", "delhi"} <= a.places
    assert parse_ask("jobs in gurgaon", set()).places == {"gurugram", "gurgaon"}


def test_escaped_html_from_job_boards_is_stripped():
    from app.pipeline.sources import _strip_html
    assert _strip_html('&lt;li style="x"&gt;&lt;span&gt;A hybrid team.&lt;/span&gt;&lt;/li&gt;') == "• A hybrid team."


def test_filtered_answer_tells_the_picks_pane_what_to_show(loaded):
    r = ask(loaded, "remote or hybrid jobs")
    assert r["focus"] and r["focus"]["label"] == "remote or hybrid"
    assert r["picks"] == r["focus"]["ids"][:10]
    assert ask(loaded, "What does each one pay?")["focus"] is None  # a plain question puts every pick back
