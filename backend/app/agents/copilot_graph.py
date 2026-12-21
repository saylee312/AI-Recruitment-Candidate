"""Recruiter assistant: a tool-using LangGraph agent with RAG over the talent pool."""
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ..database import get_db
from ..services import screening_service as ss, skills as sk
from ..services.llm import llm, LLMUnavailable
from ..services.privacy import redact_identity
from ..services.vector_store import vector_store

PLAN_SYSTEM = """You route recruiter questions to ONE tool. Return ONLY JSON {"tool": ..., "args": {...}}.
Tools:
- "top_ranked": best candidates for the job. args: {"n": int}
- "search_candidates": semantic search of resumes for a skill/experience/topic. args: {"query": str}
- "skill_gap": which requirements the talent pool lacks. args: {}
- "candidate_lookup": details about one named candidate. args: {"name": str}
- "compare": compare named candidates. args: {"names": [str]}
- "chat": general hiring advice not needing data. args: {}"""

ANSWER_SYSTEM = """You are HireWise Guide, an assistant for recruiters. Answer the question using ONLY the TOOL DATA.
Be concise (max ~150 words), reference candidates by name with their scores, and mention evidence when available.
If the data does not contain the answer, say so. Never invent candidates, skills or numbers. Do not use protected attributes (age, gender, ethnicity) in any judgement."""


class CState(TypedDict, total=False):
    question: str
    job_id: str
    history: list
    blind: bool
    plan: dict
    data: dict
    answer: str
    sources: list
    engine: str


def _heuristic_plan(q: str, names: list[str]) -> dict:
    ql = q.lower()
    hit = [n for n in names if n and n.lower() in ql or (n and n.split()[0].lower() in ql.split())]
    if len(hit) >= 2 and re.search(r"compare|versus|\bvs\b|between", ql):
        return {"tool": "compare", "args": {"names": hit}}
    if hit:
        return {"tool": "candidate_lookup", "args": {"name": hit[0]}}
    if re.search(r"\b(gap|lack|missing|scarce|shortage|coverage)\b", ql):
        return {"tool": "skill_gap", "args": {}}
    if re.search(r"\b(top|best|rank|shortlist|strongest|recommend)\b", ql):
        m = re.search(r"\b(\d{1,2})\b", ql)
        return {"tool": "top_ranked", "args": {"n": int(m[1]) if m else 3}}
    return {"tool": "search_candidates", "args": {"query": q}}


async def plan(state: CState) -> dict:
    if state.get("blind"):
        p = _heuristic_plan(state["question"], [])
        if p["tool"] in {"candidate_lookup", "compare"}:
            p = {"tool": "search_candidates", "args": {"query": state["question"]}}
        if p["tool"] in {"top_ranked", "skill_gap"} and not state.get("job_id"):
            p = {"tool": "search_candidates", "args": {"query": state["question"]}}
        return {"plan": p}
    db = get_db()
    names = [d["profile"]["name"] async for d in db.candidates.find({}, {"profile.name": 1})]
    p = _heuristic_plan(state["question"], names)
    if llm.available:
        try:
            d = await llm.json_call(PLAN_SYSTEM, f"Candidate names: {names[:40]}\nQuestion: {state['question']}", fast=True, max_tokens=150)
            if d.get("tool") in {"top_ranked", "search_candidates", "skill_gap", "candidate_lookup", "compare", "chat"}:
                p = {"tool": d["tool"], "args": d.get("args") or {}}
        except LLMUnavailable:
            pass
    if p["tool"] in {"top_ranked", "skill_gap", "compare"} and not state.get("job_id"):
        p = {"tool": "search_candidates", "args": {"query": state["question"]}}
    return {"plan": p}


async def act(state: CState) -> dict:
    db = get_db()
    tool, args, job_id = state["plan"]["tool"], state["plan"].get("args", {}), state.get("job_id")
    data, sources = {}, []
    if tool == "top_ranked":
        rows = await ss.ranking(job_id)
        rows = rows[: max(1, min(int(args.get("n", 3) or 3), 10))]
        if state.get("blind"):
            data_rows = []
            for index, r in enumerate(rows, 1):
                c = await db.candidates.find_one({"_id": r["candidate_id"]})
                profile = (c or {}).get("profile", {})
                data_rows.append({"rank": r["rank"], "name": f"Candidate {index}", "overall": r["overall"],
                                  "years": r["years"], "matched_must": r["matched_must"],
                                  "missing_must": r["missing_must"], "summary": redact_identity(r["summary"], profile),
                                  "components": r["components"]})
                sources.append({"candidate_id": r["candidate_id"], "name": f"Candidate {index}", "score": r["overall"]})
            data = {"ranking": data_rows}
        else:
            data = {"ranking": [{k: r[k] for k in ("rank", "name", "overall", "years", "matched_must", "missing_must", "summary", "components")} for r in rows]}
            sources = [{"candidate_id": r["candidate_id"], "name": r["name"], "score": r["overall"]} for r in rows]
    elif tool == "skill_gap":
        data = await ss.skill_gap(job_id)
    elif tool == "candidate_lookup" or tool == "compare":
        if state.get("blind"):
            return {"data": {"candidates": []}, "sources": []}
        names = args.get("names") or [args.get("name", "")]
        found = []
        for n in names:
            c = await db.candidates.find_one({"profile.name": {"$regex": re.escape(str(n)), "$options": "i"}})
            if c:
                found.append(c)
        for c in found:
            entry = {"name": c["profile"]["name"], "headline": c["profile"].get("headline"), "years": c["profile"].get("total_years_experience"),
                     "skills": c["profile"].get("skills", [])[:25]}
            if job_id:
                s = await db.screenings.find_one({"_id": f"{job_id}:{c['_id']}"})
                if s:
                    entry.update({"score": s["overall_default"], "strengths": [x["point"] for x in s["assessment"]["strengths"]],
                                  "gaps": [x["point"] for x in s["assessment"]["gaps"]], "summary": s["assessment"]["summary"]})
            data.setdefault("candidates", []).append(entry)
            sources.append({"candidate_id": c["_id"], "name": c["profile"]["name"], "score": entry.get("score")})
    elif tool == "search_candidates":
        ids = None
        if job_id:
            ids = [s["candidate_id"] async for s in db.screenings.find({"job_id": job_id}, {"candidate_id": 1})] or None
        hits = await vector_store.query(args.get("query") or state["question"], n=12, candidate_ids=ids)
        best: dict[str, dict] = {}
        for h in hits:
            if h["candidate_id"] not in best:
                best[h["candidate_id"]] = h
        out = []
        for cid, h in list(best.items())[:5]:
            c = await db.candidates.find_one({"_id": cid})
            if c:
                name = f"Candidate {len(out) + 1}" if state.get("blind") else c["profile"]["name"]
                passage = redact_identity(h["text"], c["profile"]) if state.get("blind") else h["text"]
                headline = redact_identity(c["profile"].get("headline", ""), c["profile"]) if state.get("blind") else c["profile"].get("headline")
                out.append({"name": name, "headline": headline, "match_passage": passage[:300],
                            "similarity": h["similarity"]})
                sources.append({"candidate_id": cid, "name": name, "score": None})
        data = {"matches": out}
    return {"data": data, "sources": sources}


def _fallback_answer(state: CState) -> str:
    tool, d = state["plan"]["tool"], state.get("data", {})
    if tool == "top_ranked":
        if not d.get("ranking"):
            return "No screened candidates for this job yet - run AI screening first."
        return "Top candidates:\n" + "\n".join(f"{r['rank']}. {r['name']} - {r['overall']}/100 ({r['years']} yrs). Missing: {', '.join(r['missing_must']) or 'nothing critical'}." for r in d["ranking"])
    if tool == "skill_gap":
        return d.get("insight", "No data.") + " " + "; ".join(f"{s['skill']} {s['coverage']}%" for s in d.get("skills", [])[:8])
    if tool in ("candidate_lookup", "compare"):
        if not d.get("candidates"):
            return "I couldn't find a candidate with that name."
        return "\n".join(f"{c['name']} - {c.get('headline','')} - {c['years']} yrs" + (f", score {c['score']}: {c['summary']}" if c.get("score") is not None else "") for c in d["candidates"])
    if d.get("matches"):
        return "Closest matches:\n" + "\n".join(f"- {m['name']}: {m['match_passage'][:140]}…" for m in d["matches"])
    return "I couldn't find anything relevant in the talent pool."


async def respond(state: CState) -> dict:
    if llm.available and not state.get("blind"):
        hist = "\n".join(f"{m.get('role')}: {m.get('content')}" for m in state.get("history", [])[-4:])
        try:
            ans = await llm.text_call(ANSWER_SYSTEM, f"CONVERSATION:\n{hist}\n\nQUESTION: {state['question']}\n\nTOOL ({state['plan']['tool']}) DATA:\n{state.get('data')}", max_tokens=450)
            return {"answer": ans, "engine": "groq"}
        except LLMUnavailable:
            pass
    return {"answer": _fallback_answer(state), "engine": "rule-based"}


def build():
    g = StateGraph(CState)
    g.add_node("plan", plan)
    g.add_node("act", act)
    g.add_node("respond", respond)
    g.add_edge(START, "plan")
    g.add_edge("plan", "act")
    g.add_edge("act", "respond")
    g.add_edge("respond", END)
    return g.compile()


copilot_graph = build()


async def ask(question: str, job_id: str | None, history: list, blind: bool = False) -> dict:
    s = await copilot_graph.ainvoke({"question": question, "job_id": job_id or "", "history": history,
                                     "blind": blind})
    return {"answer": s["answer"], "tool": s["plan"]["tool"], "sources": s.get("sources", []), "engine": s["engine"]}
