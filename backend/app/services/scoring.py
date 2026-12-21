"""Deterministic, explainable scoring. Every number here can be reproduced by hand."""
import re
from typing import Optional

from . import skills as sk
from .resume_parser import parse_date

EDU_RANK = {"none": 0, "": 0, "highschool": 1, "diploma": 2, "bachelor": 3, "master": 4, "phd": 5}
DEFAULT_WEIGHTS = {"skills": 0.40, "experience": 0.20, "semantic": 0.15, "education": 0.10, "quality": 0.15}
MUST_WEIGHT, NICE_WEIGHT = 3.0, 1.0
GENERIC_TITLE_WORDS = {"senior", "junior", "lead", "staff", "principal", "sr", "jr", "engineer", "developer",
                       "specialist", "associate", "manager", "i", "ii", "iii", "the", "and", "of", "software"}


# ---------------------------------------------------------------- skills
def score_skills(job: dict, candidate_skills: list[str], resume_text: str) -> dict:
    have = sk.expand_candidate_skills(candidate_skills)
    must = sk.normalise_list(job.get("must_have_skills", []))
    nice = sk.normalise_list(job.get("nice_to_have_skills", []))
    matched, missing_must, missing_nice, partial_must = [], [], [], []
    num = den = 0.0
    must_credit = 0.0
    for kind, items, w in (("must", must, MUST_WEIGHT), ("nice", nice, NICE_WEIGHT)):
        for s in items:
            credit, how = sk.match_skill(s, have)
            den += w
            num += credit * w
            if kind == "must":
                must_credit += credit
            if credit >= 0.3:
                src = s if credit >= 1.0 else how.split(" ", 2)[-1]
                matched.append({"skill": s, "kind": kind, "credit": credit, "via": how,
                                "evidence": sk.find_evidence(src, resume_text)})
                if kind == "must" and credit < 0.9:
                    partial_must.append({"skill": s, "via": how})
            else:
                (missing_must if kind == "must" else missing_nice).append(s)
    score = (num / den) if den else 0.5
    return {
        "score": round(score * 100, 1),
        "must_coverage": round(must_credit / len(must), 3) if must else 1.0,
        "matched": matched, "partial_must": partial_must, "missing_must": missing_must, "missing_nice": missing_nice,
        "extra_skills": [s for s in sk.normalise_list(candidate_skills)
                         if s not in must and s not in nice][:15],
    }


# ---------------------------------------------------------------- experience
def _job_terms(job: dict) -> tuple[set[str], set[str]]:
    skill_terms = set()
    for s in [*job.get("must_have_skills", []), *job.get("nice_to_have_skills", [])]:
        skill_terms.update(t.lower() for t in sk.alias_terms(s) if len(t) > 2)
    title_terms = {w for w in re.findall(r"[a-z]+", job.get("title", "").lower())
                   if w not in GENERIC_TITLE_WORDS and len(w) > 2}
    title_terms |= {k.lower() for k in job.get("domain_keywords", []) if len(k) > 2}
    return skill_terms, title_terms


def score_experience(job: dict, profile: dict) -> dict:
    required = float(job.get("min_years_experience") or 0)
    total = float(profile.get("total_years_experience") or 0)
    skill_terms, title_terms = _job_terms(job)
    relevant, roles = 0.0, []
    for e in profile.get("experience", []):
        blob = f"{e.get('title','')} {e.get('description','')}".lower()
        hits = [t for t in skill_terms if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", blob)]
        t_hits = [t for t in title_terms if t in blob]
        yrs = float(e.get("years") or 0)
        strength = min(1.0, (len(hits) + len(t_hits)) / 4)
        rel = strength >= 0.5
        relevant += yrs * (strength if strength >= 0.25 else 0)
        roles.append({"title": e.get("title", ""), "company": e.get("company", ""), "years": yrs,
                      "relevant": rel, "signals": (hits + t_hits)[:5]})
    relevant = min(relevant, total) if total else relevant
    if required <= 0:
        ratio = min(1.0, 0.55 + 0.09 * relevant)
    else:
        ratio = min(1.0, (0.75 * relevant + 0.25 * total) / required)
    note = []
    if required and total >= required * 2.5:
        note.append("Significantly more experienced than required - check seniority/salary fit")
    if required and relevant < required * 0.6:
        note.append(f"Only ~{relevant:.1f} yrs of directly relevant experience vs {required:g} required")
    return {"score": round(ratio * 100, 1), "total_years": round(total, 1), "relevant_years": round(relevant, 1),
            "required_years": required, "roles": roles, "notes": note}


# ---------------------------------------------------------------- education
def score_education(job: dict, profile: dict) -> dict:
    need = EDU_RANK.get(job.get("education_level", "none"), 0)
    best = max([EDU_RANK.get(e.get("level", ""), 0) for e in profile.get("education", [])] or [0])
    certs = len(profile.get("certifications", []))
    if need == 0:
        score = 0.75 + (0.1 if best >= 3 else 0)
    elif best >= need:
        score = 1.0
    else:
        score = max(0.0, 1 - (need - best) * 0.35)
    score = min(1.0, score + min(0.1, 0.03 * certs))
    level = {v: k for k, v in EDU_RANK.items() if k}.get(best, "none")
    return {"score": round(score * 100, 1), "highest_level": level, "required_level": job.get("education_level", "none"),
            "certifications": profile.get("certifications", [])[:6]}


# ---------------------------------------------------------------- red-flag detection (deterministic)
def detect_flags(profile: dict) -> list[dict]:
    flags = []
    spans = []
    for e in profile.get("experience", []):
        a, b = parse_date(e.get("start", "")), parse_date(e.get("end") or "present")
        if a and b and b >= a:
            spans.append((a, b, e))
    spans.sort(key=lambda x: x[0])
    for prev, nxt in zip(spans, spans[1:]):
        gap = (nxt[0].year - prev[1].year) * 12 + nxt[0].month - prev[1].month
        if gap > 12:
            flags.append({"type": "employment_gap", "severity": "low",
                          "detail": f"~{gap} month gap between {prev[2].get('company') or prev[2].get('title')} and {nxt[2].get('company') or nxt[2].get('title')}"})
    short = [s for s in spans if ((s[1].year - s[0].year) * 12 + s[1].month - s[0].month) < 12]
    if len(spans) >= 3 and len(short) >= 3:
        flags.append({"type": "short_tenures", "severity": "medium",
                      "detail": f"{len(short)} of {len(spans)} roles lasted under 12 months"})
    if not profile.get("experience"):
        flags.append({"type": "no_experience_listed", "severity": "medium", "detail": "No dated work history could be parsed"})
    return flags


def heuristic_quality(profile: dict, text: str, skills_res: dict) -> float:
    """Fallback 'quality' score when no LLM is available: quantified impact, leadership, credentials."""
    quantified = len(re.findall(r"\b\d+(?:\.\d+)?\s?(?:%|x|k|m|\+|users|requests|ms|million|clients|customers|engineers)", text, re.I))
    lead = len(re.findall(r"\b(led|lead|mentored|managed|architected|designed|owned|founded|launched)\b", text, re.I))
    s = 40 + min(25, quantified * 5) + min(15, lead * 3) + min(5, len(profile.get("certifications", [])) * 2.5)
    s += 15 * skills_res.get("must_coverage", 0)
    return round(min(100.0, s), 1)


# ---------------------------------------------------------------- aggregation
def overall_from_components(components: dict, weights: Optional[dict] = None, must_coverage: float = 1.0) -> dict:
    w = dict(DEFAULT_WEIGHTS)
    if weights:
        w.update({k: float(v) for k, v in weights.items() if k in w})
    total = sum(w.values()) or 1.0
    w = {k: v / total for k, v in w.items()}
    raw = sum(components.get(k, 0) * w[k] for k in w)
    knockout = must_coverage < 0.5
    overall = min(raw, 55.0) if knockout else raw
    return {"overall": round(overall, 1), "raw": round(raw, 1), "knockout": knockout, "weights": {k: round(v, 3) for k, v in w.items()}}


def tier(overall: float, knockout: bool = False) -> str:
    if knockout:
        return "weak_match"
    return "strong_match" if overall >= 75 else "good_match" if overall >= 60 else "partial_match" if overall >= 45 else "weak_match"
