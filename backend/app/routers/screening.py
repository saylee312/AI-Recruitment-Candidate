from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from ..database import get_db
from ..schemas import CompareRequest, RerankRequest, ScreeningRunRequest, Weights
from ..services import interview, screening_service as ss, scoring
from ..services.llm import llm

router = APIRouter(prefix="/screening", tags=["AI Screening"])


async def _job(job_id: str) -> dict:
    j = await get_db().jobs.find_one({"_id": job_id})
    if not j:
        raise HTTPException(404, "Job not found")
    return j


@router.post("/run", status_code=202, summary="Start the screening agent for a job (async, poll /runs/{id})")
async def run(body: ScreeningRunRequest):
    db = get_db()
    job = await _job(body.job_id)
    flt = {"_id": {"$in": body.candidate_ids}} if body.candidate_ids else {}
    cands = await db.candidates.find(flt).to_list(1000)
    if not cands:
        raise HTTPException(400, "No candidates to screen - upload resumes first")
    if not body.force:
        done = {s["candidate_id"] async for s in db.screenings.find({"job_id": body.job_id}, {"candidate_id": 1})}
        cands = [c for c in cands if c["_id"] not in done]
    if not cands:
        return {"run_id": None, "total": 0, "message": "All candidates already screened for this job (use force=true to re-run)"}
    r = await ss.start_run(job, cands, body.blind)
    return {"run_id": r["_id"], "total": r["total"], "engine": r["engine"], "blind": r["blind"]}


@router.get("/runs/{run_id}", summary="Progress of a screening run")
async def run_status(run_id: str):
    r = await get_db().runs.find_one({"_id": run_id})
    if not r:
        raise HTTPException(404, "Run not found")
    r["id"] = r.pop("_id")
    return r


@router.get("/jobs/{job_id}/ranking", summary="Ranked applicants for a job (optionally with custom weights)")
async def get_ranking(job_id: str, skills: float = Query(None, ge=0), experience: float = Query(None, ge=0),
                      semantic: float = Query(None, ge=0), education: float = Query(None, ge=0), quality: float = Query(None, ge=0),
                      min_score: float = 0, status: Optional[str] = None, limit: int = 200):
    await _job(job_id)
    w = {k: v for k, v in dict(skills=skills, experience=experience, semantic=semantic, education=education, quality=quality).items() if v is not None}
    rows = await ss.ranking(job_id, w or None, min_score, None, status, limit)
    return {"job_id": job_id, "count": len(rows), "weights": scoring.overall_from_components({}, w or None)["weights"], "ranking": rows}


@router.post("/jobs/{job_id}/rerank", summary="Re-rank instantly with new weights and filters (no LLM call)")
async def rerank(job_id: str, body: RerankRequest):
    await _job(job_id)
    w = body.weights.model_dump()
    rows = await ss.ranking(job_id, w, body.min_score, body.required_skills, body.status, body.limit)
    return {"job_id": job_id, "count": len(rows), "weights": body.weights.normalised().model_dump(), "ranking": rows}


@router.get("/jobs/{job_id}/skill-gap", summary="Talent-pool coverage of each required skill")
async def gap(job_id: str):
    await _job(job_id)
    return await ss.skill_gap(job_id)


@router.get("/jobs/{job_id}/candidates/{cid}", summary="Full screening report with evidence, reasoning and agent trace")
async def detail(job_id: str, cid: str, quality: Optional[float] = None):
    db = get_db()
    s = await db.screenings.find_one({"_id": f"{job_id}:{cid}"})
    c = await db.candidates.find_one({"_id": cid})
    if not s or not c:
        raise HTTPException(404, "Screening result not found - run screening first")
    rows = await ss.ranking(job_id)
    row = next((r for r in rows if r["candidate_id"] == cid), None)
    sh = await db.shortlist.find_one({"_id": f"{job_id}:{cid}"})
    s["id"] = s.pop("_id")
    return {"screening": s, "rank": row["rank"] if row else None, "of": len(rows), "percentile": row["percentile"] if row else None,
            "candidate": {"id": cid, **c["profile"], "filename": c.get("filename")},
            "decision": {"status": (sh or {}).get("status", "pending"), "history": (sh or {}).get("history", []), "notes": (sh or {}).get("notes", [])}}


@router.post("/jobs/{job_id}/candidates/{cid}/interview-kit", summary="Generate a tailored interview kit")
async def interview_kit(job_id: str, cid: str):
    job = await _job(job_id)
    s = await get_db().screenings.find_one({"_id": f"{job_id}:{cid}"})
    if not s:
        raise HTTPException(404, "Screen the candidate first")
    row = next((r for r in await ss.ranking(job_id) if r["candidate_id"] == cid))
    return await interview.build_kit(job, row, s)


@router.post("/compare", summary="Head-to-head comparison of 2-4 screened candidates")
async def compare(body: CompareRequest):
    await _job(body.job_id)
    try:
        return await ss.compare(body.job_id, body.candidate_ids, body.weights.model_dump() if body.weights else None, body.blind)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.delete("/jobs/{job_id}", status_code=204, summary="Clear all screening results for a job")
async def clear(job_id: str):
    await _job(job_id)
    await get_db().screenings.delete_many({"job_id": job_id})
