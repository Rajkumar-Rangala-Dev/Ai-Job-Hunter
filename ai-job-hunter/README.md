# 🤖 AI Job Hunter

Automatically finds, scores, and surfaces AI/ML/LLM job postings that match your resume — daily.

**Stack:** FastAPI · SQLite · Groq LLM · Sentence-Transformers · APScheduler · Docker  
**Cost:** $0/month (all free-tier APIs)

---

## ✨ Features

| Feature | Details |
|---|---|
| Resume parsing | Upload PDF → extract skills, experience, titles via LLM |
| Multi-source scraping | RemoteOK, WeWorkRemotely, The Muse, Adzuna (optional) |
| LLM matching | Groq (llama3-70b) scores each job 0–100 against your resume |
| Smart filtering | Only shows jobs ≥ 80% match, max 25/day |
| Auto-pilot | APScheduler runs the pipeline daily at 08:00 UTC |
| Clean UI | Tailwind frontend — upload, filter, sort, apply |
| Fallback mode | Works without any API keys using sentence-transformers |

---

## 🚀 Quick Start (Local)

### 1. Clone and configure

```bash
git clone https://github.com/yourname/ai-job-hunter.git
cd ai-job-hunter
cp .env.example .env
```

Edit `.env` — at minimum set:
```
GROQ_API_KEY=your_key_here   # free at console.groq.com
```

### 2. Run with Docker (recommended)

```bash
docker compose up --build
```

Open → **http://localhost:8000**

### 3. Run locally (Python)

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

---

## 🔑 Free API Keys Setup

### Groq (LLM — required for best results)
1. Go to [console.groq.com](https://console.groq.com)
2. Create account → API Keys → Create Key
3. Add to `.env`: `GROQ_API_KEY=gsk_...`
4. Free tier: 30 req/min, 14,400 req/day — more than enough

### Adzuna (optional — more job listings)
1. Go to [developer.adzuna.com](https://developer.adzuna.com)
2. Register → get App ID + App Key
3. Add to `.env`: `ADZUNA_APP_ID=...` and `ADZUNA_APP_KEY=...`
4. Free tier: 250 requests/day

### No API keys at all?
The app still works! It will use sentence-transformers (runs locally, no internet needed for matching) and scrape RemoteOK + WeWorkRemotely which need no keys.

---

## 📁 Project Structure

```
ai-job-hunter/
├── app/
│   ├── main.py                  # FastAPI app factory + lifespan
│   ├── core/
│   │   ├── config.py            # All settings via pydantic-settings
│   │   ├── database.py          # SQLAlchemy engine + session
│   │   └── logging.py           # Loguru setup
│   ├── models/
│   │   ├── job.py               # Job ORM model
│   │   └── resume.py            # Resume ORM model
│   ├── api/
│   │   ├── schemas.py           # Pydantic request/response models
│   │   └── routes/
│   │       ├── jobs.py          # GET /jobs, POST /run-pipeline
│   │       └── resume.py        # POST /resume/upload
│   └── services/
│       ├── resume_parser.py     # PDF → structured data
│       ├── job_scraper.py       # Multi-source async scraper
│       ├── matching_engine.py   # LLM + embedding scoring
│       ├── job_pipeline.py      # Orchestrator
│       └── scheduler.py        # APScheduler cron
├── frontend/
│   └── index.html               # Single-page Tailwind UI
├── tests/
│   └── test_pipeline.py
├── data/                        # SQLite DB + resume PDFs (gitignored)
├── logs/                        # Rotating log files (gitignored)
├── .env.example
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── render.yaml
```

---

## 🌐 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/resume/upload` | Upload PDF resume |
| `GET` | `/api/resume/active` | Get active resume |
| `GET` | `/api/jobs/matched` | Top matched jobs (≥80%) |
| `GET` | `/api/jobs/all?min_score=70` | All jobs with filters |
| `GET` | `/api/jobs/stats` | Dashboard statistics |
| `POST` | `/api/jobs/run-pipeline` | Trigger manual pipeline run |
| `GET` | `/api/docs` | Swagger UI |

---

## ☁️ Deployment

### Option A: Render.com (recommended — free)

1. Push code to GitHub
2. Go to [render.com](https://render.com) → New → Blueprint
3. Connect your repo — Render auto-detects `render.yaml`
4. Set secret env vars in dashboard:
   - `GROQ_API_KEY`
   - `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` (if using)
5. Deploy → your app is live at `https://ai-job-hunter-xxxx.onrender.com`

**Note:** Free tier sleeps after 15min inactivity. Upgrade to Starter ($7/mo) to avoid cold starts.

---

### Option B: Railway.app

```bash
# Install Railway CLI
npm install -g @railway/cli
railway login
railway init
railway up
```

Set env vars in the Railway dashboard. Railway auto-detects Dockerfile.

---

### Option C: AWS ECS (production-grade)

```bash
# 1. Build and push to ECR
aws ecr create-repository --repository-name ai-job-hunter
docker build -t ai-job-hunter .
docker tag ai-job-hunter:latest <account>.dkr.ecr.<region>.amazonaws.com/ai-job-hunter:latest
aws ecr get-login-password | docker login --username AWS --password-stdin <account>.dkr.ecr.<region>.amazonaws.com
docker push <account>.dkr.ecr.<region>.amazonaws.com/ai-job-hunter:latest

# 2. Create ECS cluster + Fargate task (use AWS Console or Terraform)
# 3. Mount EFS volume at /app/data for persistent SQLite
# 4. Set env vars as ECS secrets (AWS Secrets Manager)
```

For production AWS, consider switching `DATABASE_URL` to RDS PostgreSQL — just change the connection string, SQLAlchemy handles the rest.

---

### Option D: Docker on any VPS (DigitalOcean, Hetzner, etc.)

```bash
# On your VPS
git clone https://github.com/yourname/ai-job-hunter.git
cd ai-job-hunter
cp .env.example .env && nano .env   # fill in keys
docker compose up -d

# Optional: set up nginx reverse proxy + SSL with certbot
```

---

## ⏰ Cron Job Configuration

The scheduler runs inside the app process via APScheduler. Default: **08:00 UTC daily**.

Change in `.env`:
```
CRON_HOUR=8     # 0-23, UTC
CRON_MINUTE=0   # 0-59
```

**Manual trigger:** Hit `POST /api/jobs/run-pipeline` or click "Run Now" in the UI.

**External cron option** (if app sleeps on free tier):
Use a free uptime monitor like UptimeRobot to ping `POST /api/jobs/run-pipeline` daily.

```
# UptimeRobot → HTTP(s) monitor → POST
URL: https://your-app.onrender.com/api/jobs/run-pipeline
Method: POST
Interval: 1440 minutes (daily)
```

---

## 💡 Cost Optimization Tips

| Resource | Free tier | Notes |
|---|---|---|
| **Groq LLM** | 14,400 req/day | More than enough for 25-50 jobs/day |
| **RemoteOK** | Unlimited | No key needed |
| **WeWorkRemotely** | Unlimited RSS | No key needed |
| **The Muse** | Unlimited | No key needed |
| **Adzuna** | 250 req/day | Optional, add for more listings |
| **Render hosting** | Free | Sleeps on inactivity |
| **sentence-transformers** | Free | Runs locally, no API cost |

**Monthly cost at full scale: $0** (on free tiers)

**To scale up:** Upgrade Render to Starter ($7/mo) for no sleep + upgrade Groq to paid if you process >500 jobs/day.

---

## 🛠️ Development Tips

```bash
# Run tests
pytest tests/ -v

# Check logs
tail -f logs/app.log

# Inspect database
sqlite3 data/jobs.db ".tables"
sqlite3 data/jobs.db "SELECT title, company, match_score FROM jobs ORDER BY match_score DESC LIMIT 10;"

# Force a pipeline run
curl -X POST http://localhost:8000/api/jobs/run-pipeline

# Check scheduler status
curl http://localhost:8000/health
```

---

## 🔧 Customization

**Change match threshold** (default 80%):
```
MATCH_THRESHOLD=75   # in .env
```

**Add more job keywords** — edit `AI_KEYWORDS` in `app/services/job_scraper.py`

**Change LLM model** — edit `GROQ_MODEL` in `.env`:
- `llama3-70b-8192` — best quality (default)
- `mixtral-8x7b-32768` — faster, slightly lower quality
- `llama3-8b-8192` — fastest, good for high volume

**Swap to OpenRouter** (100+ free models):
Set `OPENROUTER_API_KEY` and update `matching_engine.py` to use the OpenRouter base URL.

---

## 📊 Portfolio Highlights

This project demonstrates:
- **Async Python** — `asyncio.gather` for concurrent scraping
- **FastAPI patterns** — dependency injection, pydantic validation, lifespan events
- **LLM integration** — structured output extraction, fallback chains
- **Production patterns** — retry logic (tenacity), structured logging (loguru), environment config
- **Database design** — deduplication via unique constraints, WAL mode for SQLite
- **DevOps** — multi-stage Docker build, health checks, CI/CD via GitHub Actions
- **Scheduler** — APScheduler with cron triggers, graceful shutdown
