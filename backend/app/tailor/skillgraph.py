"""Skill knowledge graph: clusters, aliases and related skills, from app/data/skill_knowledge_graph.csv.

The CSV (provided by Nishit) has about 1,450 cluster links (domain -> group -> member skill), 65 aliases and
113 cross-cluster links. What this app takes from it:

  1. Vocabulary. Member skills the hand-written knowledge base (kb.py) doesn't know become extra skills, so a job's
     keywords are found in more fields (data, cloud, security, design, chemical, biotech, finance ...).
  2. Aliases. "CICD", "HuggingFace", "Infrastructure-as-Code" are read as the skill they name.
  3. A cluster for every keyword ("DevOps & SRE · CI/CD"), so the tailoring card can group them.
  4. Related skills for a missing keyword: the job asks for Azure, the resume shows AWS (same group, both tools).
     These are shown as a hint and are never added to the resume. The CSV says so itself: cluster membership
     "does not establish proficiency", and knowing AWS "does not automatically establish Azure proficiency".

Not taken: its proposed match weights ("not empirically validated") and any parent/child inference. A group's members
are sometimes its parts (MERN Stack -> MongoDB), not its kinds, so "has MongoDB" can't mean "has MERN". The one-way
inferences the tailor may write stay the hand-checked `implies` lists in kb.py.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "skill_knowledge_graph.csv"

SHORT = {
    "Artificial Intelligence and Machine Learning": "AI & ML", "Cloud Computing and Infrastructure": "Cloud",
    "DevOps, Platform Engineering and SRE": "DevOps & SRE", "Software Development and Backend Engineering": "Software & backend",
    "Frontend and Full-Stack Development": "Frontend & full-stack", "Mobile Application Development": "Mobile",
    "Data Science, Data Analytics and Business Intelligence": "Data science & BI", "Data Engineering": "Data engineering",
    "Databases": "Databases", "Cybersecurity": "Security", "Product Management": "Product", "UI/UX and Design": "Design",
    "Quality Assurance and Software Testing": "Testing & QA", "Project Management and Business Analysis": "Project management",
    "Marketing and Growth": "Marketing & growth", "Finance and Consulting": "Finance & consulting", "Blockchain and Web3": "Web3",
    "Electronics and Embedded Systems": "Electronics & embedded", "Mechanical and Manufacturing Engineering": "Mechanical",
    "Chemical Engineering and Sustainability": "Chemical & sustainability", "Biotechnology and Life Sciences": "Biotech",
    "General Tools and Transferable Skills": "General",
}

# Single words too common in ordinary job-ad or resume prose to count as a skill when they appear ("fluent in English",
# "growth mindset", "design and build"), or names that are usually something else (Chef, Puppet, Meta, LinkedIn in a
# contact line). Reviewed by hand from the CSV's single-word skills.
GENERIC = frozenset("""
acquisition activation alchemy amplitude analytics arrays attribution backstage backup branching bubble cargo chef churn
communication consensus consulting conversion correlation counters dash dashboards delegation design documentation drying
eagle engineering entrepreneurship envoy experimentation fiber finance fluent formulation foundry framer gin governance graphs
growth gymnasium insomnia integrations joins layout leadership lean linear logistics macros make marketing mechanics meta
metrics negotiation nodes nomad notion operations orchestration outliers outreach pact payments personalization personas
presentation puppet ray reasoning recovery referral reliability remix renewals replication reports research retention
retrospectives revenue sales searching segmentation sensors sketch slither soda stitch storytelling strategy streaming surveys
tally templates testing transactions transformation transformers trees triton usability validation variants vision wallets
zephyr alerting automation backend frontend budgeting dependencies lending manufacturing mentoring messaging metadata
monitoring onboarding planning positioning pricing programming prospecting ranking reporting scalability scheduling sorting
staking versioning hashing spreadsheets benchmarking databases expo detox espresso gaussian instagram linkedin loki luigi
newman sinatra creo cypher evals lottie apis frontend backend mechanics enzymes nodes ai ml
""".split())

# group names whose members are soft skills: counted at half weight, like kb's soft skills
SOFT_TERMS = {"Software Engineering"}  # names a whole field; a resume rarely spells it out
SOFT_GROUPS = {"Leadership", "Communication", "Problem Solving", "Research", "Technical Writing", "Entrepreneurship",
               "Change Management", "Program Management"}
DB_GROUPS = {"Relational Databases", "NoSQL", "Graph Databases", "Time Series Databases", "Search Engines", "In-Memory Databases",
             "Vector Databases", "Data Warehousing", "Data Lakes"}
LANGS = {"Dart", "Solidity", "Vyper", "Verilog", "VHDL", "SystemVerilog", "Objective-C", "Embedded C", "PowerShell", "MATLAB", "DAX"}
FRAMEWORK_GROUPS = {"Python Development", "Java Development", "Node.js Backend", "C# Development", "Go Development", "Rust Development",
                    "PHP Development", "Ruby Development", "React Development", "Angular", "Vue.js", "Svelte", "CSS Frameworks",
                    "Flutter", "React Native", "ML Frameworks", "LLM Engineering", "Agentic AI", "Natural Language Processing",
                    "Computer Vision", "Web Testing", "Unit Testing", "Automation Testing", "Ethereum", "Smart Contract Development"}
BRANDS = {"google", "microsoft", "amazon", "apache", "azure", "aws", "adobe", "spring", "power", "android", "aspen", "bloomberg",
          "capital", "sap", "intel", "jetpack", "kafka", "spark", "delta", "react", "github", "gitlab", "kali", "red", "ms",
          "aha!", "tensorflow", "pytorch", "new", "great", "argo", "elk", "star-ccm+", "zoho", "monday.com", "meta", "linkedin",
          "fusion", "after", "premiere", "hugging", "structured", "ruby", "spark", "azure", "cloud", "rest", "redis", "entity",
          "automation", "react", "asp.net", "openlca", "intel", "angular", "vertex", "kafka", "socket.io", "web3.js", "ethers.js",
          "d3.js", "express.js", "nuxt.js", "node.js", "pytorch", "amazon", "microsoft"}


@dataclass
class Graph:
    groups: dict[str, tuple[str, list[str]]] = field(default_factory=dict)       # group -> (domain, member terms)
    term_groups: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))  # term -> groups it is in
    home: dict[str, str] = field(default_factory=dict)                            # term -> its own group (cross-cluster "direct")
    aliases: dict[str, str] = field(default_factory=dict)                         # alias text -> canonical text
    pairs: set[tuple[str, str]] = field(default_factory=set)                      # explicit related/alternative pairs
    canon: dict[str, str] = field(default_factory=dict)                           # lower(term) -> kb skill name (set by kb)


def read(path: Path = CSV_PATH) -> Graph:
    g = Graph()
    if not path.exists():
        return g
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        t, cat, a, b, rel = r["record_type"], r["category"], r["primary_skill"].strip(), r["linked_skill"].strip(), r["relationship_type"]
        if t == "cluster_mapping":
            dom, members = g.groups.setdefault(a, (cat, []))
            if b not in members:
                members.append(b)
            if a not in g.term_groups[b]:
                g.term_groups[b].append(a)
        elif t == "alias" and a.lower() != b.lower():
            g.aliases[b] = a
        elif t == "cross_cluster" and rel == "direct_cluster":
            g.home.setdefault(a, b)
        elif rel.lower() in ("transferable alternative", "related_or_transferable", "related", "alternative") and t in ("graph_example", "matching_example", "schema_skill_example"):
            g.pairs.add((a, b))
            g.pairs.add((b, a))
    for name, (dom, _) in list(g.groups.items()):  # a group is also a skill, in its own domain
        g.term_groups.setdefault(name, [])
    return g


def _plural_pattern(term: str) -> str:
    esc = re.escape(term)
    esc = esc.replace(r"\ ", r"[\s-]?").replace(r"\-", r"[\s-]?")
    esc = re.sub(r"\\\.(?=js\b)", r"\\.?", esc, flags=re.I)
    if re.search(r"[A-Za-z]$", term) and not term.isupper():
        if term.endswith("s") and not term.endswith(("ss", "is", "us", "ics")):  # "Genetics" is not "genetic information"
            esc = esc[:-1] + "s?"
        else:
            esc += "(?:s|es)?"
    return esc


def pattern_for(term: str) -> str | None:
    """A regex for a term from the CSV, or None if it is too short or too generic to match safely."""
    t = term.strip()
    if len(t) <= 2 or t.lower() in GENERIC:
        return None
    B, E = r"(?<![\w.+#-])", r"(?![\w+#])"
    if re.fullmatch(r"[A-Z0-9&/]{3,6}s?", t) and not t.isdigit():  # acronyms: exact case, so "RAG" isn't "rag", "TEA" isn't "tea"
        core = re.escape(t.rstrip("s") if t.endswith("s") and t[:-1].isupper() else t)
        return rf"{B}(?-i:{core}s?){E}"
    if len(t) <= 5 and re.search(r"[A-Z]", t[1:]):  # short mixed case: "SAFe" isn't "safe", "VaR" isn't "var"
        return rf"{B}(?-i:{re.escape(t)}){E}"
    return rf"{B}{_plural_pattern(t)}{E}"


def is_tool_like(term: str) -> bool:
    words = term.split()
    if len(words) == 1:
        if re.search(r"[a-z][A-Z]|\d|[.+#]", term):
            return True
        # "Visualization", "Clustering", "Statistics", "Cybersecurity" are fields, not products
        return not term.isupper() and not re.search(r"(tion|sion|ing|ics|ity|ment|sis|ogy|ance|ence|ness|ism|ure|ery|ship)$", term)
    if any(re.search(r"[a-z][A-Z]|\d|[.+#]", w) for w in words):
        return True
    return words[0].lower() in BRANDS


def category_for(term: str, groups: list[str], domain: str) -> str:
    if term in LANGS:
        return "language"
    if not is_tool_like(term):
        return "concept"
    if any(gr in DB_GROUPS for gr in groups):
        return "database"
    if any(gr in FRAMEWORK_GROUPS for gr in groups):
        return "ml" if domain == "Artificial Intelligence and Machine Learning" else "framework"
    if domain == "Artificial Intelligence and Machine Learning":
        return "ml"
    if domain == "Cloud Computing and Infrastructure":
        return "cloud"
    return "tool"


GRAPH = read()


def domain_of(group: str) -> str:
    return GRAPH.groups.get(group, ("", []))[0]
