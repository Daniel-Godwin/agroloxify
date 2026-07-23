# Getting started

This is the initial scaffold for **Agroloxify — Kyshlox System 02**. What ships
in this drop:

- Modular monolith layout (10 bounded domains)
- Core (config, DB, security, tenancy, logging, exceptions, shared mixins)
- Full domain models for every table
- Plot domain end-to-end (models → schemas → service → router)
- Satellite pipeline: Sentinel Hub client, index math (NDVI/NDWI/NDMI/EVI/SAVI/RVI), ingest service
- Rule-based verification engine (6 rules, GREEN/AMBER/RED reducer)
- FastAPI app entry, Celery worker, Alembic env with PostGIS init
- Docker Compose for local Postgres+PostGIS + Redis
- Render blueprint (paid tier — no free-tier repeat)
- Unit tests for indices (11) and verification engine (7)

## First steps after `git init`

```bash
# 1. Initialize the repo
git init
git add .
git commit -m "chore: initial scaffold (Kyshlox System 02, Volume 0 §5.1 Week 1 baseline)"

# 2. Create the remote and push
gh repo create agroloxify --private --source=. --push
# (or use GitHub UI + `git remote add origin ... && git push -u origin main`)

# 3. Local infrastructure
cp .env.example .env
# Fill in APP_SECRET_KEY (any 32+ byte random string) — the rest can stay blank
# until you sign up for Sentinel Hub, R2, etc.
docker compose up -d

# 4. Install and migrate
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head

# 5. Run
uvicorn app.main:app --reload
# In another terminal:
celery -A app.workers.celery_app worker -B --loglevel=info

# 6. Verify
curl http://localhost:8000/health
open http://localhost:8000/docs
```

## Running the tests

```bash
pytest tests/test_indices.py -q            # 11 tests, no DB needed
pytest tests/test_verification_engine.py -q # 7 tests, no DB needed
```

## What's next in the sprint (per Volume 0 §5.1)

**Week 1 remaining work:**
- Users domain: schemas + service + router (login, register, worker provisioning)
- Farms domain: create-farm endpoint
- Media domain: R2 signed-URL flow with EXIF + phash pipeline

**Week 2:**
- Tasks + Activities: geofenced check-in endpoint (calls existing `PlotService.assert_point_in_plot`)
- Owner dashboard (Next.js PWA) with MapLibre plot overlays
- First manual satellite pull via `celery call workers.satellite.ingest_for_date`

**Week 3:**
- Nightly satellite ingest (already scheduled in `celery_app.py` beat config)
- Verification service that assembles `ClaimContext` from real DB queries
- Weekly PDF digest via ReportLab
- Live deploy to Render, digitize first farm

## Signing up for external services

- **Neon Postgres** (with PostGIS): https://neon.tech — free tier fine for MVP
- **Cloudflare R2**: https://dash.cloudflare.com → R2 — first 10 GB/month free
- **Sentinel Hub**: https://www.sentinel-hub.com — 30-day free trial, then €30/month
- **Anthropic API**: https://console.anthropic.com (for v1.1 vision verification)
- **Termii** or **Meta WhatsApp Business API**: for v1.1 attestation channel

## Domain package convention (reminder)

When adding a domain, mirror `app/domains/plots/`:

```
domains/<name>/
├── __init__.py
├── models.py      # SQLAlchemy ORM, owned by this domain
├── schemas.py     # Pydantic DTOs (in/out)
├── repository.py  # optional; SQL access layer
├── service.py     # business logic
├── router.py      # FastAPI router
└── events.py      # optional; domain events
```

Then mount the router in `app/main.py`:

```python
from app.domains.<name>.router import router as <name>_router
app.include_router(<name>_router, prefix=API_PREFIX)
```

## Notes for CI (later)

- Add `.github/workflows/ci.yml` running `ruff check .`, `mypy app`, and `pytest`
- Wire the branch protection: no merges to `main` without green CI
- Add `alembic upgrade head` as a Render pre-deploy step

## Repo hygiene

- Never commit `.env` — real secrets go in Render's env var UI
- Never edit an Alembic migration that's already been applied to Neon; write a new one
- Keep domain models framework-agnostic (no FastAPI imports in `models.py` or `service.py`)
