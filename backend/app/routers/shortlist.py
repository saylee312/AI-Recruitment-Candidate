import csv
import io

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from ..database import get_db
from ..schemas import DecisionRequest, NoteRequest
from ..services import screening_service as ss
from ..services.candidate_service import now
from ..services.privacy import redact_identity

router = APIRouter(prefix="/shortlist", tags=["Shortlist & Decisions"])
STATUSES = ["pending", "shortlisted", "interview", "on_hold", "rejected"]


async def _ensure(job_id: str, cid: str):
    if not await get_db().screenings.find_one({"_id": f"{job_id}:{cid}"}, {"_id": 1}):
        raise HTTPException(404, "Candidate has not been screened for this job")


@router.put("/{job_id}/{cid}/decision", summary="Record a recruiter decision (audited)")
async def decide(job_id: str, cid: str, body: DecisionRequest):
    await _ensure(job_id, cid)
    entry = {"status": body.status, "note": body.note, "reviewer": body.reviewer, "at": now()}
    await get_db().shortlist.update_one(
        {"_id": f"{job_id}:{cid}"},
        {"$set": {"job_id": job_id, "candidate_id": cid, "status": body.status, "updated_at": entry["at"]},
         "$push": {"history": entry}}, upsert=True)
    return {"candidate_id": cid, "job_id": job_id, **entry}


@router.post("/{job_id}/{cid}/notes", status_code=201, summary="Attach a recruiter note")
async def add_note(job_id: str, cid: str, body: NoteRequest):
    await _ensure(job_id, cid)
    note = {"note": body.note, "reviewer": body.reviewer, "at": now()}
    await get_db().shortlist.update_one(
        {"_id": f"{job_id}:{cid}"},
        {"$setOnInsert": {"job_id": job_id, "candidate_id": cid, "status": "pending"}, "$push": {"notes": note}}, upsert=True)
    return note


@router.get("/{job_id}/board", summary="Kanban-style board grouped by decision status")
async def board(job_id: str):
    rows = await ss.ranking(job_id)
    cols = {s: [] for s in STATUSES}
    for r in rows:
        cols[r["status"]].append(r)
    return {"job_id": job_id, "columns": cols, "counts": {k: len(v) for k, v in cols.items()}}


@router.get("/{job_id}/audit", summary="Full decision audit trail for a job")
async def audit(job_id: str):
    db = get_db()
    names = {c["_id"]: c["profile"]["name"] async for c in db.candidates.find({}, {"profile.name": 1})}
    out = []
    async for d in db.shortlist.find({"job_id": job_id}):
        for h in d.get("history", []):
            out.append({"candidate_id": d["candidate_id"], "name": names.get(d["candidate_id"]), **h})
    return sorted(out, key=lambda x: x["at"], reverse=True)


@router.get("/{job_id}/export.csv", summary="Export the ranked shortlist as CSV")
async def export(job_id: str, only_shortlisted: bool = True, blind: bool = False):
    rows = await ss.ranking(job_id)
    if only_shortlisted:
        rows = [r for r in rows if r["status"] in ("shortlisted", "interview")]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Rank", "Name", "Email", "Headline", "Years", "Overall", "Skills", "Experience", "Semantic", "Education", "Quality",
                "Recommendation", "Status", "Missing must-have", "AI summary"])
    for r in rows:
        c = r["components"]
        name = f"Candidate {r['rank']}" if blind else r["name"]
        email = "" if blind else r["email"]
        profile = {"name": r["name"]} if blind else {}
        headline = redact_identity(r["headline"] or "", profile) if blind else r["headline"]
        summary = redact_identity(r["summary"], profile) if blind else r["summary"]
        w.writerow([r["rank"], name, email, headline, r["years"], r["overall"], c["skills"], c["experience"], c["semantic"],
                    c["education"], c["quality"], r["recommendation"], r["status"], "; ".join(r["missing_must"]), summary])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="shortlist_{job_id}.csv"'})
