"""
app/services/job_pipeline.py
Orchestrates the full daily pipeline:
  1. Fetch jobs from all sources
  2. Filter duplicates against DB
  3. Score against active resume
  4. Store jobs with match results
  5. Return top-N matched jobs
"""
from __future__ import annotations
from datetime import datetime, timezone
from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.job import Job
from app.models.resume import Resume
from app.services.job_scraper import fetch_all_jobs, JobData
from app.services.matching_engine import score_jobs_batch

settings = get_settings()


def get_active_resume(db: Session) -> Resume | None:
    return db.query(Resume).filter(Resume.is_active == True).order_by(Resume.uploaded_at.desc()).first()


def _job_exists(db: Session, source_id: str, source: str) -> bool:
    return db.query(Job).filter(Job.source_id == source_id, Job.source == source).first() is not None


def _save_job(db: Session, job_data: JobData, score: float, missing: list[str], reason: str) -> Job | None:
    if _job_exists(db, job_data.source_id, job_data.source):
        logger.debug(f"Duplicate skipped: {job_data.title} @ {job_data.source}")
        return None
    try:
        job = Job(
            source_id=job_data.source_id,
            source=job_data.source,
            title=job_data.title,
            company=job_data.company,
            location=job_data.location,
            url=job_data.url,
            description=job_data.description,
            tags=",".join(job_data.tags),
            salary=job_data.salary,
            posted_at=job_data.posted_at or datetime.now(timezone.utc),
            match_score=score,
            missing_skills=",".join(missing),
            match_reason=reason,
            matched_at=datetime.now(timezone.utc),
            is_matched=score >= settings.match_threshold,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job
    except IntegrityError:
        db.rollback()
        logger.debug(f"Race condition duplicate: {job_data.title}")
        return None


async def run_pipeline() -> dict:
    """
    Full pipeline run. Returns summary dict.
    """
    logger.info("=== AI Job Hunter pipeline started ===")
    db = SessionLocal()
    try:
        resume = get_active_resume(db)
        if resume is None:
            logger.warning("No active resume found — pipeline skipped")
            return {"status": "skipped", "reason": "No resume uploaded", "matched": 0}

        # 1. Fetch
        raw_jobs = await fetch_all_jobs()
        logger.info(f"Fetched {len(raw_jobs)} raw jobs")
        if not raw_jobs:
            return {"status": "ok", "fetched": 0, "matched": 0}

        # 2. Score all jobs
        scored = await score_jobs_batch(resume, raw_jobs)
        logger.info(f"Scored {len(scored)} jobs")

        # 3. Save and collect matched
        saved = 0
        matched = 0
        for job_data, result in scored:
            job = _save_job(db, job_data, result.score, result.missing_skills, result.reason)
            if job:
                saved += 1
                if result.score >= settings.match_threshold:
                    matched += 1

        summary = {
            "status": "ok",
            "fetched": len(raw_jobs),
            "saved": saved,
            "matched": matched,
            "run_at": datetime.now(timezone.utc).isoformat(),
        }
        logger.info(f"Pipeline complete: {summary}")
        return summary

    except Exception as e:
        logger.exception(f"Pipeline failed: {e}")
        return {"status": "error", "error": str(e)}
    finally:
        db.close()


def get_matched_jobs(db: Session, limit: int | None = None) -> list[Job]:
    """Return today's matched jobs sorted by score desc."""
    limit = limit or settings.max_jobs_per_day
    query = (
        db.query(Job)
        .filter(Job.is_matched == True)
        .order_by(Job.match_score.desc(), Job.posted_at.desc())
        .limit(limit)
    )
    return query.all()


def get_all_jobs(db: Session, min_score: float = 0, limit: int = 100) -> list[Job]:
    return (
        db.query(Job)
        .filter(Job.match_score >= min_score)
        .order_by(Job.match_score.desc())
        .limit(limit)
        .all()
    )
