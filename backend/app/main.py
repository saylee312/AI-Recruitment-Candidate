import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT_DIR, get_settings
from .database import close_db, init_db
from .routers import analytics, candidates, copilot, jobs, screening, shortlist, system

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from .config import validate_settings

    validate_settings(settings)
    await init_db()
    yield
    await close_db()


production = settings.app_env.lower() == "production"
app = FastAPI(
    title=f"{settings.app_name} - Agentic Recruitment API",
    version="1.0.0",
    description="Resume parsing, skill extraction, RAG-powered matching, explainable scoring and ranking, "
                "powered by Groq + LangGraph + MongoDB Atlas + ChromaDB.",
    docs_url=None if production else "/docs",
    redoc_url=None if production else "/redoc",
    openapi_url=None if production else "/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)

for r in (system, jobs, candidates, screening, shortlist, copilot, analytics):
    app.include_router(r.router, prefix=settings.api_prefix)

FRONTEND = ROOT_DIR / "frontend"


@app.get("/healthz", include_in_schema=False)
async def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(FRONTEND / "index.html")


@app.get("/index.html", include_in_schema=False)
async def index():
    return FileResponse(FRONTEND / "index.html")


if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
