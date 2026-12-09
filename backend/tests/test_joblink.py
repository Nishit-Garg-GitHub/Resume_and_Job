"""Job link -> posting. No network: DNS and HTTP are faked."""
import json
import socket

import httpx
import pytest

from app.tailor import joblink
from app.tailor.joblink import JobLinkError, check_url, fetch, from_jsonld, from_page_text

LONG = "We are hiring a backend intern to build REST APIs in Python and FastAPI with PostgreSQL. " * 8


@pytest.fixture
def public_dns(monkeypatch):
    """Every host resolves to a public address, except the ones a test names."""
    table = {"localhost": "127.0.0.1", "intranet.corp": "10.1.2.3", "metadata.cloud": "169.254.169.254"}

    def fake(host, port, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (table.get(host, "93.184.216.34"), port))]
    monkeypatch.setattr(joblink.socket, "getaddrinfo", fake)


@pytest.mark.parametrize("url", ["ftp://example.com/job", "file:///etc/passwd", "javascript:alert(1)", "https://user:pw@example.com/j",
                                 "https://example.com:8443/j", "not a link"])
def test_only_plain_web_links(url, public_dns):
    with pytest.raises(JobLinkError):
        check_url(url)


@pytest.mark.parametrize("url", ["http://localhost:80/admin", "https://intranet.corp/jobs/1", "http://metadata.cloud/latest"])
def test_private_and_local_addresses_are_refused(url, public_dns):
    with pytest.raises(JobLinkError, match="private or local"):
        check_url(url)


@pytest.mark.parametrize("url,name", [("https://www.linkedin.com/jobs/view/4496438150", "LinkedIn"), ("https://in.indeed.com/viewjob?jk=1", "Indeed"),
                                      ("https://www.naukri.com/job-listings-x", "Naukri"), ("https://www.glassdoor.co.in/job-listing/x", "Glassdoor")])
def test_sites_whose_terms_forbid_automation_ask_for_pasted_text(url, name, public_dns):
    with pytest.raises(JobLinkError, match=f"{name} doesn't allow apps.*paste"):
        check_url(url)


def test_reads_schema_org_jobposting():
    ld = {"@context": "https://schema.org", "@graph": [{"@type": "Organization"}, {
        "@type": "JobPosting", "title": "Backend Intern", "hiringOrganization": {"@type": "Organization", "name": "Acme"},
        "jobLocation": [{"address": {"addressLocality": "Pune", "addressRegion": "MH"}}], "description": "<p>" + LONG + "</p><ul><li>Python</li></ul>"}]}
    p = from_jsonld(f'<html><script type="application/ld+json">{json.dumps(ld)}</script></html>', "https://acme.example/jobs/1")
    assert (p.title, p.company, p.location, p.source) == ("Backend Intern", "Acme", "Pune, MH", "page (JobPosting data)")
    assert "FastAPI" in p.text and "• Python" in p.text and "<p>" not in p.text


def test_plain_page_text_skips_scripts_and_menus():
    html = f"<html><head><title>Backend Intern | Acme</title><meta property='og:site_name' content='Acme'></head><body><nav>Home Jobs</nav>" \
           f"<script>var x=1</script><main><h1>Backend Intern</h1><p>{LONG}</p></main></body></html>"
    p = from_page_text(html, "https://acme.example/j")
    assert p.title == "Backend Intern | Acme" and p.company == "Acme" and "var x" not in p.text and "Home Jobs" not in p.text
    assert from_page_text("<html><body><p>Sign in to continue</p></body></html>", "https://x.example") is None


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_greenhouse_link_uses_the_job_board_api(public_dns):
    def h(req):
        if req.url.path == "/v1/boards/acme/jobs/123":
            return httpx.Response(200, json={"title": "SDE Intern", "location": {"name": "Bengaluru"}, "content": "&lt;p&gt;" + LONG + "&lt;/p&gt;"})
        if req.url.path == "/v1/boards/acme":
            return httpx.Response(200, json={"name": "Acme Corp"})
        return httpx.Response(500)
    p = fetch("https://job-boards.greenhouse.io/acme/jobs/123", _client(h))
    assert (p.title, p.company, p.location, p.source) == ("SDE Intern", "Acme Corp", "Bengaluru", "greenhouse")
    assert "&lt;" not in p.text and "<p>" not in p.text


def test_closed_posting_is_said_plainly(public_dns):
    with pytest.raises(JobLinkError, match="closed"):
        fetch("https://jobs.lever.co/acme/0b2c3d4e-1111-2222-3333-444455556666", _client(lambda req: httpx.Response(404)))


def test_ashby_resolves_one_job_from_a_large_board_response(public_dns):
    url = "https://jobs.ashbyhq.com/acme/0b2c3d4e-1111-2222-3333-444455556666"
    board = {"jobs": [{"descriptionPlain": "x" * joblink.MAX_BYTES},
                      {"jobUrl": url, "title": "Backend Intern", "descriptionPlain": LONG}]}
    posting = fetch(url, _client(lambda req: httpx.Response(200, json=board)))
    assert posting.source == "ashby" and posting.text == LONG


def test_redirect_to_a_private_address_is_refused(public_dns):
    def h(req):
        return httpx.Response(302, headers={"location": "http://intranet.corp/secret"})
    with pytest.raises(JobLinkError, match="private or local"):
        fetch("https://careers.example.com/job/1", _client(h))


def test_login_walls_ask_for_pasted_text(public_dns):
    with pytest.raises(JobLinkError, match="Paste"):
        fetch("https://careers.example.com/job/1", _client(lambda req: httpx.Response(403)))


def test_compressed_pages_are_read_once(public_dns):
    import gzip
    html = f"<html><head><title>Data Intern</title></head><body><p>{LONG}</p></body></html>".encode()
    p = fetch("https://careers.example.com/job/2", _client(lambda req: httpx.Response(200, headers={"content-encoding": "gzip", "content-type": "text/html"}, content=gzip.compress(html))))
    assert p.title == "Data Intern" and "FastAPI" in p.text
