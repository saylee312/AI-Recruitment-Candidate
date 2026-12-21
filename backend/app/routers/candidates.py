import asyncio
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from ..config import get_settings
from ..database import get_db
from ..schemas import CandidateTextCreate
from ..services import candidate_service as cs, skills as sk
from ..services.resume_parser import extract_text
from ..services.vector_store import vector_store

router = APIRouter(prefix="/candidates", tags=["Candidates"])


@router.post("/upload", status_code=201, summary="Upload one or more resumes (PDF, DOCX, TXT)")
async def upload(files: list[UploadFile] = File(...), blind: bool = Form(False)):
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(files) > 50:
        raise HTTPException(400, "Max 50 files per request")

    async def handle(f: UploadFile):
        try:
            data = await f.read()
            if len(data) > limit:
                raise ValueError(f"File exceeds {get_settings().max_upload_mb} MB")
            doc, dup = await cs.ingest_candidate(f.filename, extract_text(f.filename, data), blind=blind)
            return {"filename": f.filename, "status": "duplicate" if dup else "created", "candidate": cs.public_candidate(doc)}
        except Exception as e:  # noqa: BLE001
            return {"filename": f.filename, "status": "failed", "error": str(e)[:200]}

    results = await asyncio.gather(*(handle(f) for f in files))
    return {"results": results, "created": sum(r["status"] == "created" for r in results),
            "duplicates": sum(r["status"] == "duplicate" for r in results), "failed": sum(r["status"] == "failed" for r in results)}


@router.post("/text", status_code=201, summary="Add a candidate from pasted resume / profile text")
async def from_text(body: CandidateTextCreate):
    doc, dup = await cs.ingest_candidate(body.filename, body.text, blind=body.blind)
    return {"status": "duplicate" if dup else "created", "candidate": cs.public_candidate(doc)}


@router.get("", summary="List / filter candidates")
async def list_candidates(q: str = "", skill: Optional[str] = None, min_years: float = 0,
                          limit: int = Query(100, le=500), skip: int = 0):
    flt: dict = {}
    if q:
        flt["$or"] = [{"profile.name": {"$regex": q, "$options": "i"}}, {"profile.headline": {"$regex": q, "$options": "i"}},
                      {"email": {"$regex": q, "$options": "i"}}]
    if skill:
        flt["profile.skills"] = sk.canonical(skill)
    if min_years:
        flt["profile.total_years_experience"] = {"$gte": min_years}
    db = get_db()
    total = await db.candidates.count_documents(flt)
    items = [cs.public_candidate(c) async for c in db.candidates.find(flt).sort("created_at", -1).skip(skip).limit(limit)]
    return {"total": total, "items": items}


@router.get("/search/semantic", summary="RAG: semantic search over all resume content")
async def semantic_search(q: str = Query(..., min_length=2), job_id: Optional[str] = None, limit: int = 8):
    db = get_db()
    ids = None
    if job_id:
        ids = [s["candidate_id"] async for s in db.screenings.find({"job_id": job_id}, {"candidate_id": 1})]
    hits = await vector_store.query(q, n=limit * 3, candidate_ids=ids)
    best: dict = {}
    for h in hits:
        best.setdefault(h["candidate_id"], h)
    out = []
    for cid, h in list(best.items())[:limit]:
        c = await db.candidates.find_one({"_id": cid})
        if c:
            out.append({**cs.public_candidate(c), "match": {"section": h["section"], "text": h["text"][:360], "similarity": h["similarity"],
                                                             "relevance": round(vector_store.normalise(h["similarity"]) * 100)}})
    return {"query": q, "results": out}


@router.get("/{cid}")
async def get_candidate(cid: str):
    c = await get_db().candidates.find_one({"_id": cid})
    if not c:
        raise HTTPException(404, "Candidate not found")
    return cs.public_candidate(c, full=True)


@router.get("/{cid}/similar", summary="Find lookalike candidates via vector similarity")
async def similar(cid: str, limit: int = 5):
    db = get_db()
    c = await db.candidates.find_one({"_id": cid})
    if not c:
        raise HTTPException(404, "Candidate not found")
    p = c["profile"]
    q = f"{p.get('headline','')}. Skills: {', '.join(p.get('skills', [])[:25])}"
    others = [x["_id"] async for x in db.candidates.find({"_id": {"$ne": cid}}, {"_id": 1})]
    hits = await vector_store.query(q, n=limit * 6, candidate_ids=others)
    agg: dict[str, list] = {}
    for h in hits:
        agg.setdefault(h["candidate_id"], []).append(h["similarity"])
    ranked = sorted(agg.items(), key=lambda kv: -max(kv[1]))[:limit]
    out = []
    for oid, sims in ranked:
        oc = await db.candidates.find_one({"_id": oid})
        shared = sorted(set(p.get("skills", [])) & set(oc["profile"].get("skills", [])))
        out.append({**cs.public_candidate(oc), "similarity": round(vector_store.normalise(max(sims)) * 100), "shared_skills": shared[:10]})
    return {"candidate_id": cid, "similar": out}


@router.delete("/{cid}", status_code=204)
async def delete_candidate(cid: str):
    if not await cs.delete_candidate(cid):
        raise HTTPException(404, "Candidate not found")
