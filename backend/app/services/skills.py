"""Skill taxonomy: canonicalisation, implication and family-based partial credit.

The scoring engine never relies on exact string equality. "Django" implies "Python",
"PostgreSQL" implies "SQL", and an AWS requirement is partially met by Azure/GCP.
"""
import re
from functools import lru_cache

# canonical -> aliases (all lower-case)
TAXONOMY: dict[str, list[str]] = {
    # languages
    "python": ["python3", "py"],
    "java": [],
    "javascript": ["js", "ecmascript", "es6"],
    "typescript": ["ts"],
    "go": ["golang"],
    "rust": [],
    "c++": ["cpp"],
    "c#": ["csharp", "c sharp"],
    "ruby": [],
    "php": [],
    "kotlin": [],
    "swift": [],
    "scala": [],
    "r": ["r programming", "rstudio"],
    "sql": ["t-sql", "pl/sql", "plsql"],
    "bash": ["shell scripting", "shell"],
    # web / backend
    "fastapi": [],
    "django": ["django rest framework", "drf"],
    "flask": [],
    "spring boot": ["spring", "springboot"],
    "node.js": ["node", "nodejs", "express", "express.js"],
    "react": ["react.js", "reactjs", "next.js", "nextjs"],
    "angular": ["angularjs"],
    "vue": ["vue.js", "vuejs", "nuxt"],
    "html": ["html5"],
    "css": ["css3", "sass", "scss", "tailwind", "tailwindcss"],
    "rest api": ["rest", "restful", "restful apis", "rest apis", "api development", "api design"],
    "graphql": [],
    "grpc": [],
    "microservices": ["microservice", "service-oriented architecture", "soa"],
    "asyncio": ["async programming", "asynchronous programming"],
    # data stores
    "postgresql": ["postgres", "psql"],
    "mysql": ["mariadb"],
    "mongodb": ["mongo", "mongodb atlas"],
    "redis": [],
    "elasticsearch": ["opensearch", "elastic search"],
    "kafka": ["apache kafka"],
    "rabbitmq": [],
    "dynamodb": [],
    "snowflake": [],
    "bigquery": [],
    "sqlite": [],
    "cassandra": [],
    # cloud / devops
    "aws": ["amazon web services", "ec2", "s3", "lambda", "ecs", "eks"],
    "azure": ["microsoft azure"],
    "gcp": ["google cloud", "google cloud platform"],
    "docker": ["containers", "containerization", "dockerfile"],
    "kubernetes": ["k8s", "helm"],
    "terraform": ["infrastructure as code", "iac"],
    "ci/cd": ["cicd", "continuous integration", "continuous delivery", "github actions", "jenkins", "gitlab ci", "circleci"],
    "git": ["github", "gitlab", "version control"],
    "linux": ["unix"],
    "nginx": [],
    "prometheus": ["grafana", "observability"],
    # data / ml / ai
    "machine learning": ["ml", "scikit-learn", "sklearn", "xgboost"],
    "deep learning": ["neural networks", "cnn", "rnn"],
    "pytorch": [],
    "tensorflow": ["keras"],
    "nlp": ["natural language processing", "text mining"],
    "llm": ["large language models", "llms", "generative ai", "genai", "gpt", "prompt engineering"],
    "langchain": ["langgraph", "llamaindex"],
    "rag": ["retrieval augmented generation", "retrieval-augmented generation"],
    "computer vision": ["opencv", "image processing"],
    "pandas": ["numpy", "data wrangling"],
    "spark": ["pyspark", "apache spark"],
    "airflow": ["apache airflow", "dbt"],
    "data analysis": ["data analytics", "exploratory data analysis", "eda"],
    "statistics": ["statistical analysis", "hypothesis testing", "a/b testing"],
    "etl": ["data pipelines", "data pipeline", "elt"],
    "tableau": [],
    "power bi": ["powerbi"],
    "vector database": ["vector databases", "pinecone", "chromadb", "faiss", "weaviate", "pgvector", "qdrant"],
    "mlops": ["mlflow", "model deployment", "kubeflow"],
    # quality / practices
    "unit testing": ["pytest", "unittest", "jest", "tdd", "test-driven development", "junit"],
    "system design": ["distributed systems", "scalability", "software architecture"],
    "agile": ["scrum", "kanban"],
    "oauth": ["jwt", "authentication", "oauth2", "authorization"],
    "security": ["owasp", "application security"],
    # product / design / business
    "figma": ["ui design", "ux design", "wireframing", "prototyping"],
    "project management": ["jira", "stakeholder management"],
    "communication": [],
    "leadership": ["mentoring", "team lead", "people management", "tech lead"],
    "seo": ["search engine optimization"],
    "excel": ["microsoft excel", "advanced excel", "vlookup"],
    "salesforce": ["crm"],
    "sap": [],
}

# Having X implies having Y (credit 0.9).
IMPLIES: dict[str, list[str]] = {
    "django": ["python", "rest api"], "fastapi": ["python", "rest api", "asyncio"], "flask": ["python", "rest api"],
    "pandas": ["python"], "pytorch": ["python", "machine learning", "deep learning"],
    "tensorflow": ["python", "machine learning", "deep learning"],
    "postgresql": ["sql"], "mysql": ["sql"], "sqlite": ["sql"], "snowflake": ["sql"], "bigquery": ["sql"],
    "react": ["javascript", "html", "css"], "angular": ["javascript", "typescript"], "vue": ["javascript"],
    "node.js": ["javascript"], "typescript": ["javascript"], "spring boot": ["java", "rest api"],
    "kubernetes": ["docker"], "langchain": ["llm", "python"], "rag": ["llm", "vector database"],
    "deep learning": ["machine learning"], "nlp": ["machine learning"], "llm": ["nlp"],
    "spark": ["etl"], "airflow": ["etl", "python"], "mlops": ["machine learning", "docker"],
    "github actions": ["ci/cd"], "graphql": ["rest api"], "microservices": ["rest api"],
}

# Same-family skills give partial credit (0.3) when the exact one is missing.
FAMILIES: list[set[str]] = [
    {"aws", "azure", "gcp"},
    {"react", "angular", "vue"},
    {"postgresql", "mysql", "sqlite", "mongodb", "dynamodb", "cassandra"},
    {"kafka", "rabbitmq"},
    {"pytorch", "tensorflow"},
    {"django", "flask", "fastapi", "spring boot", "node.js"},
    {"java", "kotlin", "c#", "scala"},
    {"tableau", "power bi"},
    {"spark", "airflow", "etl"},
    {"docker", "kubernetes"},
]

_ALIAS_TO_CANON: dict[str, str] = {}
for canon, aliases in TAXONOMY.items():
    _ALIAS_TO_CANON[canon] = canon
    for a in aliases:
        _ALIAS_TO_CANON.setdefault(a, canon)


def canonical(skill: str) -> str:
    s = re.sub(r"\s+", " ", (skill or "").strip().lower())
    s = s.strip(".,;:()[]")
    return _ALIAS_TO_CANON.get(s, s)


def normalise_list(skills) -> list[str]:
    seen, out = set(), []
    for s in skills or []:
        c = canonical(str(s))
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def _pattern_for(term: str) -> re.Pattern:
    esc = re.escape(term)
    # word boundaries that also work for c++, c#, node.js
    return re.compile(rf"(?<![A-Za-z0-9+#]){esc}(?![A-Za-z0-9+#])", re.I)


@lru_cache(maxsize=1)
def _all_patterns() -> list[tuple[str, re.Pattern]]:
    pats = []
    for canon, aliases in TAXONOMY.items():
        for term in [canon, *aliases]:
            if len(term) <= 1 and term != "r":
                continue
            pats.append((canon, _pattern_for(term)))
    return pats


# single-letter / ambiguous skills need a stricter check
_STRICT = {"r", "go", "sap", "rest api", "shell", "ts", "py", "spring", "node", "mongo", "rest"}


def extract_skills(text: str) -> list[str]:
    """Taxonomy-based skill spotting in free text (fallback + augmentation of LLM output)."""
    found = []
    for canon, pat in _all_patterns():
        if canon in found:
            continue
        m = pat.search(text or "")
        if not m:
            continue
        if canon in {"r", "go"} and not re.search(
            rf"\b{canon}\b\s*(,|/|programming|language|developer|\(|\|)|skills[^\n]*\b{canon}\b", text, re.I
        ):
            continue
        found.append(canon)
    return found


def alias_terms(skill: str) -> list[str]:
    c = canonical(skill)
    return [c, *TAXONOMY.get(c, [])]


def find_evidence(skill: str, text: str, width: int = 170) -> str:
    """Return the sentence/line in `text` that best demonstrates `skill` ('' if none)."""
    if not text:
        return ""
    best = ""
    for term in alias_terms(skill):
        if len(term) < 2 and term != "r":
            continue
        m = _pattern_for(term).search(text)
        if m:
            start = max(text.rfind("\n", 0, m.start()), text.rfind(". ", 0, m.start()))
            start = 0 if start < 0 else start + 1
            end_candidates = [i for i in (text.find("\n", m.end()), text.find(". ", m.end())) if i != -1]
            end = min(end_candidates) if end_candidates else len(text)
            snippet = re.sub(r"\s+", " ", text[start:end]).strip(" -•*\t")
            if len(snippet) > width:
                mid = m.start() - start
                a = max(0, mid - width // 2)
                snippet = ("…" if a else "") + snippet[a : a + width] + "…"
            if snippet and (not best or ("," not in snippet and len(snippet) > 25)):
                best = snippet
                if "," not in snippet and len(snippet) > 25:
                    break
    return best


def expand_candidate_skills(skills: list[str]) -> dict[str, tuple[float, str]]:
    """candidate skills -> {skill: (credit, how)}; 'direct' 1.0, 'implied' 0.9, 'family' 0.3."""
    have: dict[str, tuple[float, str]] = {s: (1.0, "direct") for s in normalise_list(skills)}
    for s in list(have):
        for implied in IMPLIES.get(s, []):
            if implied not in have:
                have[implied] = (0.9, f"implied by {s}")
    direct = set(have)
    for fam in FAMILIES:
        members_have = fam & direct
        if not members_have:
            continue
        for other in fam - direct:
            if other not in have:
                have[other] = (0.3, f"related to {sorted(members_have)[0]}")
    return have


def match_skill(required: str, have: dict[str, tuple[float, str]]) -> tuple[float, str]:
    return have.get(canonical(required), (0.0, "missing"))
