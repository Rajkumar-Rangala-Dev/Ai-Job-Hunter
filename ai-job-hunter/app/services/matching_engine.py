"""
app/services/matching_engine.py
Scores job descriptions against a resume using Groq LLM.
Falls back to sentence-transformer cosine similarity when no LLM key is present.
"""
from __future__ import annotations
import json
import re
import asyncio
from dataclasses import dataclass
from typing import Optional
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.models.resume import Resume
from app.services.job_scraper import JobData

settings = get_settings()

MATCH_PROMPT = """You are a technical recruiter with deep expertise in AI/ML engineering roles.

RESUME SUMMARY:
{resume_summary}

KEY SKILLS: {skills}
EXPERIENCE: {experience_years} years
PAST TITLES: {job_titles}

JOB POSTING:
Title: {job_title}
Company: {company}
Description:
{description}

Evaluate how well this candidate matches the job. Be strict and realistic.

Return ONLY valid JSON (no markdown, no explanation):
{{
  "score": <integer 0-100>,
  "missing_skills": ["skill1", "skill2"],
  "matching_skills": ["skill3", "skill4"],
  "reason": "<2 sentences explaining the score>"
}}

Scoring guide:
- 90-100: Exceptional match, candidate exceeds requirements
- 80-89: Strong match, meets most requirements  
- 60-79: Partial match, significant gaps
- Below 60: Poor match
"""


@dataclass
class MatchResult:
    score: float
    missing_skills: list[str]
    matching_skills: list[str]
    reason: str


# ─── LLM-based matching ───────────────────────────────────────────────────────

@retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=5))
async def _match_with_groq(resume: Resume, job: JobData) -> MatchResult:
    from groq import Groq
    client = Groq(api_key=settings.groq_api_key)

    prompt = MATCH_PROMPT.format(
        resume_summary=resume.summary or "Experienced AI/ML engineer",
        skills=resume.skills[:500],
        experience_years=resume.experience_years or "3+",
        job_titles=resume.job_titles[:200],
        job_title=job.title,
        company=job.company,
        description=job.description[:2000],
    )

    # Run in executor since groq client is sync
    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(
        None,
        lambda: client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=400,
        ),
    )

    content = response.choices[0].message.content.strip()
    content = re.sub(r"^```(?:json)?\s*", "", content)
    content = re.sub(r"\s*```$", "", content)
    data = json.loads(content)

    return MatchResult(
        score=float(data.get("score", 0)),
        missing_skills=data.get("missing_skills", []),
        matching_skills=data.get("matching_skills", []),
        reason=data.get("reason", ""),
    )


# ─── Fallback: sentence-transformer cosine similarity ────────────────────────

_model = None


def _get_embedding_model():
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            logger.info("Loading sentence-transformer model (all-MiniLM-L6-v2)...")
            _model = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Sentence-transformer loaded")
        except Exception as e:
            logger.warning(f"Could not load sentence-transformer: {e}")
    return _model


async def _match_with_embeddings(resume: Resume, job: JobData) -> MatchResult:
    model = _get_embedding_model()
    if model is None:
        # Last resort — keyword overlap scoring
        return _keyword_match(resume, job)

    loop = asyncio.get_event_loop()

    resume_text = f"{resume.summary} Skills: {resume.skills} Titles: {resume.job_titles}"
    job_text = f"{job.title} {job.description[:1000]}"

    def _compute():
        import numpy as np
        embs = model.encode([resume_text, job_text])
        # Cosine similarity
        cos_sim = float(
            np.dot(embs[0], embs[1])
            / (np.linalg.norm(embs[0]) * np.linalg.norm(embs[1]) + 1e-8)
        )
        # Scale to 0-100 with slight boost (cosine rarely hits 1.0 for job matching)
        score = min(100, cos_sim * 130)
        return score

    score = await loop.run_in_executor(None, _compute)

    # Still do keyword gap analysis
    resume_skills = set(s.strip().lower() for s in resume.skills.split(",") if s.strip())
    job_lower = job.description.lower() + " " + job.title.lower()
    from app.services.resume_parser import SKILL_KEYWORDS
    mentioned_skills = {kw for kw in SKILL_KEYWORDS if kw in job_lower}
    missing = [s for s in mentioned_skills if s not in resume_skills][:5]
    matching = [s for s in resume_skills if s in job_lower][:8]

    return MatchResult(
        score=round(score, 1),
        missing_skills=missing,
        matching_skills=matching,
        reason=f"Semantic similarity score: {score:.0f}/100. "
               f"{'Strong alignment with role requirements.' if score >= 80 else 'Moderate alignment.'}",
    )


def _keyword_match(resume: Resume, job: JobData) -> MatchResult:
    """Dead-simple keyword overlap as last resort."""
    resume_skills = set(s.strip().lower() for s in resume.skills.split(",") if s.strip())
    job_text = (job.description + " " + job.title).lower()

    from app.services.resume_parser import SKILL_KEYWORDS
    mentioned = {kw for kw in SKILL_KEYWORDS if kw in job_text}
    if not mentioned:
        return MatchResult(score=50.0, missing_skills=[], matching_skills=[], reason="No skill data available.")

    matched = resume_skills & mentioned
    score = (len(matched) / len(mentioned)) * 100

    return MatchResult(
        score=round(score, 1),
        missing_skills=list(mentioned - matched)[:5],
        matching_skills=list(matched)[:8],
        reason=f"Keyword overlap: {len(matched)}/{len(mentioned)} skills matched.",
    )


# ─── Main scoring function ────────────────────────────────────────────────────

async def score_job(resume: Resume, job: JobData) -> MatchResult:
    """
    Score a single job against a resume.
    Tries LLM first, falls back to embeddings, then keywords.
    """
    if settings.has_groq:
        try:
            result = await _match_with_groq(resume, job)
            logger.debug(f"LLM scored '{job.title}' at {resume}: {result.score}")
            return result
        except Exception as e:
            logger.warning(f"Groq scoring failed for '{job.title}': {e} — using embeddings")

    return await _match_with_embeddings(resume, job)


async def score_jobs_batch(
    resume: Resume,
    jobs: list[JobData],
    concurrency: int = 5,
) -> list[tuple[JobData, MatchResult]]:
    """
    Score all jobs concurrently with a semaphore to respect API rate limits.
    Groq free tier: 30 req/min → concurrency=5 with brief delay is safe.
    """
    semaphore = asyncio.Semaphore(concurrency)
    results: list[tuple[JobData, MatchResult]] = []

    async def _score_one(job: JobData):
        async with semaphore:
            result = await score_job(resume, job)
            # Brief throttle to stay within Groq free tier limits
            if settings.has_groq:
                await asyncio.sleep(0.5)
            return job, result

    tasks = [_score_one(job) for job in jobs]
    pairs = await asyncio.gather(*tasks, return_exceptions=True)

    for pair in pairs:
        if isinstance(pair, Exception):
            logger.error(f"Scoring task failed: {pair}")
        else:
            results.append(pair)

    return results
