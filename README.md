# Agroloxify

**Kyshlox System 02** — satellite-first remote farm monitoring and verification for diaspora and absentee farm owners.

Reference: `docs/Agroloxify_Volume0_Master_Blueprint.docx`

---

## Architecture at a glance

Modular monolith. One deployable FastAPI service + one Celery worker process, decomposed internally by **bounded domain**. Each domain is a self-contained Python package with its own models, schemas, repository, service, and router. Domains talk to each other only through service classes — never by importing each other's models directly. This lets any domain be extracted into a standalone microservice later without rewrites.

```
app/
├── core/                    Cross-cutting: config, db, security, logging, exceptions
├── domains/                 Bounded contexts — each one is a mini-hexagonal module
│   ├── farms/               Farm (tenant root)
│   ├── plots/               Plot polygons (PostGIS geometry)
│   ├── users/               Owner / manager / worker roles + auth
│   ├── tasks/               Assigned work
│   ├── activities/          Geofenced check-ins + attestations
│   ├── expenses/            Money out, reconciled against activities
│   ├── media/               R2 uploads, EXIF, perceptual hash, SHA-256
│   ├── satellite/           Sentinel Hub client + index computation
│   ├── verification/        Cross-pillar rules + confidence engine
│   └── notifications/       Email, WhatsApp, weekly PDF digest
├── api/v1/                  HTTP surface — thin routers that delegate to domain services
├── workers/                 Celery task definitions (satellite ingest, verification jobs)
└── migrations/              Alembic (with PostGIS-aware env.py)
```

## Domain package convention

Every `app/domains/<name>/` folder contains the same file set:

| File          | Responsibility                                                       |
|---------------|----------------------------------------------------------------------|
| `models.py`   | SQLAlchemy 2.0 ORM models. Owned by the domain, nothing else edits.  |
| `schemas.py`  | Pydantic v2 request / response DTOs.                                 |
| `repository.py` | Data-access layer. All SQL lives here.                             |
| `service.py`  | Business logic. Composes repository + other domain services.         |
| `router.py`   | FastAPI router. Thin — validates, calls service, serializes.         |
| `events.py`   | (optional) Domain events emitted when state changes.                 |

## Extraction path (later)

Any domain can graduate to its own service by (a) replacing direct service-class imports with an HTTP or message-bus client, and (b) copying its `models.py` into its own database. Nothing else changes.

## Stack

- Python 3.12, FastAPI, SQLAlchemy 2.0 (async), Pydantic v2
- Postgres with **PostGIS 3+** (Neon supports this)
- Alembic for migrations (with GeoAlchemy2 registration)
- Celery + Redis for background jobs
- GeoAlchemy2, Shapely, rasterio, numpy for geospatial
- Sentinel Hub Process API (primary), Copernicus Open Access Hub (fallback)
- Cloudflare R2 (S3-compatible) for media
- Anthropic Claude for photo-to-activity verification (v1.1)

## Running locally

```bash
cp .env.example .env               # fill in values
docker compose up -d postgres redis
uv sync                            # or: pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
# In a second terminal:
celery -A app.workers.celery_app worker -B --loglevel=info
```

## Nightly satellite readings

`.github/workflows/satellite.yml` runs `python -m app.ingest_satellite` every night on GitHub Actions and saves new readings to the live database, so the Celery worker and Redis do not need to be hosted. It needs three repository secrets: `DATABASE_URL`, `SH_CLIENT_ID` and `SH_CLIENT_SECRET`. To run it by hand, open Actions, "Nightly satellite readings", "Run workflow".

## MVP scope (per Volume 0, §5.1)

Three-week sprint. Do not extend beyond this without documenting in Volume 1.

- Week 1: foundation, auth, data model, plot polygon ingest, R2 upload
- Week 2: worker PWA attestation, owner dashboard, first satellite pull
- Week 3: daily satellite loop, rule-based verification, weekly PDF, live deploy
