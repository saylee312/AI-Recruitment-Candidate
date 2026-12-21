from collections import Counter
from typing import Optional

from fastapi import APIRouter

from ..database import get_db

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", summary="Dashboard metrics")
async def overview(job_id: Optional[str] = None):
    db = get_db()
    sflt = {"job_id": job_id} if job_id else {}
    scr = await db.screenings.find(sflt, {"overall_default": 1, "recommendation": 1}).to_list(5000)
    buckets = [0] * 10
    for s in scr:
        buckets[min(9, int(s["overall_default"] // 10))] += 1
    tiers = Counter(s["recommendation"] for s in scr)
    status = Counter()
    recent = []
    async for d in db.shortlist.find(sflt):
        status[d["status"]] += 1
        if d.get("history"):
            recent.append({**d["history"][-1], "candidate_id": d["candidate_id"], "job_id": d["job_id"]})
    names = {c["_id"]: c["profile"]["name"] async for c in db.candidates.find({}, {"profile.name": 1})}
    jobs = {j["_id"]: j["title"] async for j in db.jobs.find({}, {"title": 1})}
    for r in recent:
        r["name"], r["job"] = names.get(r["candidate_id"]), jobs.get(r["job_id"])
    skills = Counter()
    async for c in db.candidates.find({}, {"profile.skills": 1}):
        skills.update(c["profile"].get("skills", []))
    total_c = await db.candidates.count_documents({})
    return {
        "totals": {"jobs": await db.jobs.count_documents({}), "candidates": total_c, "screened": len(scr),
                   "shortlisted": status["shortlisted"] + status["interview"], "rejected": status["rejected"]},
        "score_distribution": [{"range": f"{i*10}-{i*10+10}", "count": n} for i, n in enumerate(buckets)],
        "tiers": {t: tiers.get(t, 0) for t in ("strong_match", "good_match", "partial_match", "weak_match")},
        "funnel": [{"stage": "Candidates", "count": total_c}, {"stage": "Screened", "count": len(scr)},
                   {"stage": "Shortlisted", "count": status["shortlisted"] + status["interview"]}, {"stage": "Interview", "count": status["interview"]}],
        "top_skills": [{"skill": k, "count": v} for k, v in skills.most_common(12)],
        "recent_decisions": sorted(recent, key=lambda x: x["at"], reverse=True)[:8],
    }
