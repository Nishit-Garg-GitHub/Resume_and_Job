from __future__ import annotations

from dataclasses import dataclass, field

# The PDF's built-in font can't draw these and an ATS can't read them back (an arrow comes out as "fi", >= as a dagger).
SAFE = {"\u202f": " ", "\u00a0": " ", "\u2009": " ", "\u2007": " ", "\u200b": "", "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-",
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u00d7": "x",
        "\u2192": "->", "\u2190": "<-", "\u21d2": "=>", "\u2265": ">=", "\u2264": "<=", "\u2248": "~", "\u2713": "+", "\u2715": "x"}


def plain(s: str) -> str:
    return "".join(SAFE.get(c, c) for c in s)


@dataclass
class Bullet:
    text: str
    original: str = ""
    changes: list[str] = field(default_factory=list)
    score: float = 0.0
    links: dict[str, str] = field(default_factory=dict)   # anchor text -> URL, from the original PDF

    def __post_init__(self):
        self.original = self.original or self.text


@dataclass
class Entry:
    section: str                      # experience|projects|education|other
    header: list[str]                 # raw header lines as written
    title: str = ""                   # role (experience) / project name / degree
    org: str = ""                     # company / institution
    location: str = ""
    dates: str = ""
    tech: str = ""                    # project tech line, if any
    bullets: list[Bullet] = field(default_factory=list)
    score: float = 0.0
    links: dict[str, str] = field(default_factory=dict)   # anchor text in the header line -> URL


@dataclass
class Resume:
    name: str
    contact: list[str]
    summary: str = ""
    skills: dict[str, list[str]] = field(default_factory=dict)
    experience: list[Entry] = field(default_factory=list)
    projects: list[Entry] = field(default_factory=list)
    education: list[Entry] = field(default_factory=list)
    other: dict[str, list[str]] = field(default_factory=dict)   # heading -> lines (achievements, certifications, ...)
    order: list[str] = field(default_factory=list)              # section order as found
    raw_text: str = ""
    links: dict[str, str] = field(default_factory=dict)         # contact line, summary, skills and other sections: anchor -> URL
    unplaced_links: list[dict] = field(default_factory=list)    # links whose text couldn't be found (reported, never silently lost)
    source_links: list[dict] = field(default_factory=list)      # every link in the uploaded PDF
    headline: str = ""
    line_links: dict[str, dict[str, str]] = field(default_factory=dict)

    def all_text(self) -> str:
        return self.raw_text


@dataclass
class Keyword:
    name: str            # canonical skill name
    surface: str         # how the JD writes it
    weight: float
    required: bool
    category: str
    soft: bool = False
    mentions: int = 1
    jd_line: str = ""


@dataclass
class JobDescription:
    title: str
    company: str
    text: str
    keywords: list[Keyword]
    requirements: list[JobRequirement] = field(default_factory=list)
    family: str = ""
    seniority: str = ""


@dataclass(frozen=True)
class JobRequirement:
    id: str
    kind: str
    priority: str
    evidence: str
    skills: tuple[str, ...] = ()
    min_years: float | None = None
