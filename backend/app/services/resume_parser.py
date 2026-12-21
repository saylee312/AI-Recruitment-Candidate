"""Resume text extraction + structured profile extraction (LLM first, heuristics as fallback)."""
import io
import logging
import re
from datetime import date

from . import skills as sk
from .llm import llm, LLMUnavailable
from .privacy import redact_identity

log = logging.getLogger("hirewise.parser")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

PROFILE_SYSTEM = """You are a precise resume parser. Extract a structured profile from the resume text.
Return ONLY a JSON object with exactly these keys:
{
 "name": str, "email": str, "phone": str, "location": str,
 "headline": str (current/most recent role, <=12 words),
 "summary": str (2 sentences, factual, neutral),
 "skills": [str] (technical + professional skills explicitly present in the text),
 "total_years_experience": number,
 "experience": [{"title": str, "company": str, "start": "YYYY-MM" or "YYYY", "end": "YYYY-MM" or "YYYY" or "present", "description": str (<=300 chars, achievements & tech used)}],
 "education": [{"degree": str, "level": "highschool|diploma|bachelor|master|phd", "field": str, "institution": str, "year": str}],
 "certifications": [str], "languages": [str], "links": [str]
}
Rules: never invent information; use "" or [] when absent; skills must appear in the resume; dates as written."""


# ------------------------------------------------------------- text extraction
def extract_text(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    elif name.endswith(".docx"):
        import docx

        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        text = "\n".join(parts)
    elif name.endswith((".txt", ".md", ".text", ".rtf", ".json")):
        text = data.decode("utf-8", errors="ignore")
    else:
        raise ValueError(f"Unsupported file type: {filename}. Use PDF, DOCX or TXT.")
    text = re.sub(r"[ \t]+", " ", text.replace("\r", ""))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 40:
        raise ValueError("Could not extract readable text (scanned image PDF?). Upload a text-based file.")
    return text


# ------------------------------------------------------------- dates / durations
def parse_date(s: str):
    s = (s or "").strip().lower()
    if not s:
        return None
    if s in {"present", "current", "now", "ongoing", "till date", "to date", "today"}:
        return date.today()
    m = re.search(r"(\d{4})[-/](\d{1,2})", s)
    if m:
        return date(int(m[1]), min(12, max(1, int(m[2]))), 1)
    m = re.search(r"([a-z]{3})[a-z]*\.?,?\s+(\d{4})", s)
    if m and m[1] in MONTHS:
        return date(int(m[2]), MONTHS[m[1]], 1)
    m = re.search(r"\b(19|20)\d{2}\b", s)
    if m:
        return date(int(m[0]), 1, 1)
    return None


def role_years(start: str, end: str) -> float:
    a, b = parse_date(start), parse_date(end or "present")
    if not a or not b or b < a:
        return 0.0
    return round(((b.year - a.year) * 12 + (b.month - a.month)) / 12, 2)


def merged_years(exps: list[dict]) -> float:
    """Total experience with overlapping roles merged (no double counting)."""
    spans = []
    for e in exps:
        a, b = parse_date(e.get("start", "")), parse_date(e.get("end") or "present")
        if a and b and b >= a:
            spans.append((a.year * 12 + a.month, b.year * 12 + b.month))
    spans.sort()
    total, cur = 0, None
    for s, e in spans:
        if cur is None:
            cur = [s, e]
        elif s <= cur[1]:
            cur[1] = max(cur[1], e)
        else:
            total += cur[1] - cur[0]
            cur = [s, e]
    if cur:
        total += cur[1] - cur[0]
    return round(total / 12, 1)


# ------------------------------------------------------------- heuristic fallback
EDU_PATTERNS = [
    ("phd", r"\b(ph\.?d|doctorate|doctor of philosophy)\b"),
    ("master", r"\b(m\.?sc|m\.?tech|m\.?s\b|mba|m\.?e\b|master'?s?|m\.?c\.?a)\b"),
    ("bachelor", r"\b(b\.?sc|b\.?tech|b\.?e\b|b\.?s\b|b\.?a\b|bca|bachelor'?s?|undergraduate degree)\b"),
    ("diploma", r"\b(diploma|associate degree)\b"),
    ("highschool", r"\b(high school|secondary school|12th|hsc)\b"),
]
MONTH_RE = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE_RE = rf"(?:{MONTH_RE}\.?,?\s+)?(?:19|20)\d{{2}}(?:[-/]\d{{1,2}})?"
RANGE_RE = re.compile(
    rf"({DATE_RE})\s*(?:-|–|—|to)\s*"
    rf"(present|current|now|ongoing|{DATE_RE})", re.I)

EXPERIENCE_HEADINGS = {
    "experience", "work experience", "professional experience", "employment history",
    "work history", "career history", "relevant experience", "internships",
    "internship experience",
}
OTHER_SECTION_HEADINGS = {
    "education", "educational background", "academic background", "academic qualifications",
    "qualifications", "skills", "technical skills", "projects", "personal projects",
    "certifications", "certificates", "publications", "awards", "achievements",
    "languages", "volunteering", "interests", "summary", "professional summary",
    "profile", "objective",
}


def _section_heading(line: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", line.lower()).split())


def heuristic_profile(text: str) -> dict:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    email = (re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text) or [""])[0]
    phone = (re.search(r"(\+?\d[\d\s().-]{8,}\d)", text) or [""])[0].strip()
    name = ""
    for l in lines[:6]:
        if "@" in l or re.search(r"\d", l) or len(l.split()) > 5:
            continue
        name = l.title() if l.isupper() else l
        break
    skills = sk.extract_skills(text)

    experience = []
    has_experience_section = any(_section_heading(line) in EXPERIENCE_HEADINGS for line in lines)
    section = None if has_experience_section else "experience"
    for i, l in enumerate(lines):
        heading = _section_heading(l)
        if heading in EXPERIENCE_HEADINGS:
            section = "experience"
            continue
        if heading in OTHER_SECTION_HEADINGS:
            section = "other"
            continue
        if section != "experience":
            continue
        m = RANGE_RE.search(l)
        if not m:
            continue
        head = (RANGE_RE.sub("", l).strip(" -–—|,()") or (lines[i - 1] if i else ""))
        desc = " ".join(lines[i + 1 : i + 4])[:300]
        title, company = head, ""
        for sep in (" at ", " | ", " - ", " – ", ", "):
            if sep in head:
                title, company = [p.strip() for p in head.split(sep, 1)]
                break
        experience.append({"title": title[:90], "company": company[:90], "start": m[1], "end": m[2].lower(), "description": desc})
    education = []
    for l in lines:
        for level, pat in EDU_PATTERNS:
            if re.search(pat, l, re.I):
                yr = (re.search(r"(19|20)\d{2}", l) or [""])[0]
                education.append({"degree": l[:120], "level": level, "field": "", "institution": "", "year": yr})
                break
    total = merged_years(experience)
    if not total:
        m = re.findall(r"(\d{1,2})\+?\s*(?:years|yrs)", text, re.I)
        total = float(max(map(int, m))) if m else 0.0
    headline = experience[0]["title"] if experience else (lines[1][:80] if len(lines) > 1 else "")
    return {
        "name": name or "Unknown candidate", "email": email, "phone": phone, "location": "",
        "headline": headline, "summary": " ".join(lines[1:4])[:300], "skills": skills,
        "total_years_experience": total, "experience": experience, "education": education[:4],
        "certifications": [l[:100] for l in lines if re.search(r"certif", l, re.I)][:5],
        "languages": [], "links": re.findall(r"(?:https?://|www\.)\S+|linkedin\.com/\S+|github\.com/\S+", text)[:5],
    }


# ------------------------------------------------------------- main entry
async def extract_profile(text: str, blind: bool = False) -> tuple[dict, str]:
    """Returns (profile, method) where method is 'llm' or 'heuristic'."""
    base = heuristic_profile(text)
    profile, method = base, "heuristic"
    if llm.available:
        try:
            parse_text = redact_identity(text, base) if blind else text
            data = await llm.json_call(PROFILE_SYSTEM, f"RESUME TEXT:\n{parse_text[:14000]}", fast=True, max_tokens=2500)
            profile = _merge(data, base)
            if blind:
                for key in ("name", "email", "phone", "links"):
                    profile[key] = base[key]
            method = "llm"
        except LLMUnavailable as e:
            log.warning("LLM profile extraction failed (%s) - using heuristics", e)
    return _finalise(profile, text), method


def _merge(llm_data: dict, base: dict) -> dict:
    out = dict(base)
    for k in ("name", "email", "phone", "location", "headline", "summary"):
        v = llm_data.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()
    for k in ("skills", "certifications", "languages", "links"):
        v = llm_data.get(k)
        if isinstance(v, list):
            out[k] = [str(x).strip() for x in v if str(x).strip()]
    if isinstance(llm_data.get("experience"), list) and llm_data["experience"]:
        out["experience"] = [
            {k: str(e.get(k, "") or "") for k in ("title", "company", "start", "end", "description")}
            for e in llm_data["experience"] if isinstance(e, dict)
        ]
    if isinstance(llm_data.get("education"), list) and llm_data["education"]:
        out["education"] = [
            {k: str(e.get(k, "") or "") for k in ("degree", "level", "field", "institution", "year")}
            for e in llm_data["education"] if isinstance(e, dict)
        ]
    try:
        out["total_years_experience"] = float(llm_data.get("total_years_experience") or base["total_years_experience"])
    except (TypeError, ValueError):
        pass
    return out


def _finalise(p: dict, text: str) -> dict:
    # augment skills with taxonomy hits (LLM can miss some) and canonicalise
    p["skills"] = sk.normalise_list([*p.get("skills", []), *sk.extract_skills(text)])
    for e in p.get("experience", []):
        e["years"] = role_years(e.get("start", ""), e.get("end", ""))
    merged = merged_years(p.get("experience", []))
    if merged:  # computed value beats model arithmetic
        p["total_years_experience"] = merged
    for e in p.get("education", []):
        if e.get("level") not in {"highschool", "diploma", "bachelor", "master", "phd"}:
            e["level"] = next((lv for lv, pat in EDU_PATTERNS if re.search(pat, e.get("degree", ""), re.I)), "")
    p["name"] = p.get("name") or "Unknown candidate"
    return p


def chunk_profile(profile: dict, text: str) -> list[dict]:
    """Chunks for the vector store: summary, skills, each role, education, plus paragraph windows."""
    chunks = []
    chunks.append({"section": "summary", "text": f"{profile.get('headline','')}. {profile.get('summary','')}".strip(". ")})
    if profile.get("skills"):
        chunks.append({"section": "skills", "text": "Skills: " + ", ".join(profile["skills"])})
    for e in profile.get("experience", []):
        t = f"{e.get('title','')} at {e.get('company','')} ({e.get('start','')} - {e.get('end','')}). {e.get('description','')}"
        chunks.append({"section": "experience", "text": t})
    for e in profile.get("education", []):
        chunks.append({"section": "education", "text": f"{e.get('degree','')} {e.get('field','')} {e.get('institution','')} {e.get('year','')}"})
    # raw paragraph windows keep evidence close to the original wording
    safe_text = redact_identity(text, profile)
    paras = [p.strip() for p in re.split(r"\n\s*\n", safe_text) if len(p.strip()) > 40]
    for p in paras[:12]:
        chunks.append({"section": "resume", "text": re.sub(r"[ |]{2,}", " ", p)[:700]})
    return [
        {**c, "text": redact_identity(c["text"], profile)}
        for c in chunks
        if len(c["text"]) > 15
    ]
