"""
app/models/job.py
ORM model for job postings.
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean, UniqueConstraint
from app.core.database import Base


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source_id", "source", name="uq_job_source"),
    )

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(String(255), nullable=False)       # external ID from source
    source = Column(String(50), nullable=False)           # remoteok | wwr | adzuna | themuse
    title = Column(String(500), nullable=False)
    company = Column(String(300), nullable=False)
    location = Column(String(200), default="Remote")
    url = Column(Text, nullable=False)
    description = Column(Text, nullable=False)
    tags = Column(Text, default="")                       # comma-separated
    salary = Column(String(200), default="")
    posted_at = Column(DateTime, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    # Matching results
    match_score = Column(Float, nullable=True)
    missing_skills = Column(Text, default="")             # comma-separated
    match_reason = Column(Text, default="")
    matched_at = Column(DateTime, nullable=True)
    is_matched = Column(Boolean, default=False)           # True if score >= threshold

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "url": self.url,
            "description": self.description[:500] + "..." if len(self.description) > 500 else self.description,
            "tags": self.tags.split(",") if self.tags else [],
            "salary": self.salary,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "match_score": round(self.match_score, 1) if self.match_score else None,
            "missing_skills": self.missing_skills.split(",") if self.missing_skills else [],
            "match_reason": self.match_reason,
            "source": self.source,
            "is_matched": self.is_matched,
        }
