"""Skill vocabulary shared by the offline reader and the matcher.

Three jobs:
  * VOCAB      - canonical skill name -> regex that finds it in free text
  * IMPLIES    - a posting's umbrella term ("AI / ML frameworks") is met by any of these concrete skills
  * near_miss  - flags likely typos in a resume ("QLoFA" vs "QLoRA") without ever rewriting them
"""
from __future__ import annotations

import difflib
import re

VOCAB: dict[str, re.Pattern] = {k: re.compile(v, re.I) for k, v in {
    # languages
    "Python": r"\bpython\b", "Java": r"\bjava\b(?!\s*script)", "JavaScript": r"javascript|\bjs\b", "TypeScript": r"typescript",
    "C#": r"(?<![\w])c#", ".NET": r"\.net\b", "C++": r"c\+\+", "Go": r"\bgolang\b",
    "Rust": r"\brust\b", "Kotlin": r"kotlin", "Swift": r"\bswift\b", "Dart": r"\bdart\b", "PHP": r"\bphp\b", "Bash": r"\bbash\b",
    "SQL": r"\bsql\b",
    # data stores
    "PostgreSQL": r"postgres", "MySQL": r"mysql", "MongoDB": r"mongo", "Redis": r"\bredis\b", "DynamoDB": r"dynamodb",
    "TimescaleDB": r"timescale", "Supabase": r"supabase", "Elasticsearch": r"elasticsearch|opensearch",
    # web
    "Django": r"django", "FastAPI": r"fastapi", "Flask": r"\bflask\b", "React": r"\breact(?:\.js)?\b(?!\s+native)",
    "React Native": r"react native", "Next.js": r"next\.?js", "Vue.js": r"\bvue", "Angular": r"\bangular\b",
    "Node.js": r"node\.?js|\bnode\b", "Express": r"\bexpress(?:\.js)?\b", "GraphQL": r"graphql", "HTML": r"\bhtml",
    "CSS": r"\bcss\b", "Tailwind CSS": r"tailwind", "REST APIs": r"\brest(?:ful)?(?:\s+apis?)?\b", "WebSockets": r"websocket",
    "Spring Boot": r"spring boot", "Flutter": r"flutter", "Android": r"\bandroid\b",
    # infra
    "Docker": r"docker", "Kubernetes": r"kubernetes|\bk8s\b", "AWS": r"\baws\b|amazon web services", "GCP": r"\bgcp\b|google cloud",
    "Azure": r"\bazure\b", "Terraform": r"terraform", "CI/CD": r"\bci\s*/\s*cd\b|github actions|gitlab ci|jenkins",
    "Git": r"\bgit\b(?!hub)", "GitHub Actions": r"github actions", "Linux": r"linux|unix", "Kafka": r"kafka",
    "Prometheus": r"prometheus", "Grafana": r"grafana", "MLflow": r"mlflow", "Celery": r"celery", "eBPF": r"\bebpf\b",
    "WebAssembly": r"\bwasm\b|webassembly",
    # ML / data
    "Machine Learning": r"machine learning|\bml\b", "Deep Learning": r"deep learning", "PyTorch": r"pytorch|\btorch\b",
    "TensorFlow": r"tensorflow", "Keras": r"\bkeras\b", "Scikit-learn": r"scikit[- ]?learn|sklearn", "Pandas": r"\bpandas\b",
    "NumPy": r"\bnumpy\b", "NLP": r"\bnlp\b|natural language processing", "Computer Vision": r"computer vision", "OpenCV": r"\bopencv\b",
    "Reinforcement Learning": r"reinforcement learning|\brl\b|\bppo\b", "LLMs": r"\bllms?\b|large language model|llm fine[- ]?tuning",
    "LoRA / QLoRA": r"\bq?lora\b", "ONNX": r"\bonnx\b", "TensorRT": r"tensorrt", "Hugging Face": r"hugging ?face|transformers\b",
    "LangChain": r"langchain", "RAG": r"\brag\b|retrieval[- ]augmented", "Statistics": r"statistic", "Data Analysis": r"data analysis|data analytics",
    "Data Structures and Algorithms": r"data structures|\bdsa\b", "Spark": r"\bspark\b|pyspark", "Prophet": r"\bprophet\b",
    "Time-series Analysis": r"time[- ]series",
}.items()}

# display-name overrides so "machine learning" and "Machine learning" don't become two skills
_ALIASES = {"machine learning": "Machine Learning", "deep learning": "Deep Learning", "computer vision": "Computer Vision",
            "reinforcement learning": "Reinforcement Learning", "llm fine-tuning": "LLMs", "llm": "LLMs", "ci/cd": "CI/CD",
            "postgres": "PostgreSQL", "nodejs": "Node.js", "node": "Node.js", "k8s": "Kubernetes", "scikit learn": "Scikit-learn",
            "sklearn": "Scikit-learn", "restful apis": "REST APIs", "rest": "REST APIs", "wasm": "WebAssembly", "wasm/wasmtime": "WebAssembly"}

# a posting asking for the umbrella term is met by any concrete skill listed here
IMPLIES: dict[str, set[str]] = {
    "AI / ML frameworks": {"PyTorch", "TensorFlow", "Keras", "Scikit-learn", "Hugging Face", "LangChain"},
    "LLM frameworks": {"LangChain", "Hugging Face", "LLMs", "LoRA / QLoRA"},
    "Machine Learning": {"Machine Learning", "Deep Learning", "PyTorch", "TensorFlow", "Scikit-learn", "Reinforcement Learning", "Computer Vision", "NLP"},
    "Computer Vision": {"Computer Vision", "OpenCV"},
    "Data Analysis": {"Pandas", "NumPy", "Statistics", "SQL", "Data Analysis"},
    "Cloud technologies": {"AWS", "GCP", "Azure", "Kubernetes", "Docker", "Terraform"},
    "REST APIs": {"REST APIs", "FastAPI", "Django", "Flask", "Express", "Node.js", "Spring Boot", "GraphQL"},
}


def canon_skill(name: str) -> str:
    n = name.strip().lower()
    if n in _ALIASES:
        return _ALIASES[n]
    for k in VOCAB:
        if k.lower() == n:
            return k
    for k, r in VOCAB.items():
        if r.fullmatch(name.strip()):
            return k
    return name.strip()


def skills_in(text: str) -> list[str]:
    return [k for k, r in VOCAB.items() if r.search(text)]


def satisfied(job_skill: str, mine: set[str]) -> bool:
    """mine: lowercase canonical names of the candidate's skills."""
    if job_skill.lower() in mine:
        return True
    return any(x.lower() in mine for x in IMPLIES.get(job_skill, ()))


_TERMS = sorted({"QLoRA", "LoRA", "PyTorch", "TensorFlow", "Kubernetes", "PostgreSQL", "TypeScript", "JavaScript", "FastAPI", "Docker",
                 "Terraform", "Scikit-learn", "LangChain", "Prometheus", "Grafana", "Kafka", "Redis", "GraphQL", "MongoDB", "Django"})


def near_miss(text: str) -> list[dict]:
    """Tokens that are one or two letters away from a known term. Reported, never changed."""
    seen, out = set(), []
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{3,}", text):
        for part in re.split(r"[/]", tok.strip(".-")):
            part = part.strip(".-")
            if len(part) < 4 or part in seen:
                continue
            seen.add(part)
            if part in _TERMS or part.lower() in {t.lower() for t in _TERMS}:
                continue
            m = difflib.get_close_matches(part, _TERMS, n=1, cutoff=0.8)
            if m and abs(len(m[0]) - len(part)) <= 1 and part[0].lower() == m[0][0].lower():
                out.append({"issue": f"“{part}” looks like a typo for “{m[0]}”", "evidence": part})
    return out
