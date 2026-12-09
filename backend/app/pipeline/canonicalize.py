"""One canonical job per real opening: company + normalized title + city."""
from __future__ import annotations

import re
import unicodedata

_SUFFIXES = re.compile(r"\b(private|pvt|limited|ltd|llc|inc|technologies|technology|services|solutions|corp|corporation)\b\.?")
_CITY_ALIASES = {"bangalore": "bengaluru", "bangalore city": "bengaluru", "bombay": "mumbai", "gurgaon": "gurugram", "new delhi": "delhi"}


def _base(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").replace("’", "'").lower()
    return re.sub(r"\s+", " ", s).strip()


_COMPANY_ALIASES = {"ea": "electronic arts", "sap se": "sap", "tcs": "tata consultancy services", "ibm india": "ibm", "ms": "microsoft"}


def company_norm(name: str) -> str:
    """"Electronic Arts (EA)", "EA" and "Electronic Arts" are one company."""
    n = re.sub(r"\([^)]*\)", " ", _base(name))
    n = re.sub(r"[^a-z0-9]+", " ", _SUFFIXES.sub("", n)).strip()
    return _COMPANY_ALIASES.get(n, n)


def title_norm(title: str) -> str:
    t = _base(title)
    t = re.sub(r"[-–]\s*\d+\s*$", "", t)          # "Trainee-1" == "Trainee"
    t = re.sub(r"\((?:remote|hybrid|onsite)\)", "", t)
    return re.sub(r"[^a-z0-9+#]+", " ", t).strip()


def city_of(location: str) -> str:
    c = _base(location).split(",")[0].strip()
    return _CITY_ALIASES.get(c, c) or "unknown"


def canonical_key(company: str, title: str, location: str) -> str:
    return f"{company_norm(company)}|{title_norm(title)}|{city_of(location)}"
