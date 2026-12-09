from app.pipeline.canonicalize import canonical_key, city_of, title_norm
from app.pipeline.screen import outside_form, parse_pay, red_flag, work_mode


def test_monthly_pay():
    p = parse_pay("Compensation: ₹6,000 per month (first 3 months)")
    assert p.period == "month" and p.max_month == 6000 and p.text() == "₹6,000 a month"


def test_monthly_word_before_amount():
    assert parse_pay("Fixed Monthly Stipend: ₹1,000 only.").max_month == 1000


def test_annual_range_converted_to_monthly():
    p = parse_pay("salary range of ₹300,000 - ₹450,000 annually")
    assert p.period == "year" and p.min_month == 25000 and p.max_month == 37500 and p.text() == "₹3–4.5 L a year"


def test_no_pay():
    assert parse_pay("Stipend: [As per company policy]") is None


def test_pay_to_work_flag_returns_the_line():
    t = "Work Mode: Remote\nEmployment Type: Internship to be paid to the company\nExperience: Freshers"
    assert red_flag(t) == "Employment Type: Internship to be paid to the company"
    assert red_flag("A registration fee of ₹999 applies") is not None
    assert red_flag("Competitive stipend paid monthly") is None


def test_outside_form():
    assert outside_form("Submit your application here : https://forms.gle/abc")
    assert not outside_form("Apply on our careers page")


def test_work_mode_with_quote():
    assert work_mode("Remote", "") == ("remote", None)
    mode, q = work_mode("Bengaluru", "Work Mode: Hybrid (3 days/week in office)")
    assert mode == "hybrid" and "Hybrid" in q
    assert work_mode("Bengaluru", "Location: In-office, Bengaluru.")[0] == "onsite"
    assert work_mode("Bengaluru", "Build things.")[0] == "unknown"


def test_duplicates_share_a_key():
    a = canonical_key("Soranova Technologies Private Limited", "SOFTWARE DEVELOPER- Fresher", "Remote")
    b = canonical_key("Soranova Technologies Private Limited", "Software Developer- Fresher", "Remote")
    assert a == b


def test_numbered_suffix_and_city_alias():
    assert title_norm("Software Development Trainee-1") == title_norm("Software Development Trainee")
    assert city_of("Bangalore City, Bengaluru, Karnataka") == "bengaluru"
    assert canonical_key("WEX", "Trainee-1", "Bangalore") == canonical_key("WEX Inc.", "Trainee", "Bengaluru, Karnataka")


def test_different_cities_stay_separate():
    assert canonical_key("Acme", "SDE Intern", "Pune") != canonical_key("Acme", "SDE Intern", "Bengaluru")
