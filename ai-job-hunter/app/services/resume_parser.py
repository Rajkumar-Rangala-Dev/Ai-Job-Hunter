"""
app/services/resume_parser.py
Extracts structured data from a PDF resume using PyMuPDF + optional LLM assist.
Falls back to regex/heuristics when no LLM key is available.
"""
from __future__ import annotations
import re
import json
from pathlib import Path
from typing import Optional
from loguru import logger
import fitz  # PyMuPDF

from app.core.config import get_settings

settings = get_settings()

# Known AI/backend skills to look for
SKILL_KEYWORDS = {
    # Languages
    "python", "javascript", "typescript", "go", "rust", "java", "c++", "scala",
    # AI/ML
    "langchain", "llm", "rag", "generative ai", "genai", "openai", "anthropic",
    "hugging face", "transformers", "pytorch", "tensorflow", "keras", "sklearn",
    "scikit-learn", "xgboost", "lightgbm", "nlp", "computer vision", "diffusion",
    "stable diffusion", "llama", "mistral", "groq", "embeddings", "vector db",
    "pinecone", "weaviate", "chroma", "faiss", "langsmith", "dspy",
    # Frameworks / Backend
    "fastapi", "django", "flask", "express", "spring boot", "graphql", "rest api",
    "grpc", "celery", "redis", "rabbitmq", "kafka",
    # Cloud / DevOps
    "aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ci/cd",
    "github actions", "jenkins", "airflow", "mlflow", "kubeflow",
    # Databases
    "sql", "postgresql", "mysql", "sqlite", "mongodb", "elasticsearch",
    "dynamodb", "bigquery", "snowflake",
    # Other
    "git", "linux", "api", "microservices", "agile", "scrum",
}


def extract_text_from_pdf(pdf_path: str | Path) -> str:
    """Extract raw text from PDF using PyMuPDF."""
    doc = fitz.open(str(pdf_path))
    pages = []
    for page in doc:
        pages.append(page.get_text("text"))
    doc.close()
    return "\n".join(pages)


def extract_skills(text: str) -> list[str]:
    """Heuristic skill extraction — case-insensitive keyword scan."""
    text_lower = text.lower()
    found = []
    for skill in SKILL_KEYWORDS:
        # Use word boundary awareness for short terms
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, text_lower):
            found.append(skill)
    return sorted(set(found))


def extract_experience_years(text: str) -> str:
    """Try to find total YoE from common patterns like '3+ years', '5 years experience'."""
    patterns = [
        r"(\d+\.?\d*)\+?\s*years?\s+(?:of\s+)?(?:professional\s+)?experience",
        r"experience\s*[:\-]?\s*(\d+\.?\d*)\+?\s*years?",
        r"(\d+\.?\d*)\+?\s*yrs?\s+(?:of\s+)?(?:experience|exp)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return f"{m.group(1)}+"
    return "3+"  # default assumption


def extract_job_titles(text: str) -> list[str]:
    """Extract likely job titles from text."""
    title_patterns = [
        r"((?:senior|junior|lead|principal|staff|sr\.?|jr\.?)\s+[\w\s]+(?:engineer|developer|scientist|analyst|architect))",
        r"([\w\s]+(?:engineer|developer|scientist|analyst|architect))\s+(?:at|@|\|)",
        r"^([\w\s]+(?:engineer|developer|scientist|analyst|architect))\s*$",
    ]
    titles = []
    for pat in title_patterns:
        matches = re.findall(pat, text, re.IGNORECASE | re.MULTILINE)
        titles.extend([m.strip() for m in matches if len(m.strip()) > 5])
    # Deduplicate, keep max 5
    seen = set()
    result = []
    for t in titles:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            result.append(t)
        if len(result) >= 5:
            break
    return result


def extract_education(text: str) -> str:
    """Extract highest education level."""
    edu_keywords = {
        "phd": "PhD",
        "ph.d": "PhD",
        "doctor": "PhD",
        "master": "Master's",
        "m.s.": "Master's",
        "m.tech": "M.Tech",
        "m.e.": "M.E.",
        "bachelor": "Bachelor's",
        "b.s.": "Bachelor's",
        "b.tech": "B.Tech",
        "b.e.": "B.E.",
    }
    text_lower = text.lower()
    for keyword, label in edu_keywords.items():
        if keyword in text_lower:
            return label
    return "Bachelor's"


async def parse_resume_with_llm(raw_text: str) -> dict:
    """
    Use Groq LLM to extract structured JSON from resume text.
    Falls back to heuristic parsing if LLM is unavailable.
    """
    if not settings.has_groq:
        logger.info("No GROQ_API_KEY — using heuristic resume parsing")
        return _heuristic_parse(raw_text)

    try:
        from groq import Groq
        client = Groq(api_key=settings.groq_api_key)

        prompt = f"""Extract structured information from this resume. Return ONLY valid JSON, no markdown.

Resume text:
{raw_text[:4000]}

Return this exact JSON structure:
{{
  "skills": ["skill1", "skill2"],
  "experience_years": "3+",
  "job_titles": ["title1", "title2"],
  "education": "Bachelor's in Computer Science",
  "summary": "3-sentence professional summary focusing on AI/ML expertise"
}}"""

        response = client.chat.completions.create(
            model=settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=800,
        )

        content = response.choices[0].message.content.strip()
        # Strip any markdown code fences
        content = re.sub(r"^```(?:json)?\s*", "", content)
        content = re.sub(r"\s*```$", "", content)
        data = json.loads(content)

        # Merge with heuristic skills to catch anything LLM missed
        heuristic = _heuristic_parse(raw_text)
        all_skills = list(set(data.get("skills", []) + heuristic["skills"]))
        data["skills"] = sorted(all_skills)
        return data

    except Exception as e:
        logger.warning(f"LLM resume parsing failed: {e} — falling back to heuristics")
        return _heuristic_parse(raw_text)


def _heuristic_parse(raw_text: str) -> dict:
    return {
        "skills": extract_skills(raw_text),
        "experience_years": extract_experience_years(raw_text),
        "job_titles": extract_job_titles(raw_text),
        "education": extract_education(raw_text),
        "summary": (
            f"Experienced professional with {extract_experience_years(raw_text)} years "
            f"in AI/ML engineering. Skills include "
            f"{', '.join(extract_skills(raw_text)[:5])}."
        ),
    }


async def process_resume(pdf_path: str | Path) -> dict:
    """
    Full pipeline: PDF → raw text → structured data.
    Returns a dict ready to store in the Resume model.
    """
    logger.info(f"Parsing resume: {pdf_path}")
    raw_text = extract_text_from_pdf(pdf_path)
    if not raw_text.strip():
        raise ValueError("Could not extract text from PDF. Is it a scanned image?")

    structured = await parse_resume_with_llm(raw_text)
    return {
        "raw_text": raw_text,
        "skills": ",".join(structured.get("skills", [])),
        "experience_years": structured.get("experience_years", "3+"),
        "job_titles": ",".join(structured.get("job_titles", [])),
        "education": structured.get("education", ""),
        "summary": structured.get("summary", ""),
    }
