"""FastAPI application entrypoint.

Registers exception handlers, mounts domain routers, exposes /health.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.core.config import settings
from app.core.exceptions import AppError, RateLimitedError
from app.core.logging import configure_logging, log
from app.domains.farms.router import router as farms_router
from app.domains.media.router import router as media_router
from app.domains.plots.router import router as plots_router
from app.domains.satellite.router import router as satellite_router
from app.domains.users.router import auth_router, router as users_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log.info("app.starting", version=__version__, env=settings.app_env)
    yield
    log.info("app.stopping")


app = FastAPI(
    title="Agroloxify API",
    version=__version__,
    description="Kyshlox System 02 — satellite-first remote farm monitoring and verification.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if not settings.is_production else [settings.app_base_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.code, "message": exc.message, "details": exc.details},
        headers=(
            {"Retry-After": str(exc.retry_after)}
            if isinstance(exc, RateLimitedError)
            else None
        ),
    )


@app.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


# --- Domain routers ---
API_PREFIX = "/api/v1"
app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(users_router, prefix=API_PREFIX)
app.include_router(farms_router, prefix=API_PREFIX)
app.include_router(plots_router, prefix=API_PREFIX)
app.include_router(satellite_router, prefix=API_PREFIX)
app.include_router(media_router, prefix=API_PREFIX)
# TODO wire remaining domain routers as they are implemented:
#   tasks, activities, expenses, verification
