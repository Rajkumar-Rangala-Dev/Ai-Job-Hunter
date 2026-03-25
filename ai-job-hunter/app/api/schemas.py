"""
app/api/schemas.py
Pydantic v2 models for request/response validation.
"""
from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str
    location: str
    url: str
    description: str
    tags: list[str] = []
    salary: str = ""
    posted_at: Optional[datetime]
    match_score: Optional[float]
    missing_skills: list[str] = []
    match_reason: str = ""
    source: str
    is_matched: bool


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    skills: list[str] = []
    experience_years: str = ""
    job_titles: list[str] = []
    education: str = ""
    summary: str = ""
    uploaded_at: Optional[datetime]


class PipelineResult(BaseModel):
    status: str
    fetched: int = 0
    saved: int = 0
    matched: int = 0
    run_at: Optional[str] = None
    error: Optional[str] = None
    reason: Optional[str] = None


class SchedulerStatus(BaseModel):
    running: bool
    next_run: Optional[str] = None
    jobs: list[str] = []


class JobFilters(BaseModel):
    min_score: float = Field(default=80, ge=0, le=100)
    source: Optional[str] = None
    limit: int = Field(default=25, ge=1, le=100)
    sort_by: str = Field(default="score", pattern="^(score|date)$")
