"""Skills knowledge base for tailoring.

Each skill has aliases (regexes) and a category. `implies` records safe one-way
inferences: if the resume shows GitHub Actions, it is honest to say CI/CD; the
reverse is not true. Nothing here ever adds a skill the resume lacks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Skill:
    name: str
    category: str  # language|framework|database|tool|cloud|ml|concept
    aliases: list[str]
    implies: list[str] = field(default_factory=list)
    rename_ok: bool = True  # safe to rewrite an alias into the JD's spelling
    soft: bool = False      # a soft skill: half weight as a job keyword
    pattern: re.Pattern = field(init=False)

    def __post_init__(self):
        self.pattern = re.compile("|".join(f"(?:{a})" for a in self.aliases), re.I)


def S(name, cat, *aliases, implies=(), rename_ok=True):
    return Skill(name, cat, list(aliases) or [re.escape(name)], list(implies), rename_ok)


B = r"(?<![\w.+#-])"   # left boundary that treats . + # - as word characters
E = r"(?![\w+#])"      # right boundary

SKILLS: list[Skill] = [
    # languages
    S("Python", "language", rf"{B}python{E}"),
    S("Java", "language", rf"{B}java{E}(?!\s*script)"),
    S("JavaScript", "language", rf"{B}javascript{E}", rf"{B}js{E}"),
    S("TypeScript", "language", rf"{B}typescript{E}", rf"{B}ts{E}(?=\s*[,/)])"),
    S("C++", "language", rf"{B}c\+\+", rf"{B}cpp{E}"),
    S("C", "language", rf"{B}c{E}(?=\s*(?:,|/|and|programming|\)))", rename_ok=False),
    S("C#", "language", rf"{B}c#"),
    S("Go", "language", rf"{B}golang{E}", rf"{B}go{E}(?=\s*(?:,|/|\)|lang))"),
    S("Rust", "language", rf"{B}rust{E}"),
    S("Kotlin", "language", rf"{B}kotlin{E}"),
    S("Swift", "language", rf"{B}swift{E}"),
    S("PHP", "language", rf"{B}php{E}"),
    S("Ruby", "language", rf"{B}ruby{E}(?!\s+on)"),
    S("SQL", "language", rf"{B}sql{E}"),
    S("Bash", "language", rf"{B}bash{E}", r"shell scripting"),
    S("HTML", "language", rf"{B}html5?{E}"),
    S("CSS", "language", rf"{B}css3?{E}"),
    # frameworks / libraries
    S("Django", "framework", rf"{B}django{E}(?!\s+rest)", implies=["Backend development"]),
    S("Django REST Framework", "framework", r"django rest framework", rf"{B}drf{E}", implies=["Django", "REST APIs"]),
    S("FastAPI", "framework", rf"{B}fastapi{E}", implies=["REST APIs", "Backend development"]),
    S("Flask", "framework", rf"{B}flask{E}", implies=["Backend development"]),
    S("Spring Boot", "framework", r"spring\s?boot", implies=["Java", "Backend development"]),
    S(".NET", "framework", rf"{B}\.net(?:\s+core)?{E}", rf"{B}asp\.net"),
    S("React", "framework", rf"{B}react(?:\.?js)?{E}(?!\s+native)", implies=["Frontend development"]),
    S("React Native", "framework", r"react native", implies=["Mobile development"]),
    S("Next.js", "framework", rf"{B}next\.?js{E}", implies=["React"]),
    S("Vue.js", "framework", rf"{B}vue(?:\.?js)?{E}", implies=["Frontend development"]),
    S("Angular", "framework", rf"{B}angular(?:js)?{E}", implies=["Frontend development"]),
    S("Node.js", "framework", rf"{B}node(?:\.?js)?{E}"),
    S("Express", "framework", rf"{B}express(?:\.?js)?{E}", implies=["Node.js", "Backend development"]),
    S("Redux", "framework", rf"{B}redux{E}"),
    S("Tailwind CSS", "framework", r"tailwind(?:\s?css)?", implies=["CSS"]),
    S("Flutter", "framework", rf"{B}flutter{E}", implies=["Mobile development"]),
    S("GraphQL", "framework", rf"{B}graphql{E}"),
    S("gRPC", "framework", rf"{B}grpc{E}"),
    S("Celery", "framework", rf"{B}celery{E}", implies=["Background processing"]),
    S("Pandas", "ml", rf"{B}pandas{E}"),
    S("NumPy", "ml", rf"{B}numpy{E}"),
    S("scikit-learn", "ml", r"scikit[- ]learn", rf"{B}sklearn{E}", implies=["Machine learning"]),
    S("PyTorch", "ml", rf"{B}pytorch{E}", implies=["Machine learning", "Deep learning"]),
    S("TensorFlow", "ml", rf"{B}tensorflow{E}", rf"{B}keras{E}", implies=["Machine learning", "Deep learning"]),
    S("LangChain", "ml", rf"{B}langchain{E}", implies=["LLMs", "GenAI"]),
    S("OpenAI API", "ml", r"openai(?:\s+api)?", r"gpt-?\d", implies=["LLMs", "GenAI", "API integrations"]),
    S("FAISS", "ml", rf"{B}faiss{E}", implies=["Vector search"]),
    # databases
    S("PostgreSQL", "database", rf"{B}postgre(?:sql|s)?{E}", rf"{B}psql{E}", implies=["SQL", "Relational databases"]),
    S("MySQL", "database", rf"{B}mysql{E}", implies=["SQL", "Relational databases"]),
    S("SQLite", "database", rf"{B}sqlite{E}", implies=["SQL"]),
    S("MS SQL Server", "database", r"ms[- ]sql", r"sql server", implies=["SQL", "Relational databases"]),
    S("MongoDB", "database", rf"{B}mongo(?:db)?{E}", implies=["NoSQL"]),
    S("Redis", "database", rf"{B}redis{E}", implies=["Caching"]),
    S("DynamoDB", "database", rf"{B}dynamodb{E}", implies=["NoSQL", "AWS"]),
    S("Elasticsearch", "database", r"elastic\s?search", rf"{B}opensearch{E}"),
    S("ClickHouse", "database", rf"{B}clickhouse{E}"),
    S("Firebase", "database", rf"{B}firebase{E}"),
    S("Cassandra", "database", rf"{B}cassandra{E}", implies=["NoSQL"]),
    # tools / platforms
    S("Git", "tool", rf"{B}git{E}(?!hub|lab)", implies=["Version control"]),
    S("GitHub", "tool", rf"{B}github{E}(?!\s+actions)", implies=["Git"]),
    S("GitHub Actions", "tool", r"github actions", implies=["CI/CD", "Git", "GitHub"]),  # Actions only run on GitHub
    S("Jenkins", "tool", rf"{B}jenkins{E}", implies=["CI/CD"]),
    S("Docker", "tool", rf"{B}docker(?:ized|ised)?{E}", implies=["Containers"]),
    S("Kubernetes", "tool", rf"{B}kubernetes{E}", rf"{B}k8s{E}", implies=["Containers"]),
    S("Terraform", "tool", rf"{B}terraform{E}", implies=["Infrastructure as code"]),
    S("Linux", "tool", rf"{B}linux{E}", rf"{B}unix{E}"),
    S("Nginx", "tool", rf"{B}nginx{E}"),
    S("Kafka", "tool", rf"{B}kafka{E}", implies=["Message queues"]),
    S("RabbitMQ", "tool", rf"{B}rabbitmq{E}", implies=["Message queues"]),
    S("Jira", "tool", rf"{B}jira{E}"),
    S("Postman", "tool", rf"{B}postman{E}"),
    S("Figma", "tool", rf"{B}figma{E}"),
    S("Jest", "tool", rf"{B}jest{E}", implies=["Unit testing"]),
    S("Pytest", "tool", rf"{B}pytest{E}", implies=["Unit testing"]),
    S("Selenium", "tool", rf"{B}selenium{E}", implies=["Test automation"]),
    S("Playwright", "tool", rf"{B}playwright{E}", implies=["Test automation"]),
    S("Airflow", "tool", rf"{B}airflow{E}"),
    S("Spark", "tool", rf"{B}(?:apache\s+)?spark{E}", rf"{B}pyspark{E}"),
    S("Tableau", "tool", rf"{B}tableau{E}"),
    S("Power BI", "tool", r"power\s?bi"),
    S("Excel", "tool", rf"{B}excel{E}"),
    # cloud
    S("AWS", "cloud", rf"{B}aws{E}", r"amazon web services", rf"{B}ec2{E}", rf"{B}s3{E}", rf"{B}lambda{E}", implies=["Cloud"]),
    S("GCP", "cloud", rf"{B}gcp{E}", r"google cloud", implies=["Cloud"]),
    S("Azure", "cloud", rf"{B}azure{E}", implies=["Cloud"]),
    S("Vercel", "cloud", rf"{B}vercel{E}", implies=["Deployment"]),
    # concepts
    S("REST APIs", "concept", r"rest(?:ful)?\s?apis?", rf"{B}restful{E}", r"rest endpoints?"),
    S("API integrations", "concept", r"api integrations?", r"third[- ]party (?:apis?|services)", r"integrat\w+ (?:with )?(?:\w+ )?apis?"),
    S("Microservices", "concept", r"micro-?services?"),
    S("Distributed systems", "concept", r"distributed systems?"),
    S("System design", "concept", r"system design"),
    S("Data structures and algorithms", "concept", r"data structures(?: and| &) algorithms", rf"{B}dsa{E}", r"data structures"),
    S("Object-oriented programming", "concept", r"object[- ]oriented(?: programming| design)?", rf"{B}oop{E}"),
    S("Unit testing", "concept", r"unit tests?(?:ing)?", r"integration tests?", r"automated tests?", r"test cases?"),
    S("Test automation", "concept", r"test automation", r"automated testing"),
    S("CI/CD", "concept", r"ci/cd", r"continuous integration", r"continuous (?:delivery|deployment)", rf"{B}ci{E}(?=\s+(?:on|with|pipeline))"),
    S("Containers", "concept", r"containeri[sz]\w+", r"containers?"),
    S("Caching", "concept", r"cach(?:e|ing)"),
    S("Background processing", "concept", r"background (?:jobs?|processing|workers?|tasks?)", r"task queues?", r"job queues?", r"async(?:hronous)? (?:jobs?|tasks?)"),
    S("Message queues", "concept", r"message queues?", r"message brokers?"),
    S("Relational databases", "concept", r"relational databases?", rf"{B}rdbms{E}", rf"{B}dbms{E}"),
    S("NoSQL", "concept", rf"{B}nosql{E}"),
    S("Database design", "concept", r"schema design", r"database design", r"data model(?:s|ling|ing)?", r"database migrations?", rf"{B}indexing{E}"),
    S("Query optimization", "concept", r"query optimi[sz]ation", r"optimi[sz]\w+ (?:sql )?quer(?:y|ies)"),
    S("Performance optimization", "concept", r"performance (?:optimi[sz]ation|tuning)", r"latency", r"optimi[sz]e\w* (?:application )?performance"),
    S("Debugging", "concept", r"debug(?:ging)?", r"fix(?:ed|ing)? (?:production )?bugs", r"root causes?"),
    S("Code reviews", "concept", r"code reviews?"),
    S("Version control", "concept", r"version control"),
    S("Agile", "concept", rf"{B}agile{E}", rf"{B}scrum{E}"),
    S("Machine learning", "concept", r"machine learning", rf"{B}ml{E}(?=\s|,|/)"),
    S("Deep learning", "concept", r"deep learning", r"neural networks?"),
    S("LLMs", "concept", rf"{B}llms?{E}", r"large language models?", r"embeddings?"),
    S("GenAI", "concept", r"gen\s?ai", r"generative ai"),
    S("Vector search", "concept", r"vector (?:search|database|db)", r"semantic search"),
    S("NLP", "concept", rf"{B}nlp{E}", r"natural language processing"),
    S("Mobile development", "concept", r"mobile (?:app )?development", r"android (?:app )?development", r"ios development"),
    S("Frontend development", "concept", r"front[- ]?end development", r"front[- ]?end features?"),
    S("Backend development", "concept", r"back[- ]?end development", r"back[- ]?end services?", r"back[- ]?end engineering"),
    S("Full stack development", "concept", r"full[- ]?stack(?:[- ]development)?"),
    S("Cloud", "concept", r"cloud (?:computing|platforms?|deployment)"),
    S("Deployment", "concept", r"deploy(?:ment|ing|ed)?"),
    S("Infrastructure as code", "concept", r"infrastructure as code", rf"{B}iac{E}"),
    S("Serverless", "concept", r"serverless"),
    S("Authentication", "concept", r"authenticat\w+", rf"{B}oauth2?{E}", rf"{B}jwt{E}"),
    S("Problem solving", "concept", r"problem[- ]solving", r"competitive programming", r"codechef", r"codeforces", r"leetcode"),
    S("Communication", "concept", r"communication skills?"),
]

CURATED = len(SKILLS)  # the hand-written skills above; the rest come from the skill knowledge graph


# ------------------------------------------------------------------ skill knowledge graph (app/data/skill_knowledge_graph.csv)
GROUP_SKILL: dict[str, str] = {}             # group in the graph -> the skill it names
GROUP_MEMBERS: dict[str, list[str]] = {}     # group -> its member skills
SKILL_GROUPS: dict[str, list[str]] = {}      # skill -> groups it is a member of
HOME: dict[str, str] = {}                    # skill -> the group it belongs to first (cross-cluster "direct", else first seen)


def _skill_for(text: str) -> Skill | None:
    return next((s for s in SKILLS if s.pattern.fullmatch(text.strip())), None)


def _add_alias(s: Skill, regex: str) -> None:
    s.aliases.append(regex)
    s.__post_init__()


def _load_graph() -> None:
    from . import skillgraph as sg
    g = sg.GRAPH
    terms = list(dict.fromkeys([*g.groups, *(m for _, ms in g.groups.values() for m in ms)]))
    resolved: dict[str, str] = {}
    for t in terms:  # 1. vocabulary: a term the curated base already reads maps to it; a new, specific term becomes a skill
        s = _skill_for(t)
        if s is None and (p := sg.pattern_for(t)):
            groups = g.term_groups.get(t) or ([t] if t in g.groups else [])
            domain = sg.domain_of(groups[0]) if groups else sg.domain_of(t)
            s = Skill(t, sg.category_for(t, groups, domain), [p], [], True,
                      soft=any(gr in sg.SOFT_GROUPS for gr in groups) or t in sg.SOFT_GROUPS or t in sg.SOFT_TERMS)
            SKILLS.append(s)
        if s is not None:
            resolved[t] = s.name
    for alias, canon in g.aliases.items():  # 2. aliases: one skill for both spellings
        a, c = _skill_for(alias), _skill_for(canon)
        if a is not None and c is not None and a is not c:
            keep, drop = (a, c) if SKILLS.index(a) < SKILLS.index(c) else (c, a)
            for rx in drop.aliases:
                _add_alias(keep, rx)
            SKILLS.remove(drop)
            resolved = {k: (keep.name if v == drop.name else v) for k, v in resolved.items()}
        else:
            keep = a or c
            other = canon if a is not None else alias
            if keep is not None and not keep.pattern.fullmatch(other) and (p := sg.pattern_for(other)):
                _add_alias(keep, p)
        if keep is not None:
            resolved[alias] = resolved[canon] = keep.name
    for grp, (_, members) in g.groups.items():  # 3. clusters, in skill names
        if grp in resolved:
            GROUP_SKILL[grp] = resolved[grp]
        names = list(dict.fromkeys(resolved[m] for m in members if m in resolved))
        GROUP_MEMBERS[grp] = names
        for n in names:
            SKILL_GROUPS.setdefault(n, []).append(grp)
    for t, home in g.home.items():
        if t in resolved:
            mine = SKILL_GROUPS.get(resolved[t], [])
            if home in g.groups:
                grp = home
            elif any(sg.domain_of(gr) == home for gr in g.groups):  # "Databases" names a domain: its group that holds the skill
                grp = next((gr for gr in mine if sg.domain_of(gr) == home), None) or next(gr for gr in g.groups if sg.domain_of(gr) == home)
            else:
                grp = next(iter(g.term_groups.get(home, [])), None)
            if grp:
                HOME[resolved[t]] = grp
    for grp, n in GROUP_SKILL.items():  # else a skill that names a group lives there (Observability -> DevOps & SRE)
        HOME.setdefault(n, grp)
    for n, groups in SKILL_GROUPS.items():  # else: the first group in the domain it appears in most
        doms = [sg.domain_of(gr) for gr in groups]
        best = max(dict.fromkeys(doms), key=doms.count)
        HOME.setdefault(n, groups[doms.index(best)])
    PAIRS.update((resolved[a], resolved[b]) for a, b in g.pairs if a in resolved and b in resolved and resolved[a] != resolved[b])


PAIRS: set[tuple[str, str]] = set()
_load_graph()
BY_NAME: dict[str, Skill] = {s.name.lower(): s for s in SKILLS}


def cluster(name: str) -> dict | None:
    """The skill's place in the graph: {"domain": "DevOps & SRE", "group": "CI/CD"}."""
    from .skillgraph import SHORT, domain_of
    grp = HOME.get(name)
    if not grp:
        return None
    return {"domain": SHORT.get(domain_of(grp), domain_of(grp)), "group": grp}


def related(name: str, have: set[str], limit: int = 3) -> list[dict]:
    """Skills in `have` that sit next to `name` in the graph. A hint for a missing keyword, never a claim:
    a tool in the same group (Azure ~ AWS), a part of what the job names (Generative AI <- RAG), or a pair the
    graph lists as related or alternative (LangGraph ~ LangChain)."""
    out: dict[str, str] = {}
    sk = BY_NAME.get(name.lower())
    tool = bool(sk) and sk.category != "concept"
    for a, b in PAIRS:
        if a == name and b in have:
            out.setdefault(b, "related")
    for grp, n in GROUP_SKILL.items():  # the job names a group; the resume shows one of its members
        if n == name:
            for m in GROUP_MEMBERS.get(grp, []):
                if m in have and m != name:
                    out.setdefault(m, f"part of {grp}")
    if tool:
        for grp in SKILL_GROUPS.get(name, []):  # another tool in a group of alternatives (mostly tools, e.g. Vector Databases)
            members = GROUP_MEMBERS.get(grp, [])
            if not _alternatives(members):
                continue
            for m in members:
                o = BY_NAME.get(m.lower())
                if m in have and m != name and o is not None and o.category != "concept":
                    out.setdefault(m, grp)
    return [{"skill": k, "via": v} for k, v in list(out.items())[:limit]]


def _alternatives(members: list[str]) -> bool:
    """A group is a set of alternatives when at least 70% of its members are tools, not concepts."""
    tools = [m for m in members if (o := BY_NAME.get(m.lower())) is not None and o.category != "concept"]
    return len(members) >= 2 and len(tools) / len(members) >= 0.7


def find(text: str) -> dict[str, list[re.Match]]:
    """All skills mentioned in text -> their matches."""
    out: dict[str, list[re.Match]] = {}
    for s in SKILLS:
        ms = list(s.pattern.finditer(text))
        if ms:
            out[s.name] = ms
    return out


def outermost(found: dict[str, list[re.Match]]) -> dict[str, list[re.Match]]:
    """Drop matches that sit inside a longer match of another skill: in "Spark SQL" the job asks for Spark SQL,
    not for Spark and SQL separately. (Used for job keywords only; a resume that says Spark SQL does show Spark.)"""
    spans = [(m.start(), m.end(), n) for n, ms in found.items() for m in ms]
    out: dict[str, list[re.Match]] = {}
    for n, ms in found.items():
        keep = [m for m in ms if not any(a <= m.start() and m.end() <= b and (b - a) > (m.end() - m.start()) and o != n for a, b, o in spans)]
        if keep:
            out[n] = keep
    return out


def implied_by(names: set[str]) -> dict[str, str]:
    """Skills implied by the given ones (one hop and two hops), mapped to the skill that implies them."""
    out: dict[str, str] = {}
    frontier = list(names)
    for _ in range(2):
        nxt = []
        for n in frontier:
            s = BY_NAME.get(n.lower())
            for imp in (s.implies if s else []):
                if imp not in names and imp not in out:
                    out[imp] = n
                    nxt.append(imp)
        frontier = nxt
    return out
