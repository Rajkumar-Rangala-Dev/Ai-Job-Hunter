"""
app/main.py
FastAPI application factory — registers routes, middleware, lifecycle events.
"""
from __future__ import annotations
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging import setup_logging
from app.api.routes import jobs, resume
from app.services.scheduler import start_scheduler, stop_scheduler

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    setup_logging()
    logger.info(f"Starting {settings.app_name} [{settings.app_env}]")
    # Ensure data dirs exist
    Path("./data/resumes").mkdir(parents=True, exist_ok=True)
    Path("./logs").mkdir(parents=True, exist_ok=True)
    # Init database
    init_db()
    logger.info("Database initialised")
    # Start scheduler
    start_scheduler()
    yield
    # Shutdown
    stop_scheduler()
    logger.info("Application shutdown")


app = FastAPI(
    title="AI Job Hunter",
    description="Automatically finds and matches AI/ML job postings to your resume",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# ─── Middleware ───────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.debug(f"{request.method} {request.url.path}")
    response = await call_next(request)
    return response


# ─── API Routes ───────────────────────────────────────────────────────────────

app.include_router(jobs.router, prefix="/api")
app.include_router(resume.router, prefix="/api")


# ─── Health check ─────────────────────────────────────────────────────────────

@app.get("/health", tags=["Health"])
def health():
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


# ─── Frontend (serve index.html for all non-API routes) ───────────────────────

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/{full_path:path}", response_class=HTMLResponse, include_in_schema=False)
async def serve_frontend(request: Request, full_path: str = ""):
    # Don't intercept API or docs routes
    if full_path.startswith("api") or full_path in ("health", "docs", "redoc"):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    index = FRONTEND_DIR / "index.html"
    if index.exists():
        return HTMLResponse(index.read_text())
    return HTMLResponse("<h1>Frontend not found</h1>", status_code=404)
