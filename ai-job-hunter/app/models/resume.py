"""
app/models/resume.py
Stores parsed resume data so re-matching doesn't require re-upload.
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean
from app.core.database import Base


class Resume(Base):
    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(300), nullable=False)
    raw_text = Column(Text, nullable=False)
    skills = Column(Text, default="")                # comma-separated extracted skills
    experience_years = Column(String(20), default="")
    job_titles = Column(Text, default="")            # comma-separated past titles
    education = Column(Text, default="")
    summary = Column(Text, default="")               # LLM-generated 3-line summary
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)         # only one active resume at a time

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "filename": self.filename,
            "skills": self.skills.split(",") if self.skills else [],
            "experience_years": self.experience_years,
            "job_titles": self.job_titles.split(",") if self.job_titles else [],
            "education": self.education,
            "summary": self.summary,
            "uploaded_at": self.uploaded_at.isoformat() if self.uploaded_at else None,
        }
