"""MongoDB Atlas access (async, via Motor).

If MONGODB_URI is empty the app falls back to an in-memory mongomock database so the
project can be demoed without credentials. Data is NOT persisted in that mode.
"""
import logging

from .config import get_settings

log = logging.getLogger("hirewise.db")

_client = None
_db = None
_mode = "uninitialised"


async def init_db():
    global _client, _db, _mode
    s = get_settings()
    if s.mongodb_uri:
        from motor.motor_asyncio import AsyncIOMotorClient

        _client = AsyncIOMotorClient(s.mongodb_uri, serverSelectionTimeoutMS=8000, appname="hirewise-ai")
        _db = _client[s.mongodb_db]
        await _client.admin.command("ping")
        _mode = "mongodb-atlas"
        log.info("Connected to MongoDB (%s)", s.mongodb_db)
    else:
        from mongomock_motor import AsyncMongoMockClient

        _client = AsyncMongoMockClient()
        _db = _client[s.mongodb_db]
        _mode = "in-memory (mongomock) - set MONGODB_URI for Atlas"
        log.warning("MONGODB_URI not set - using in-memory database; data will be lost on restart")
    await _ensure_indexes()
    return _db


async def _ensure_indexes():
    db = _db
    await db.candidates.create_index("content_hash")
    await db.candidates.create_index("email")
    await db.screenings.create_index([("job_id", 1), ("overall_default", -1)])
    await db.screenings.create_index("candidate_id")
    await db.shortlist.create_index([("job_id", 1), ("status", 1)])
    await db.runs.create_index("job_id")


def get_db():
    if _db is None:
        raise RuntimeError("Database not initialised")
    return _db


def db_mode() -> str:
    return _mode


async def close_db():
    if _client is not None:
        _client.close()
