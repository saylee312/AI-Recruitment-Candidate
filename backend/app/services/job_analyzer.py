"""Turn a raw job description into structured, editable requirements."""
import re

from . import skills as sk
from .llm import llm, LLMUnavailable

SYSTEM = """You analyse job descriptions for a recruiting platform. Return ONLY JSON:
{"title": str, "seniority": "intern|junior|mid|senior|lead|principal|", "location": str, "employment_type": str,
 "responsibilities": [str] (max 7, short), "must_have_skills": [str] (hard requirements, concise skill names),
 "nice_to_have_skills": [str], "min_years_experience": number, "education_level": "none|highschool|diploma|bachelor|master|phd",
 "domain_keywords": [str] (industry/domain terms, max 5)}
Only include skills that are explicitly asked for. Prefer canonical names (e.g. "PostgreSQL", "Kubernetes", "REST API")."""

NICE_MARKERS = re.compile(r"(nice to have|preferred|bonus|plus\b|good to have|desirable|advantage|optional)", re.I)


def heuristic(description: str, title: str = "") -> dict:
    lines = [l.strip(" -•*\t") for l in description.splitlines() if l.strip()]
    title = title or (re.split(r"[.|:–—]\s|\s-\s", lines[0])[0][:80].strip() if lines else "")
    m = NICE_MARKERS.search(description)
    split = m.start() if m else len(description)
    must = sk.extract_skills(description[:split])
    nice = [s for s in sk.extract_skills(description[split:]) if s not in must]
    yrs = [int(x) for x in re.findall(r"(\d{1,2})\+?\s*(?:-\s*\d+\s*)?(?:years|yrs)", description, re.I)]
    edu = "none"
    for lvl, pat in [("phd", r"ph\.?d|doctorate"), ("master", r"master|m\.?s\.?c|mba"), ("bachelor", r"bachelor|b\.?tech|b\.?sc|b\.?e\b|degree")]:
        if re.search(pat, description, re.I):
            edu = lvl
            break
    resp, in_resp = [], False
    for l in lines:
        if re.match(r"(key )?(responsibilities|what you'?ll do|duties)", l, re.I):
            in_resp = True
            continue
        if in_resp and re.match(r"(requirements|qualifications|skills|what you|nice)", l, re.I):
            break
        if in_resp and 10 < len(l) < 200:
            resp.append(l)
    sen = next((s for s in ("principal", "lead", "senior", "junior", "intern") if re.search(rf"\b{s}\b", title + description[:300], re.I)), "")
    return {"title": title, "seniority": sen, "location": "", "employment_type": "Full-time", "responsibilities": resp[:7],
            "must_have_skills": must, "nice_to_have_skills": nice, "min_years_experience": float(min(yrs) if yrs else 0),
            "education_level": edu, "domain_keywords": []}


async def analyze(description: str, title: str = "") -> tuple[dict, str]:
    base = heuristic(description, title)
    if not llm.available:
        return base, "heuristic"
    try:
        d = await llm.json_call(SYSTEM, f"TITLE HINT: {title}\n\nJOB DESCRIPTION:\n{description[:9000]}", fast=True, max_tokens=1200)
    except LLMUnavailable:
        return base, "heuristic"
    out = dict(base)
    for k in ("title", "seniority", "location", "employment_type"):
        if isinstance(d.get(k), str) and d[k].strip():
            out[k] = d[k].strip()
    for k in ("responsibilities", "domain_keywords"):
        if isinstance(d.get(k), list):
            out[k] = [str(x) for x in d[k]][:8]
    for k in ("must_have_skills", "nice_to_have_skills"):
        if isinstance(d.get(k), list):
            out[k] = sk.normalise_list(d[k])
    # make sure obvious taxonomy skills are not silently dropped
    known = set(out["must_have_skills"]) | set(out["nice_to_have_skills"])
    out["must_have_skills"] += [s for s in base["must_have_skills"] if s not in known][:3]
    try:
        out["min_years_experience"] = float(d.get("min_years_experience", base["min_years_experience"]) or 0)
    except (TypeError, ValueError):
        pass
    if d.get("education_level") in {"none", "highschool", "diploma", "bachelor", "master", "phd"}:
        out["education_level"] = d["education_level"]
    return out, "llm"
