"""Skill knowledge graph (app/data/skill_knowledge_graph.csv): vocabulary, aliases, clusters, related-skill hints."""
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.tailor import kb
from app.tailor.engine import tailor
from app.tailor.jd import analyze
from app.tailor.resume_parse import parse

RESUME = """Asha Rao
asha@example.com | Pune, India
EXPERIENCE
Backend Intern | Acme | Pune May 2025 – Jul 2025
• Built REST APIs with Django and PostgreSQL, deployed on AWS
• Wrote Jest tests for the dashboard
SKILLS
Languages: Python, JavaScript
Tools: Django, PostgreSQL, AWS, Jest, Spark SQL
"""
JD = """Backend Engineer Intern
Requirements
- Python with Flask, MySQL, Microsoft Azure and Kubernetes
- Spark SQL and Snowflake for reporting data
Nice to have
- Playwright end-to-end tests, Pinecone, LangGraph
"""


def test_the_graph_adds_vocabulary_beyond_the_curated_skills():
    assert len(kb.SKILLS) > kb.CURATED + 1000
    found = kb.find("Built RAG with LangGraph and Pinecone, Snowflake + dbt models, Helm charts and Grafana dashboards")
    assert {"RAG", "LangGraph", "Pinecone", "Snowflake", "dbt", "Helm", "Grafana"} <= set(found)


def test_aliases_read_as_one_skill():
    assert "CI/CD" in kb.find("CICD pipelines") and "Kubernetes" in kb.find("k8s clusters")
    assert set(kb.find("HuggingFace transformers")) >= {"Hugging Face"}
    assert "Infrastructure as code" in kb.find("Infrastructure-as-Code with Pulumi")
    assert kb._skill_for("Full-Stack Development").name == "Full stack development"  # one skill, not two


def test_ordinary_words_are_not_skills():
    text = ("Equal opportunity regardless of genetic information. A safe, fluent communicator with a growth mindset who will "
            "design and build reports. var x = 1. Find us on LinkedIn.")
    assert kb.find(text).keys() <= {"Communication"}


def test_acronyms_and_short_names_match_their_exact_case():
    assert "SAFe" in kb.find("Scaled Agile (SAFe)") and "SAFe" not in kb.find("a safe place")
    assert "RAG" in kb.find("RAG pipelines") and "RAG" not in kb.find("a rag and a towel")


def test_job_keywords_take_the_longest_name():
    names = {k.name for k in analyze("Data Intern\nRequirements\n- Spark SQL and REST APIs").keywords}
    assert "Spark SQL" in names and "Spark" not in names and "SQL" not in names
    assert {"Spark SQL", "Spark", "SQL"} <= set(kb.find("Tuned Spark SQL jobs"))  # a resume that says Spark SQL does show Spark


def test_every_keyword_gets_a_cluster():
    assert kb.cluster("Kubernetes") == {"domain": "DevOps & SRE", "group": "Container Orchestration"}
    assert kb.cluster("Redis")["domain"] == "Databases" and kb.cluster("Observability")["domain"] == "DevOps & SRE"
    assert kb.cluster("Playwright")["domain"] == "Testing & QA"


def test_related_skills_are_alternatives_not_loose_neighbours():
    have = {"AWS", "PostgreSQL", "Docker", "FAISS", "Jest", "Django"}
    assert [r["skill"] for r in kb.related("MySQL", have)] == ["PostgreSQL"]
    assert "AWS" in [r["skill"] for r in kb.related("Azure", have)]
    assert "FAISS" in [r["skill"] for r in kb.related("Pinecone", have)]
    assert kb.related("Kubernetes", have) == []  # both are listed under "DevOps", but Docker is no stand-in for Kubernetes


def test_related_skills_are_shown_and_never_written_into_the_resume():
    res = tailor(parse(RESUME), analyze(JD, "Backend Engineer Intern"))
    st = {s.kw.name: s for s in res.statuses}
    assert st["MySQL"].status == "missing" and [r["skill"] for r in st["MySQL"].related] == ["PostgreSQL"]
    assert st["Azure"].status == "missing" and "AWS" in [r["skill"] for r in st["Azure"].related]
    assert st["Spark SQL"].status == "present"
    from app.tailor.pdftext import pdf_text
    from app.tailor.render import resume_pdf
    text = pdf_text(resume_pdf(res.resume)[0])
    for absent in ("MySQL", "Azure", "Kubernetes", "Flask", "Snowflake", "Playwright", "Pinecone"):
        assert absent.lower() not in text.lower()


def test_tailor_api_returns_clusters_and_related_skills():
    with TestClient(app) as c:
        assert c.post("/api/v1/session").status_code == 200
        d = c.post("/api/v1/tailor", files={"resume": ("asha.txt", RESUME.encode(), "text/plain")}, data={"jd_text": JD * 2},
                   headers={"X-User-Id": "test-skillgraph"}).json()
    kw = {k["name"]: k for k in d["keywords"]}
    assert kw["MySQL"]["related"][0]["skill"] == "PostgreSQL" and kw["MySQL"]["cluster"]["domain"] == "Databases"
    assert all(k["cluster"] is None or set(k["cluster"]) == {"domain", "group"} for k in d["keywords"])
    assert "MySQL" not in d["tailored_text"]


def test_dataset_ships_with_the_app():
    assert (Path(kb.__file__).resolve().parent.parent / "data" / "skill_knowledge_graph.csv").exists()
