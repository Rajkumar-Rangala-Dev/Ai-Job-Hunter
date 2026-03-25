"""
app/api/routes/resume.py
Resume upload, parse, and retrieval endpoints.
"""
from __future__ import annotations
import shutil
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session
from loguru import logger

from app.core.config import get_settings
from app.core.database import get_db
from app.models.resume import Resume
from app.api.schemas import ResumeOut
from app.services.resume_parser import process_resume

router = APIRouter(prefix="/resume", tags=["Resume"])
settings = get_settings()

ALLOWED_EXTENSIONS = {".pdf"}
MAX_FILE_SIZE_MB = 5


@router.post("/upload", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Upload and parse a PDF resume. Deactivates any previous active resume."""
    # Validate file type
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Only PDF files are accepted. Got: {suffix}",
        )

    # Validate size
    content = await file.read()
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Max {MAX_FILE_SIZE_MB}MB.",
        )

    # Save to disk
    save_path = settings.resume_path / file.filename
    with open(save_path, "wb") as f:
        f.write(content)
    logger.info(f"Resume saved: {save_path}")

    # Parse
    try:
        parsed = await process_resume(save_path)
    except Exception as e:
        save_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"Could not parse PDF: {e}")

    # Deactivate old resumes
    db.query(Resume).filter(Resume.is_active == True).update({"is_active": False})

    # Store new resume
    resume = Resume(
        filename=file.filename,
        is_active=True,
        **parsed,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    logger.info(f"Resume stored (id={resume.id}): {len(parsed['skills'].split(','))} skills found")
    return resume.to_dict()


@router.get("/active", response_model=ResumeOut | None)
def get_active_resume(db: Session = Depends(get_db)):
    """Get the currently active resume."""
    resume = db.query(Resume).filter(Resume.is_active == True).order_by(Resume.uploaded_at.desc()).first()
    if not resume:
        return None
    return resume.to_dict()


@router.get("/list", response_model=list[ResumeOut])
def list_resumes(db: Session = Depends(get_db)):
    """List all uploaded resumes."""
    resumes = db.query(Resume).order_by(Resume.uploaded_at.desc()).all()
    return [r.to_dict() for r in resumes]


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: int, db: Session = Depends(get_db)):
    """Delete a resume by ID."""
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    # Remove file
    path = settings.resume_path / resume.filename
    path.unlink(missing_ok=True)
    db.delete(resume)
    db.commit()
