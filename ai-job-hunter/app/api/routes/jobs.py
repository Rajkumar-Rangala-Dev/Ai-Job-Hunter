"""
app/api/routes/jobs.py
Job listing, filtering, and pipeline trigger endpoints.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from loguru import logger

from app.core.config import get_settings
from app.core.database import get_db
from app.models.job import Job
from app.api.schemas import JobOut, PipelineResult
from app.services.job_pipeline import run_pipeline, get_matched_jobs, get_all_jobs

router = APIRouter(prefix="/jobs", tags=["Jobs"])
settings = get_settings()


@router.get("/matched", response_model=list[JobOut])
def list_matched_jobs(
    db: Session = Depends(get_db),
    limit: int = Query(default=25, ge=1, le=100),
):
    """Return top jobs with score >= threshold, sorted by score desc."""
    jobs = get_matched_jobs(db, limit=limit)
    return [j.to_dict() for j in jobs]


@router.get("/all", response_model=list[JobOut])
def list_all_jobs(
    db: Session = Depends(get_db),
    min_score: float = Query(default=0, ge=0, le=100),
    source: Optional[str] = Query(default=None),
    sort_by: str = Query(default="score", pattern="^(score|date)$"),
    limit: int = Query(default=50, ge=1, le=200),
):
    """Return all scored jobs with optional filters."""
    query = db.query(Job).filter(Job.match_score >= min_score)
    if source:
        query = query.filter(Job.source == source)
    if sort_by == "score":
        query = query.order_by(Job.match_score.desc())
    else:
        query = query.order_by(Job.posted_at.desc())
    jobs = query.limit(limit).all()
    return [j.to_dict() for j in jobs]


@router.post("/run-pipeline", response_model=PipelineResult)
async def trigger_pipeline():
    """Manually trigger the job fetch + match pipeline."""
    logger.info("Manual pipeline trigger via API")
    result = await run_pipeline()
    return result


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """Dashboard stats."""
    total = db.query(Job).count()
    matched = db.query(Job).filter(Job.is_matched == True).count()
    avg_score_row = db.query(Job).filter(Job.match_score.isnot(None)).all()
    avg_score = (
        sum(j.match_score for j in avg_score_row) / len(avg_score_row)
        if avg_score_row else 0
    )
    sources = {}
    for j in db.query(Job).all():
        sources[j.source] = sources.get(j.source, 0) + 1
    return {
        "total_jobs": total,
        "matched_jobs": matched,
        "avg_match_score": round(avg_score, 1),
        "match_threshold": settings.match_threshold,
        "max_per_day": settings.max_jobs_per_day,
        "sources": sources,
    }


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if job:
        db.delete(job)
        db.commit()
