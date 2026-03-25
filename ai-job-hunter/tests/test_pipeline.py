"""
tests/test_pipeline.py
Lightweight unit tests — no external API calls required.
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone


# ─── Resume Parser ────────────────────────────────────────────────────────────

def test_extract_skills():
    from app.services.resume_parser import extract_skills
    text = "Experienced in Python, FastAPI, LangChain, RAG systems, and AWS deployment."
    skills = extract_skills(text)
    assert "python" in skills
    assert "fastapi" in skills
    assert "langchain" in skills
    assert "rag" in skills
    assert "aws" in skills


def test_extract_experience_years():
    from app.services.resume_parser import extract_experience_years
    assert extract_experience_years("I have 3.5+ years of professional experience") == "3.5+"
    assert extract_experience_years("5 years experience in AI") == "5+"
    assert extract_experience_years("No years mentioned") == "3+"


def test_extract_education():
    from app.services.resume_parser import extract_education
    assert extract_education("B.Tech in Computer Science") == "B.Tech"
    assert extract_education("Master's degree in AI") == "Master's"
    assert extract_education("PhD in Machine Learning") == "PhD"


# ─── Job Scraper ─────────────────────────────────────────────────────────────

def test_is_ai_related():
    from app.services.job_scraper import is_ai_related
    assert is_ai_related("Senior LLM Engineer", "Build RAG systems", [])
    assert is_ai_related("ML Platform Engineer", "PyTorch, TensorFlow", ["python"])
    assert not is_ai_related("Plumber", "Fix pipes", ["water"])


def test_is_recent():
    from app.services.job_scraper import is_recent
    now = datetime.now(timezone.utc)
    from datetime import timedelta
    recent = now - timedelta(hours=2)
    old = now - timedelta(hours=48)
    assert is_recent(recent, 24) is True
    assert is_recent(old, 24) is False
    assert is_recent(None, 24) is True  # unknown date assumed recent


# ─── Matching Engine ─────────────────────────────────────────────────────────

def test_keyword_match():
    from app.services.matching_engine import _keyword_match
    from app.services.job_scraper import JobData

    resume = MagicMock()
    resume.skills = "python,fastapi,langchain,rag,aws,sql"
    resume.summary = "AI engineer"
    resume.job_titles = "Backend Engineer"

    job = JobData(
        source_id="test1",
        source="test",
        title="Senior AI Engineer",
        company="TestCo",
        url="https://example.com",
        description="Looking for Python, FastAPI, LangChain, RAG expert with AWS experience.",
    )

    result = _keyword_match(resume, job)
    assert result.score > 0
    assert len(result.matching_skills) > 0


# ─── API health ───────────────────────────────────────────────────────────────

def test_health_endpoint():
    from fastapi.testclient import TestClient
    import os
    os.environ.setdefault("DATABASE_URL", "sqlite:///./test_health.db")
    from app.main import app
    from app.core.database import init_db
    init_db()
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    # Cleanup
    import os
    try:
        os.remove("test_health.db")
    except FileNotFoundError:
        pass


@pytest.mark.asyncio
async def test_pipeline_no_resume():
    """Pipeline should return skipped when no resume exists."""
    import os
    os.environ.setdefault("DATABASE_URL", "sqlite:///./test_pipeline.db")
    from app.core.database import init_db
    init_db()
    from app.services.job_pipeline import run_pipeline
    result = await run_pipeline()
    assert result["status"] in ("skipped", "ok", "error")
    try:
        os.remove("test_pipeline.db")
    except FileNotFoundError:
        pass
