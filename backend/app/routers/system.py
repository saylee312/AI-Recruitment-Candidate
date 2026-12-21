import asyncio

from fastapi import APIRouter

from ..config import get_settings
from ..database import db_mode, get_db
from ..demo_data import DEMO_JOB, DEMO_RESUMES
from ..services.candidate_service import ingest_candidate, now
from ..services.llm import llm
from ..services.vector_store import vector_store

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/status", summary="Health + integration status (LLM, database, vector DB)")
async def status():
    s = get_settings()
    return {
        "app": s.app_name, "status": "ok",
        "llm": {"provider": "groq", "configured": llm.available, "model": s.groq_model, "fast_model": s.groq_fast_model,
                "last_error": llm.last_error, "calls": llm.calls},
        "database": {"engine": "mongodb", "mode": db_mode()},
        "vector_store": await vector_store.info(),
        "agent_framework": "langgraph",
    }


@router.post("/llm-ping", summary="Live test call to Groq")
async def llm_ping():
    return await llm.ping()


@router.post("/seed-demo", summary="Load a demo job and 8 sample resumes")
async def seed_demo():
    db = get_db()
    job = await db.jobs.find_one({"title": DEMO_JOB["title"]})
    if not job:
        job = {**DEMO_JOB, "_id": "demo-job-backend", "status": "open", "created_at": now()}
        await db.jobs.insert_one(job)
    res = await asyncio.gather(*(ingest_candidate(fn, txt) for fn, txt in DEMO_RESUMES))
    return {"job_id": job["_id"], "candidates_added": sum(1 for _, dup in res if not dup),
            "candidates_total": len(res)}
