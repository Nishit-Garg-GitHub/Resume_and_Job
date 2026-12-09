"""A job link -> the posting's title, company and description, so a resume can be tailored to it.

Order of attempts:
  1. Employer job boards with public APIs (Greenhouse, Lever, Ashby, Workday, SmartRecruiters): exact text, and a 404 means closed.
  2. Any other page: the schema.org JobPosting block most career sites embed for search engines (JSON-LD).
  3. Otherwise the page's readable text, if there is enough of it to be a job description.

Not fetched, on purpose: LinkedIn, Indeed, Glassdoor and Naukri. Their terms forbid automated access, so the user is asked to
paste the description (or the employer's own link from the Apply button) instead.

The server fetches a URL a user typed, so it must not be pointed at internal addresses: only http(s) on ports 80/443, every
address the host resolves to must be public, redirects are re-checked hop by hop, and responses are capped in size and time.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from ..pipeline.sources import _strip_html
from ..pipeline.sources.github_india import _ats

MAX_BYTES = 2_000_000
MAX_ASHBY_BOARD_BYTES = 24_000_000  # Ashby's public API returns the entire board, including all descriptions.
MIN_TEXT = 400
UA = "VerifiedPicks/1.0 (resume tailoring for a job link the user pasted)"
NO_AUTOMATION = {"linkedin.com": "LinkedIn", "indeed.com": "Indeed", "indeed.co.in": "Indeed", "glassdoor.com": "Glassdoor",
                 "glassdoor.co.in": "Glassdoor", "naukri.com": "Naukri"}


class JobLinkError(ValueError):
    """Shown to the user as is."""


@dataclass
class Posting:
    url: str
    title: str
    company: str
    location: str
    text: str
    source: str  # "greenhouse" | "lever" | ... | "page (JobPosting data)" | "page text"


def site_rule(host: str) -> str | None:
    host = host.lower().rstrip(".")
    return next((name for d, name in NO_AUTOMATION.items() if host == d or host.endswith("." + d)), None)


def check_url(url: str) -> str:
    """Raise JobLinkError unless the URL is a public http(s) address. Returns the cleaned URL."""
    url = (url or "").strip()
    _public_addresses(url)
    return url


def _public_addresses(url: str) -> list[str]:
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError as exc:
        raise JobLinkError("Paste a valid job posting URL.") from exc
    if u.scheme not in ("http", "https") or not u.hostname:
        raise JobLinkError("That isn't a web link. Paste the job's full address, starting with https://")
    if u.username or u.password or port not in (None, 80, 443):
        raise JobLinkError("That link can't be opened here. Paste the job's normal https:// address.")
    name = site_rule(u.hostname)
    if name:
        raise JobLinkError(f"{name} doesn't allow apps to read its pages automatically, so I won't fetch it. Open the posting, copy the job "
                           "description and paste it here, or paste the company's own careers-page link from its Apply button.")
    try:
        infos = socket.getaddrinfo(u.hostname, port or (443 if u.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise JobLinkError(f"Couldn't find {u.hostname}. Check the link.") from None
    addresses = list(dict.fromkeys(info[4][0] for info in infos))
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global or ip.is_multicast:
            raise JobLinkError("That link points to a private or local address, which this app won't open.")
    if not addresses:
        raise JobLinkError("The job posting host could not be resolved.")
    return addresses


class _PublicTransport(httpx.HTTPTransport):
    """Connect to the exact address that passed validation and keep the original HTTPS identity."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        addresses = _public_addresses(str(request.url))
        for address in addresses:
            pinned = httpx.Request(request.method, request.url.copy_with(host=address), headers=request.headers,
                                   stream=request.stream, extensions=request.extensions | {"sni_hostname": request.url.host})
            try:
                return super().handle_request(pinned)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if address == addresses[-1]:
                    raise
        raise JobLinkError("The job posting host could not be reached.")


def _get(client: httpx.Client, url: str, accept: str = "text/html,application/xhtml+xml", max_bytes: int = MAX_BYTES) -> httpx.Response:
    """GET with every redirect hop re-checked and the body capped."""
    for _ in range(5):
        check_url(url)
        with client.stream("GET", url, headers={"User-Agent": UA, "Accept": accept}, follow_redirects=False) as r:
            if r.is_redirect and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            body = bytearray()
            for chunk in r.iter_bytes(chunk_size=64 * 1024):
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise JobLinkError("That page is too large to read.")
            # the body is already decompressed: drop the encoding headers so it isn't decoded twice
            headers = {k: v for k, v in r.headers.items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")}
            return httpx.Response(r.status_code, headers=headers, content=bytes(body), request=r.request)
    raise JobLinkError("That link redirects too many times.")


# ------------------------------------------------------------------ 1. employer job boards
def _from_ats(client: httpx.Client, url: str) -> Posting | None:
    a = _ats(url)
    if not a:
        return None
    kind, board, jid = a
    try:
        if kind == "lever":
            r = _get(client, f"https://api.lever.co/v0/postings/{board}/{jid}", "application/json")
            if r.status_code == 404:
                raise JobLinkError("This posting is closed or was removed from the employer's Lever job board.")
            r.raise_for_status()
            j = r.json()
            lists = "\n".join(f"{x.get('text', '')}\n{_strip_html(x.get('content', ''))}" for x in j.get("lists", []))
            text = "\n".join([j.get("descriptionPlain") or "", lists, j.get("additionalPlain") or ""]).strip()
            return Posting(url, j.get("text", ""), board, (j.get("categories") or {}).get("location", ""), text, "lever")
        if kind == "greenhouse":
            r = _get(client, f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{jid}", "application/json")
            if r.status_code == 404:
                raise JobLinkError("This posting is closed or was removed from the employer's Greenhouse job board.")
            r.raise_for_status()
            j = r.json()
            name = board
            try:
                name = _get(client, f"https://boards-api.greenhouse.io/v1/boards/{board}", "application/json").json().get("name") or board
            except (httpx.HTTPError, ValueError):
                pass
            return Posting(url, j.get("title", ""), name, (j.get("location") or {}).get("name", ""), _strip_html(j.get("content", "")), "greenhouse")
        if kind == "ashby":
            r = _get(client, f"https://api.ashbyhq.com/posting-api/job-board/{board}", "application/json", MAX_ASHBY_BOARD_BYTES)
            r.raise_for_status()
            j = next((x for x in r.json().get("jobs", []) if (x.get("id") or (x.get("jobUrl") or "").rstrip("/").rsplit("/", 1)[-1]) == jid), None)
            if j is None:
                raise JobLinkError("This posting is closed or was removed from the employer's Ashby job board.")
            return Posting(url, j.get("title", ""), board, j.get("location", ""), j.get("descriptionPlain") or _strip_html(j.get("descriptionHtml", "")), "ashby")
        if kind == "workday":
            host, site = board.split("|")
            r = _get(client, f"https://{host}.myworkdayjobs.com/wday/cxs/{host.split('.')[0]}/{site}/{jid}", "application/json")
            if r.status_code == 404:
                raise JobLinkError("This posting is closed or was removed from the employer's Workday job board.")
            r.raise_for_status()
            d = r.json()
            info = d.get("jobPostingInfo") or {}
            company = (d.get("hiringOrganization") or {}).get("name") or host.split(".")[0]
            return Posting(url, info.get("title", ""), company, info.get("location", ""), _strip_html(info.get("jobDescription", "")), "workday")
        if kind == "smartrecruiters":
            r = _get(client, f"https://api.smartrecruiters.com/v1/companies/{board}/postings/{jid}", "application/json")
            if r.status_code == 404:
                raise JobLinkError("This posting is closed or was removed from the employer's SmartRecruiters job board.")
            r.raise_for_status()
            j = r.json()
            if j.get("active") is False:
                raise JobLinkError("This posting is closed on the employer's SmartRecruiters job board.")
            sec = (j.get("jobAd") or {}).get("sections") or {}
            text = "\n".join(_strip_html(str((sec.get(k) or {}).get("text", ""))) for k in ("jobDescription", "qualifications", "additionalInformation", "companyDescription"))
            return Posting(url, j.get("name", ""), (j.get("company") or {}).get("name") or board, (j.get("location") or {}).get("city", ""), text.strip(), "smartrecruiters")
    except (httpx.HTTPError, ValueError) as e:
        if isinstance(e, JobLinkError):
            raise
        return None  # fall back to reading the page itself
    return None


# ------------------------------------------------------------------ 2. schema.org JobPosting
def _walk(x):
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from _walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from _walk(v)


def from_jsonld(html: str, url: str) -> Posting | None:
    for m in re.finditer(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", html, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except ValueError:
            continue
        for d in _walk(data):
            t = d.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                org = d.get("hiringOrganization") or {}
                loc = d.get("jobLocation") or {}
                loc = loc[0] if isinstance(loc, list) and loc else loc
                addr = (loc.get("address") or {}) if isinstance(loc, dict) else {}
                place = ", ".join(x for x in (addr.get("addressLocality"), addr.get("addressRegion")) if isinstance(x, str) and x)
                if d.get("jobLocationType") == "TELECOMMUTE":
                    place = (place + " (Remote)").strip()
                text = _strip_html(str(d.get("description") or ""))
                if d.get("qualifications"):
                    text += "\n" + _strip_html(str(d["qualifications"]))
                if d.get("experienceRequirements"):
                    text += "\n" + _strip_html(str(d["experienceRequirements"] if isinstance(d["experienceRequirements"], str) else json.dumps(d["experienceRequirements"])))
                return Posting(url, str(d.get("title") or ""), str(org.get("name") or "") if isinstance(org, dict) else str(org), place, text.strip(), "page (JobPosting data)")
    return None


# ------------------------------------------------------------------ 3. readable page text
class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "button", "iframe"}
    BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "tr", "ul", "ol"}

    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self.skip = 0
        self.title = ""
        self.meta: dict[str, str] = {}
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("content"):
            self.meta[(a.get("property") or a.get("name") or "").lower()] = a["content"]
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n• " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)


def from_page_text(html: str, url: str) -> Posting | None:
    p = _Text()
    p.feed(html)
    text = re.sub(r"[ \t]+", " ", "".join(p.out))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    if len(text) < MIN_TEXT:
        return None
    title = (p.meta.get("og:title") or p.title or "").strip()
    company = p.meta.get("og:site_name", "").strip()
    return Posting(url, title[:120], company[:80], "", text[:20000], "page text")


def fetch(url: str, client: httpx.Client | None = None) -> Posting:
    url = check_url(url)
    own = client is None
    client = client or httpx.Client(timeout=10, trust_env=False, transport=_PublicTransport(verify=True, trust_env=False, limits=httpx.Limits(max_keepalive_connections=0)))
    try:
        p = _from_ats(client, url)
        if p is None:
            try:
                r = _get(client, url)
            except httpx.HTTPError:
                raise JobLinkError("Couldn't open that link. Check it opens in your browser, or paste the description text.") from None
            if r.status_code in (404, 410):
                raise JobLinkError("That page says the posting no longer exists (it may be closed).")
            if r.status_code in (401, 403, 429):
                raise JobLinkError("That site didn't let the app read the posting. Paste the job description text here instead.")
            if r.status_code >= 400:
                raise JobLinkError(f"That site answered with an error ({r.status_code}). Paste the job description text instead.")
            html = r.text
            p = from_jsonld(html, url) or from_page_text(html, url)
        if p is None or len(p.text) < 150:
            raise JobLinkError("Couldn't find a job description on that page (it may need a login or load with JavaScript). Paste the description text here instead.")
        p.title = re.sub(r"\s+", " ", p.title).strip() or "the role"
        p.company = re.sub(r"\s+", " ", p.company).strip()
        return p
    finally:
        if own:
            client.close()
