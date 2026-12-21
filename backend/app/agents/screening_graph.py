"""LangGraph screening agent.

    skill_match -> experience_eval -> education_eval -> retrieve_evidence (RAG)
         -> [llm_assess | heuristic_assess] -> verify_evidence --(ungrounded quotes?)--> llm_assess (retry)
         -> finalize

The *verify_evidence* node is the agentic self-check: every quote the LLM cites as evidence
must exist in the candidate's resume. If too many don't, the agent loops back once with a
corrective instruction. Unverifiable quotes are never shown as evidence.
"""
import logging
import operator
import re
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from ..services import scoring, skills as sk
from ..services.llm import llm, LLMUnavailable
from ..services.privacy import redact_identity
from ..services.vector_store import vector_store

log = logging.getLogger("hirewise.agent")


class ScreenState(TypedDict, total=False):
    job: dict
    candidate: dict
    resume_text: str
    profile: dict
    blind: bool
    use_llm: bool
    skills: dict
    experience: dict
    education: dict
    semantic: dict
    evidence_chunks: list
    assessment: dict
    attempts: int
    feedback: str
    grounding: float
    flags: list
    llm_error: str
    result: dict
    trace: Annotated[list, operator.add]


def _t(step: str, detail: str, t0: float) -> dict:
    return {"step": step, "detail": detail, "ms": int((time.perf_counter() - t0) * 1000)}


# ------------------------------------------------------------------ helpers
def redact(text: str, profile: dict) -> str:
    """Blind-screening redaction: remove identity and contact details."""
    return redact_identity(text, profile)


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9+# ]+", " ", s.lower()).split())


def quote_grounded(quote: str, text_norm: str) -> bool:
    q = _norm(quote.replace("…", " "))
    if len(q) < 12:
        return False
    if q in text_norm:
        return True
    toks = q.split()
    if len(toks) < 4:
        return False
    sh = [" ".join(toks[i : i + 3]) for i in range(len(toks) - 2)]
    return sum(1 for s in sh if s in text_norm) / len(sh) >= 0.8


def _compact_profile(p: dict) -> dict:
    return {
        "headline": p.get("headline"), "total_years_experience": p.get("total_years_experience"),
        "skills": p.get("skills", [])[:40],
        "experience": [{"title": e.get("title"), "company": e.get("company"),
                        "period": f"{e.get('start','')} - {e.get('end','')}", "years": e.get("years"),
                        "description": (e.get("description") or "")[:260]} for e in p.get("experience", [])[:6]],
        "education": [f"{e.get('degree','')} {e.get('institution','')} {e.get('year','')}".strip() for e in p.get("education", [])],
        "certifications": p.get("certifications", [])[:5],
    }


ASSESS_SYSTEM = """You are a senior technical recruiter producing an evidence-based screening assessment.
Judge the candidate ONLY against the job requirements, using ONLY facts present in the candidate material.
Ignore name, gender, age, nationality or any protected attribute. Do not speculate about unlisted skills.

Return ONLY JSON:
{
 "fit_score": integer 0-100 (holistic fit: depth, recency and impact of relevant work - not just keyword overlap),
 "summary": "2-3 sentence recruiter-ready verdict",
 "strengths": [{"point": "short claim", "evidence": "VERBATIM quote (<=25 words) copied from the RESUME EXCERPTS"}],
 "gaps": [{"point": "what is missing/weak vs the job", "severity": "high|medium|low"}],
 "red_flags": ["only if genuinely concerning and evidenced"],
 "transferable_skills": ["adjacent skills that partially cover a gap"],
 "confidence": number 0-1
}
Give 3-5 strengths, 0-4 gaps. Evidence quotes MUST be copied exactly from the resume excerpts - never paraphrased."""


# ------------------------------------------------------------------ nodes
def skill_match(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    res = scoring.score_skills(state["job"], state["profile"].get("skills", []), state["resume_text"])
    n_m = len([m for m in res["matched"] if m["kind"] == "must"])
    n_must = n_m + len(res["missing_must"])
    return {"skills": res, "trace": [_t("skill_match", f"{n_m}/{n_must} must-have skills matched; score {res['score']}", t0)]}


def experience_eval(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    res = scoring.score_experience(state["job"], state["profile"])
    flags = scoring.detect_flags(state["profile"])
    return {"experience": res, "flags": flags,
            "trace": [_t("experience_eval", f"{res['relevant_years']}y relevant / {res['total_years']}y total vs {res['required_years']:g}y required; {len(flags)} flag(s)", t0)]}


def education_eval(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    res = scoring.score_education(state["job"], state["profile"])
    return {"education": res, "trace": [_t("education_eval", f"highest={res['highest_level']} required={res['required_level']} score {res['score']}", t0)]}


async def retrieve_evidence(state: ScreenState) -> dict:
    """RAG step: pull the candidate's passages most relevant to the role from the vector DB."""
    t0 = time.perf_counter()
    job, cid = state["job"], state["candidate"]["id"]
    q_main = f"{job['title']}. {job.get('description','')[:700]}"
    q_resp = " ".join(job.get("responsibilities", [])[:6]) or " ".join(job.get("must_have_skills", []))
    hits_main = await vector_store.query(q_main, n=4, candidate_ids=[cid])
    hits_resp = await vector_store.query(q_resp, n=3, candidate_ids=[cid]) if q_resp else []
    seen, chunks = set(), []
    for h in sorted(hits_main + hits_resp, key=lambda x: -x["similarity"]):
        if state.get("blind"):
            h = {**h, "text": redact_identity(h["text"], state["candidate"].get("profile", {}))}
        if h["text"] not in seen:
            seen.add(h["text"])
            chunks.append(h)
    top = [h["similarity"] for h in hits_main[:3]] or [0.0]
    avg = sum(top) / len(top)
    sem = round(vector_store.normalise(avg) * 100, 1)
    return {"evidence_chunks": chunks[:6],
            "semantic": {"score": sem, "avg_similarity": round(avg, 3), "backend": vector_store.backend},
            "trace": [_t("retrieve_evidence", f"{len(chunks)} passages retrieved ({vector_store.backend}); semantic {sem}", t0)]}


def route_assess(state: ScreenState) -> str:
    return "llm_assess" if state.get("use_llm") and llm.available else "heuristic_assess"


async def llm_assess(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    attempts = state.get("attempts", 0) + 1
    job, sres = state["job"], state["skills"]
    excerpts = "\n".join(f"[{i+1}] ({c['section']}) {c['text'][:600]}" for i, c in enumerate(state["evidence_chunks"]))
    user = (
        f"JOB\nTitle: {job['title']} | Seniority: {job.get('seniority','')} | Min experience: {job.get('min_years_experience',0)} yrs | Education: {job.get('education_level','none')}\n"
        f"Must-have: {', '.join(job.get('must_have_skills', []))}\nNice-to-have: {', '.join(job.get('nice_to_have_skills', []))}\n"
        f"Responsibilities: {'; '.join(job.get('responsibilities', [])[:6])}\nDescription: {job.get('description','')[:900]}\n\n"
        f"CANDIDATE PROFILE (structured)\n{_compact_profile(state['profile'])}\n\n"
        f"DETERMINISTIC ANALYSIS\nMatched skills: {[m['skill'] for m in sres['matched']]}\nMissing must-have: {sres['missing_must']}\nOnly related (not direct) must-have: {[p['skill'] for p in sres.get('partial_must', [])]}\n"
        f"Relevant experience: {state['experience']['relevant_years']} yrs (total {state['experience']['total_years']})\n\n"
        f"RESUME EXCERPTS (quote only from these or the structured profile text)\n{excerpts}\n"
    )
    if state.get("feedback"):
        user += f"\nCORRECTION: {state['feedback']}\n"
    try:
        data = await llm.json_call(ASSESS_SYSTEM, user, temperature=0.1, max_tokens=1100)
        return {"assessment": data, "attempts": attempts, "llm_error": "",
                "trace": [_t("llm_assess", f"Groq assessment (attempt {attempts}); fit_score={data.get('fit_score')}", t0)]}
    except LLMUnavailable as e:
        return {"assessment": {}, "attempts": 99, "llm_error": str(e),
                "trace": [_t("llm_assess", f"LLM unavailable -> falling back to heuristic ({str(e)[:90]})", t0)]}


def heuristic_assess(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    sres, ex = state["skills"], state["experience"]
    matched_must = [m for m in sres["matched"] if m["kind"] == "must" and m["credit"] >= 0.9]
    strengths = [{"point": f"Demonstrates {m['skill']}", "evidence": m["evidence"]} for m in sres["matched"]
                 if m["evidence"] and m["credit"] >= 0.9][:5]
    gaps = [{"point": f"No evidence of required skill: {s}", "severity": "high"} for s in sres["missing_must"]]
    gaps += [{"point": f"Only related experience for {p['skill']} ({p['via']}), no direct evidence", "severity": "medium"} for p in sres.get("partial_must", [])]
    gaps += [{"point": f"Nice-to-have missing: {s}", "severity": "low"} for s in sres["missing_nice"][:3]]
    if ex["required_years"] and ex["relevant_years"] < ex["required_years"]:
        gaps.append({"point": f"{ex['relevant_years']}y relevant experience vs {ex['required_years']:g}y required", "severity": "medium"})
    q = scoring.heuristic_quality(state["profile"], state["resume_text"], sres)
    total_must = len(matched_must) + len(sres["missing_must"])
    summary = (f"Covers {len(matched_must)} of {total_must} must-have skills with {ex['relevant_years']} years of relevant experience "
               f"({ex['total_years']} total). Rule-based assessment - connect a Groq API key for AI reasoning.")
    return {"assessment": {"fit_score": q, "summary": summary, "strengths": strengths, "gaps": gaps,
                           "red_flags": [], "transferable_skills": [m["skill"] for m in sres["matched"] if 0.4 <= m["credit"] < 0.9],
                           "confidence": 0.5, "_source": "heuristic"},
            "attempts": 99,
            "trace": [_t("heuristic_assess", "Rule-based assessment (no LLM)", t0)]}


def verify_evidence(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    a = state.get("assessment") or {}
    text_norm = _norm(state["resume_text"] + " " + " ".join(c["text"] for c in state.get("evidence_chunks", [])))
    total = ok = 0
    bad = []
    for s in a.get("strengths", []) or []:
        if not isinstance(s, dict):
            continue
        q = (s.get("evidence") or "").strip()
        if not q:
            s["verified"] = False
            continue
        total += 1
        if quote_grounded(q, text_norm):
            s["verified"] = True
            ok += 1
        else:
            s["verified"] = False
            bad.append(q[:80])
    ratio = ok / total if total else 1.0
    out = {"assessment": a, "grounding": round(ratio, 2)}
    detail = f"{ok}/{total} evidence quotes verified in resume (grounding {ratio:.0%})"
    if total and ratio < 0.6 and state.get("attempts", 0) < 2 and a.get("_source") != "heuristic":
        out["feedback"] = ("Your previous answer cited quotes that do NOT appear in the resume: "
                           + " | ".join(bad[:3]) + ". Re-do the assessment copying evidence EXACTLY from the excerpts.")
        detail += " -> retrying"
    out["trace"] = [_t("verify_evidence", detail, t0)]
    return out


def route_verify(state: ScreenState) -> str:
    return "retry" if state.get("feedback") and state.get("attempts", 0) < 2 and state.get("grounding", 1) < 0.6 else "done"


def finalize(state: ScreenState) -> dict:
    t0 = time.perf_counter()
    a = state.get("assessment") or {}
    sres, ex, ed, sem = state["skills"], state["experience"], state["education"], state["semantic"]
    source = a.get("_source", "llm" if a else "heuristic")
    if not a:  # LLM failed and heuristic was not run
        a = heuristic_assess(state)["assessment"]
        source = "heuristic"
    try:
        fit = max(0, min(100, float(a.get("fit_score", 0))))
    except (TypeError, ValueError):
        fit = scoring.heuristic_quality(state["profile"], state["resume_text"], sres)
    # drop unverified quotes from what the UI shows as "evidence"
    strengths = []
    for s in a.get("strengths", []) or []:
        if isinstance(s, dict) and s.get("point"):
            strengths.append({"point": str(s["point"]), "evidence": s.get("evidence", "") if s.get("verified") else "",
                              "verified": bool(s.get("verified"))})
    gaps = [g if isinstance(g, dict) else {"point": str(g), "severity": "medium"} for g in a.get("gaps", []) or []]
    components = {"skills": sres["score"], "experience": ex["score"], "semantic": sem["score"],
                  "education": ed["score"], "quality": round(fit, 1)}
    agg = scoring.overall_from_components(components, None, sres["must_coverage"])
    red_flags = [str(r) for r in a.get("red_flags", []) or []]
    result = {
        "components": components, "overall_default": agg["overall"], "knockout": agg["knockout"],
        "recommendation": scoring.tier(agg["overall"], agg["knockout"]),
        "skills": sres, "experience": ex, "education": ed, "semantic": sem,
        "assessment": {"summary": a.get("summary", ""), "strengths": strengths, "gaps": gaps,
                       "red_flags": red_flags, "transferable_skills": a.get("transferable_skills", []) or [],
                       "confidence": a.get("confidence", 0.5), "source": source, "grounding": state.get("grounding", 1.0)},
        "flags": state.get("flags", []),
        "retrieved": [{"section": c["section"], "text": c["text"][:400], "similarity": c["similarity"]} for c in state.get("evidence_chunks", [])],
        "llm_error": state.get("llm_error", ""),
    }
    return {"result": result, "trace": [_t("finalize", f"overall {agg['overall']} ({result['recommendation']})" + (" [knock-out: <50% must-haves]" if agg["knockout"] else ""), t0)]}


def build_graph():
    g = StateGraph(ScreenState)
    for name, fn in [("skill_match", skill_match), ("experience_eval", experience_eval), ("education_eval", education_eval),
                     ("retrieve_evidence", retrieve_evidence), ("llm_assess", llm_assess), ("heuristic_assess", heuristic_assess),
                     ("verify_evidence", verify_evidence), ("finalize", finalize)]:
        g.add_node(name, fn)
    g.add_edge(START, "skill_match")
    g.add_edge("skill_match", "experience_eval")
    g.add_edge("experience_eval", "education_eval")
    g.add_edge("education_eval", "retrieve_evidence")
    g.add_conditional_edges("retrieve_evidence", route_assess, {"llm_assess": "llm_assess", "heuristic_assess": "heuristic_assess"})
    g.add_edge("llm_assess", "verify_evidence")
    g.add_edge("heuristic_assess", "verify_evidence")
    g.add_conditional_edges("verify_evidence", route_verify, {"retry": "llm_assess", "done": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


screening_graph = build_graph()


async def run_screening(job: dict, candidate: dict, resume_text: str, blind: bool = False, use_llm: bool = True) -> dict:
    profile = dict(candidate["profile"])
    if blind:
        resume_text = redact(resume_text, profile)
        profile.update({"name": "Candidate", "email": "", "phone": "", "links": []})
    state = await screening_graph.ainvoke({
        "job": job, "candidate": candidate, "resume_text": resume_text, "profile": profile,
        "blind": blind, "use_llm": use_llm, "attempts": 0, "trace": []})
    res = state["result"]
    res["agent_trace"] = state["trace"]
    res["blind"] = blind
    return res
