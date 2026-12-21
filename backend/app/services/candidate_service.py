import hashlib
import re
import uuid
from datetime import datetime, timezone

from ..database import get_db
from .resume_parser import chunk_profile, extract_profile
from .vector_store import vector_store


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def public_candidate(c: dict, full: bool = False) -> dict:
    p = c.get("profile", {})
    out = {"id": c["_id"], "name": p.get("name"), "email": p.get("email"), "phone": p.get("phone"),
           "location": p.get("location"), "headline": p.get("headline"), "years": p.get("total_years_experience"),
           "skills": p.get("skills", []), "filename": c.get("filename"), "parse_method": c.get("parse_method"),
           "created_at": c.get("created_at")}
    if full:
        out["profile"] = p
        out["raw_text"] = c.get("raw_text", "")
    return out


async def ingest_candidate(filename: str, text: str, blind: bool = False) -> tuple[dict, bool]:
    """Parse + store + embed one resume; only matching normalized resume text is a duplicate."""
    db = get_db()
    digest = hashlib.sha256(re.sub(r"\s+", " ", text).strip().lower().encode()).hexdigest()
    existing = await db.candidates.find_one({"content_hash": digest})
    if existing:
        return existing, True
    profile, method = await extract_profile(text, blind=blind)
    doc = {"_id": uuid.uuid4().hex[:12], "filename": filename, "content_hash": digest,
           "email": (profile.get("email") or "").lower(), "raw_text": text, "profile": profile,
           "parse_method": method, "created_at": now()}
    await db.candidates.insert_one(doc)
    await vector_store.add_candidate(doc["_id"], chunk_profile(profile, text),
                                     {"name": profile.get("name", "")})
    return doc, False


async def delete_candidate(cid: str) -> bool:
    db = get_db()
    r = await db.candidates.delete_one({"_id": cid})
    await db.screenings.delete_many({"candidate_id": cid})
    await db.shortlist.delete_many({"candidate_id": cid})
    await vector_store.delete_candidate(cid)
    return r.deleted_count > 0
