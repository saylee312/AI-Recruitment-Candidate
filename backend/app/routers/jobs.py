import uuid

from fastapi import APIRouter, HTTPException

from ..database import get_db
from ..schemas import JobAnalyzeRequest, JobCreate, JobUpdate
from ..services import job_analyzer, skills as sk
from ..services.candidate_service import now

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def pub(j: dict) -> dict:
    j = dict(j)
    j["id"] = j.pop("_id")
    return j


@router.post("/analyze", summary="AI: extract structured requirements from a raw job description")
async def analyze(req: JobAnalyzeRequest):
    data, method = await job_analyzer.analyze(req.description, req.title)
    return {"requirements": data, "method": method}


@router.post("", status_code=201, summary="Create a job")
async def create_job(body: JobCreate):
    doc = body.model_dump()
    doc["must_have_skills"] = sk.normalise_list(doc["must_have_skills"])
    doc["nice_to_have_skills"] = [s for s in sk.normalise_list(doc["nice_to_have_skills"]) if s not in doc["must_have_skills"]]
    doc.update({"_id": uuid.uuid4().hex[:12], "status": "open", "created_at": now()})
    await get_db().jobs.insert_one(doc)
    return pub(doc)


@router.get("", summary="List jobs with screening counts")
async def list_jobs():
    db = get_db()
    out = []
    async for j in db.jobs.find().sort("created_at", -1):
        p = pub(j)
        p["screened"] = await db.screenings.count_documents({"job_id": j["_id"]})
        p["shortlisted"] = await db.shortlist.count_documents({"job_id": j["_id"], "status": {"$in": ["shortlisted", "interview"]}})
        out.append(p)
    return out


@router.get("/{job_id}")
async def get_job(job_id: str):
    j = await get_db().jobs.find_one({"_id": job_id})
    if not j:
        raise HTTPException(404, "Job not found")
    return pub(j)


@router.put("/{job_id}")
async def update_job(job_id: str, body: JobUpdate):
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    for k in ("must_have_skills", "nice_to_have_skills"):
        if k in upd:
            upd[k] = sk.normalise_list(upd[k])
    r = await get_db().jobs.update_one({"_id": job_id}, {"$set": upd})
    if not r.matched_count:
        raise HTTPException(404, "Job not found")
    return pub(await get_db().jobs.find_one({"_id": job_id}))


@router.delete("/{job_id}", status_code=204)
async def delete_job(job_id: str):
    db = get_db()
    r = await db.jobs.delete_one({"_id": job_id})
    if not r.deleted_count:
        raise HTTPException(404, "Job not found")
    await db.screenings.delete_many({"job_id": job_id})
    await db.shortlist.delete_many({"job_id": job_id})
    await db.runs.delete_many({"job_id": job_id})
