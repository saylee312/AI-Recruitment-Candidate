"""Batch screening runs, ranking, talent-pool analytics and head-to-head comparison."""
import asyncio
import logging
import uuid

from ..agents.screening_graph import run_screening
from ..config import get_settings
from ..database import get_db
from . import scoring, skills as sk
from .candidate_service import now
from .llm import llm, LLMUnavailable
from .privacy import redact_identity

log = logging.getLogger("hirewise.screening")
_tasks: set = set()


async def run_batch(run_id: str, job: dict, candidates: list[dict], blind: bool):
    db = get_db()
    sem = asyncio.Semaphore(get_settings().screening_concurrency)
    await db.runs.update_one({"_id": run_id}, {"$set": {"status": "running"}})

    async def one(c: dict):
        async with sem:
            try:
                cand = {"id": c["_id"], "profile": c["profile"]}
                res = await run_screening(job, cand, c["raw_text"], blind=blind)
                res.update({"_id": f"{job['_id']}:{c['_id']}", "job_id": job["_id"], "candidate_id": c["_id"], "created_at": now()})
                await db.screenings.replace_one({"_id": res["_id"]}, res, upsert=True)
                await db.runs.update_one({"_id": run_id}, {"$inc": {"done": 1},
                                                           "$set": {"last": c["profile"].get("name", ""), "llm_error": res.get("llm_error", "")}})
            except Exception as e:  # noqa: BLE001
                log.exception("screening failed for %s", c.get("_id"))
                await db.runs.update_one({"_id": run_id}, {"$inc": {"failed": 1}, "$push": {"errors": f"{c['profile'].get('name')}: {str(e)[:120]}"}})

    await asyncio.gather(*(one(c) for c in candidates))
    await db.runs.update_one({"_id": run_id}, {"$set": {"status": "completed", "finished_at": now()}})


async def start_run(job: dict, candidates: list[dict], blind: bool) -> dict:
    db = get_db()
    run = {"_id": uuid.uuid4().hex[:10], "job_id": job["_id"], "total": len(candidates), "done": 0, "failed": 0,
           "status": "queued", "blind": blind, "errors": [], "started_at": now(),
           "engine": "groq+langgraph" if llm.available else "rule-based+langgraph"}
    await db.runs.insert_one(run)
    t = asyncio.create_task(run_batch(run["_id"], job, candidates, blind))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return run


# ------------------------------------------------------------------ ranking
def _row(s: dict, cand: dict, weights: dict | None, status: str) -> dict:
    p = cand.get("profile", {})
    agg = scoring.overall_from_components(s["components"], weights, s["skills"]["must_coverage"])
    matched_must = [m["skill"] for m in s["skills"]["matched"] if m["kind"] == "must" and m["credit"] >= 0.9]
    return {
        "candidate_id": s["candidate_id"], "name": p.get("name"), "headline": p.get("headline"), "email": p.get("email"),
        "years": p.get("total_years_experience"), "overall": agg["overall"], "knockout": agg["knockout"],
        "recommendation": scoring.tier(agg["overall"], agg["knockout"]), "components": s["components"],
        "matched_must": matched_must, "missing_must": s["skills"]["missing_must"],
        "partial_must": [p["skill"] for p in s["skills"].get("partial_must", [])],
        "matched_nice": [m["skill"] for m in s["skills"]["matched"] if m["kind"] == "nice" and m["credit"] >= 0.9],
        "summary": s["assessment"].get("summary", ""), "flags": len(s.get("flags", [])) + len(s["assessment"].get("red_flags", [])),
        "grounding": s["assessment"].get("grounding"), "source": s["assessment"].get("source"),
        "status": status, "skills": p.get("skills", []),
    }


async def ranking(job_id: str, weights: dict | None = None, min_score: float = 0, required_skills: list[str] | None = None,
                  status: str | None = None, limit: int = 200) -> list[dict]:
    db = get_db()
    scr = await db.screenings.find({"job_id": job_id}).to_list(2000)
    if not scr:
        return []
    cands = {c["_id"]: c async for c in db.candidates.find({"_id": {"$in": [s["candidate_id"] for s in scr]}})}
    stat = {d["candidate_id"]: d["status"] async for d in db.shortlist.find({"job_id": job_id})}
    req = sk.normalise_list(required_skills or [])
    rows = []
    for s in scr:
        c = cands.get(s["candidate_id"])
        if not c:
            continue
        r = _row(s, c, weights, stat.get(s["candidate_id"], "pending"))
        if r["overall"] < min_score or (status and r["status"] != status):
            continue
        if req:
            have = sk.expand_candidate_skills(r["skills"])
            if any(have.get(q, (0, ""))[0] < 0.9 for q in req):
                continue
        rows.append(r)
    rows.sort(key=lambda r: (-r["overall"], -(r["components"]["skills"])))
    n = len(rows)
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        r["percentile"] = round(100 * (n - i - 1) / max(n - 1, 1)) if n > 1 else 100
    return rows[:limit]


async def skill_gap(job_id: str) -> dict:
    db = get_db()
    job = await db.jobs.find_one({"_id": job_id})
    scr = await db.screenings.find({"job_id": job_id}).to_list(2000)
    n = len(scr)
    items = []
    for kind, key in (("must", "must_have_skills"), ("nice", "nice_to_have_skills")):
        for s in sk.normalise_list(job.get(key, [])):
            full = part = 0
            for x in scr:
                m = next((m for m in x["skills"]["matched"] if m["skill"] == s), None)
                if m and m["credit"] >= 0.9:
                    full += 1
                elif m:
                    part += 1
            items.append({"skill": s, "kind": kind, "full": full, "partial": part, "missing": n - full - part,
                          "coverage": round(100 * (full + 0.4 * part) / n) if n else 0})
    extras: dict[str, int] = {}
    for x in scr:
        for s in x["skills"].get("extra_skills", []):
            extras[s] = extras.get(s, 0) + 1
    scarce = [i["skill"] for i in items if i["kind"] == "must" and i["coverage"] < 35]
    return {"job_id": job_id, "pool_size": n, "skills": items,
            "bonus_skills": sorted(({"skill": k, "count": v} for k, v in extras.items()), key=lambda d: -d["count"])[:12],
            "scarce_skills": scarce,
            "insight": (f"Scarce in this pool: {', '.join(scarce)}. Consider widening sourcing or relaxing these requirements."
                        if scarce else "Pool covers all must-have skills reasonably well.") if n else "No screened candidates yet."}


# ------------------------------------------------------------------ compare
COMPARE_SYSTEM = """You are advising a recruiter choosing between candidates for one job. Using ONLY the data given, return JSON:
{"verdict": "3-4 sentence head-to-head conclusion naming the best fit and why",
 "per_candidate": {"<candidate_id>": {"edge": "their single strongest differentiator", "risk": "their biggest risk"}},
 "decision_tips": ["1-3 concrete next steps, e.g. what to probe in interviews"]}"""


async def compare(job_id: str, candidate_ids: list[str], weights: dict | None, blind: bool = False) -> dict:
    rows = [r for r in await ranking(job_id, weights) if r["candidate_id"] in candidate_ids]
    if len(rows) < 2:
        raise ValueError("Need at least two screened candidates to compare")
    if blind:
        db = get_db()
        for index, row in enumerate(rows, 1):
            candidate = await db.candidates.find_one({"_id": row["candidate_id"]})
            profile = (candidate or {}).get("profile", {})
            row["name"] = f"Candidate {index}"
            row["email"] = ""
            row["headline"] = redact_identity(row["headline"] or "", profile)
            row["summary"] = redact_identity(row["summary"], profile)
    result = {"candidates": rows, "winner": rows[0]["candidate_id"], "source": "rule-based"}
    best = rows[0]
    gap = best["overall"] - rows[1]["overall"]
    result["verdict"] = (f"{best['name']} leads with {best['overall']} vs {rows[1]['name']} at {rows[1]['overall']} "
                         f"({'a clear' if gap >= 8 else 'a narrow'} margin of {gap:.1f} points). "
                         f"Missing must-haves - " + "; ".join(f"{r['name']}: {', '.join(r['missing_must']) or 'none'}" for r in rows) + ".")
    result["per_candidate"] = {r["candidate_id"]: {"edge": f"Strongest dimension: {max(r['components'], key=r['components'].get)}",
                                                   "risk": (f"Missing {', '.join(r['missing_must'][:3])}" if r["missing_must"] else "No must-have gaps")} for r in rows}
    result["decision_tips"] = []
    if llm.available and not blind:
        payload = [{"candidate_id": r["candidate_id"], "name": r["name"], "overall": r["overall"], "components": r["components"],
                    "matched_must": r["matched_must"], "missing_must": r["missing_must"], "years": r["years"], "summary": r["summary"]} for r in rows]
        try:
            d = await llm.json_call(COMPARE_SYSTEM, f"CANDIDATES:\n{payload}", max_tokens=700)
            result.update({"verdict": d.get("verdict", result["verdict"]), "per_candidate": d.get("per_candidate", result["per_candidate"]),
                           "decision_tips": d.get("decision_tips", []), "source": "llm"})
        except LLMUnavailable:
            pass
    return result
