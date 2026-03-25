"""
app/services/job_scraper.py
Fetches AI/ML/LLM jobs from multiple free sources.
Each scraper returns List[JobData] dicts.
"""
from __future__ import annotations
import asyncio
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from typing import Optional
import httpx
import feedparser
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.core.config import get_settings

settings = get_settings()

AI_KEYWORDS = [
    "ai", "artificial intelligence", "machine learning", "deep learning",
    "llm", "large language model", "generative ai", "genai",
    "nlp", "natural language processing", "rag", "retrieval",
    "langchain", "langsmith", "openai", "anthropic", "hugging face",
    "ml engineer", "ai engineer", "data scientist", "mlops",
    "python", "fastapi", "pytorch", "tensorflow",
]


@dataclass
class JobData:
    source_id: str
    source: str
    title: str
    company: str
    url: str
    description: str
    location: str = "Remote"
    tags: list[str] = field(default_factory=list)
    salary: str = ""
    posted_at: Optional[datetime] = None


def is_ai_related(title: str, description: str, tags: list[str]) -> bool:
    """Quick keyword check before expensive LLM matching."""
    combined = f"{title} {description[:200]} {' '.join(tags)}".lower()
    return any(kw in combined for kw in AI_KEYWORDS)


def is_recent(dt: Optional[datetime], hours: int = 24) -> bool:
    if dt is None:
        return True  # assume recent if no date
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    return dt >= cutoff


# ─── RemoteOK (free JSON API, no key) ────────────────────────────────────────

@retry(
    retry=retry_if_exception_type(httpx.HTTPError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
)
async def fetch_remoteok(client: httpx.AsyncClient) -> list[JobData]:
    if not settings.remoteok_enabled:
        return []
    logger.info("Fetching RemoteOK jobs...")
    jobs: list[JobData] = []
    try:
        url = "https://remoteok.com/api?tag=ai"
        resp = await client.get(url, headers={"User-Agent": "AI-Job-Hunter/1.0"}, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        # First element is a legal disclaimer dict — skip it
        for item in data[1:]:
            if not isinstance(item, dict):
                continue
            posted_at = None
            if item.get("date"):
                try:
                    posted_at = datetime.fromisoformat(item["date"].replace("Z", "+00:00"))
                except Exception:
                    pass
            if not is_recent(posted_at, settings.hours_lookback):
                continue
            job = JobData(
                source_id=str(item.get("id", "")),
                source="remoteok",
                title=item.get("position", ""),
                company=item.get("company", ""),
                url=item.get("url", ""),
                description=item.get("description", ""),
                location="Remote",
                tags=item.get("tags", []),
                salary=item.get("salary", ""),
                posted_at=posted_at,
            )
            if is_ai_related(job.title, job.description, job.tags):
                jobs.append(job)
        logger.info(f"RemoteOK: found {len(jobs)} AI jobs")
    except Exception as e:
        logger.error(f"RemoteOK scraper error: {e}")
    return jobs


# ─── WeWorkRemotely (free RSS) ────────────────────────────────────────────────

async def fetch_wwr(client: httpx.AsyncClient) -> list[JobData]:
    if not settings.wwr_enabled:
        return []
    logger.info("Fetching WeWorkRemotely jobs...")
    jobs: list[JobData] = []
    feeds = [
        "https://weworkremotely.com/categories/remote-programming-jobs.rss",
        "https://weworkremotely.com/categories/remote-data-science-jobs.rss",
    ]
    try:
        for feed_url in feeds:
            resp = await client.get(feed_url, timeout=15)
            feed = feedparser.parse(resp.text)
            for entry in feed.entries:
                published_parsed = entry.get("published_parsed")
                posted_at = None
                if published_parsed:
                    posted_at = datetime(*published_parsed[:6], tzinfo=timezone.utc)
                if not is_recent(posted_at, settings.hours_lookback):
                    continue
                title = entry.get("title", "")
                # WWR title format: "Company: Job Title"
                company, _, job_title = title.partition(": ")
                desc = entry.get("summary", "")
                job = JobData(
                    source_id=entry.get("id", entry.get("link", "")),
                    source="wwr",
                    title=job_title or title,
                    company=company or "Unknown",
                    url=entry.get("link", ""),
                    description=desc,
                    location="Remote",
                    posted_at=posted_at,
                )
                if is_ai_related(job.title, job.description, []):
                    jobs.append(job)
        logger.info(f"WWR: found {len(jobs)} AI jobs")
    except Exception as e:
        logger.error(f"WWR scraper error: {e}")
    return jobs


# ─── Adzuna (free tier — 250 req/day) ────────────────────────────────────────

async def fetch_adzuna(client: httpx.AsyncClient) -> list[JobData]:
    if not settings.adzuna_enabled or not settings.adzuna_app_id:
        return []
    logger.info("Fetching Adzuna jobs...")
    jobs: list[JobData] = []
    try:
        base = "https://api.adzuna.com/v1/api/jobs/us/search/1"
        params = {
            "app_id": settings.adzuna_app_id,
            "app_key": settings.adzuna_app_key,
            "results_per_page": 20,
            "what": "AI engineer LLM machine learning",
            "max_days_old": 1,
            "content-type": "application/json",
        }
        resp = await client.get(base, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("results", []):
            created = item.get("created")
            posted_at = None
            if created:
                try:
                    posted_at = datetime.fromisoformat(created.replace("Z", "+00:00"))
                except Exception:
                    pass
            job = JobData(
                source_id=str(item.get("id", "")),
                source="adzuna",
                title=item.get("title", ""),
                company=item.get("company", {}).get("display_name", ""),
                url=item.get("redirect_url", ""),
                description=item.get("description", ""),
                location=item.get("location", {}).get("display_name", "Remote"),
                salary=(
                    f"${item.get('salary_min', 0):,.0f} - ${item.get('salary_max', 0):,.0f}"
                    if item.get("salary_min")
                    else ""
                ),
                posted_at=posted_at,
            )
            if is_ai_related(job.title, job.description, []):
                jobs.append(job)
        logger.info(f"Adzuna: found {len(jobs)} AI jobs")
    except Exception as e:
        logger.error(f"Adzuna scraper error: {e}")
    return jobs


# ─── The Muse (free, no key) ─────────────────────────────────────────────────

async def fetch_themuse(client: httpx.AsyncClient) -> list[JobData]:
    if not settings.themuse_enabled:
        return []
    logger.info("Fetching The Muse jobs...")
    jobs: list[JobData] = []
    try:
        params = {
            "category": "Data Science",
            "level": "Senior Level,Mid Level",
            "page": 1,
        }
        resp = await client.get(
            "https://www.themuse.com/api/public/jobs",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("results", []):
            published_on = item.get("publication_date")
            posted_at = None
            if published_on:
                try:
                    posted_at = datetime.fromisoformat(published_on.replace("Z", "+00:00"))
                except Exception:
                    pass
            if not is_recent(posted_at, settings.hours_lookback):
                continue
            # Description is HTML — strip tags
            desc = item.get("contents", "")
            desc = _strip_html(desc)
            locations = item.get("locations", [])
            location = locations[0].get("name", "Remote") if locations else "Remote"
            company = item.get("company", {}).get("name", "")
            job = JobData(
                source_id=str(item.get("id", "")),
                source="themuse",
                title=item.get("name", ""),
                company=company,
                url=item.get("refs", {}).get("landing_page", ""),
                description=desc,
                location=location,
                posted_at=posted_at,
            )
            if is_ai_related(job.title, job.description, []):
                jobs.append(job)
        logger.info(f"The Muse: found {len(jobs)} AI jobs")
    except Exception as e:
        logger.error(f"The Muse scraper error: {e}")
    return jobs


def _strip_html(html: str) -> str:
    """Minimal HTML tag stripper."""
    import re
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# ─── Aggregator ──────────────────────────────────────────────────────────────

async def fetch_all_jobs() -> list[JobData]:
    """
    Fetch from all enabled sources concurrently.
    Returns deduplicated list sorted by posted_at desc.
    """
    async with httpx.AsyncClient(
        follow_redirects=True,
        headers={"User-Agent": "AI-Job-Hunter/1.0 (portfolio project)"},
    ) as client:
        results = await asyncio.gather(
            fetch_remoteok(client),
            fetch_wwr(client),
            fetch_adzuna(client),
            fetch_themuse(client),
            return_exceptions=True,
        )

    all_jobs: list[JobData] = []
    for r in results:
        if isinstance(r, Exception):
            logger.error(f"Scraper raised: {r}")
        elif isinstance(r, list):
            all_jobs.extend(r)

    # Sort newest first
    all_jobs.sort(key=lambda j: j.posted_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    logger.info(f"Total raw AI jobs fetched: {len(all_jobs)}")
    return all_jobs
