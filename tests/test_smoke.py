"""Smoke test: the FastAPI app imports and all expected routes are mounted.

If any router has an import error or the app fails to construct, this catches
it immediately. Kept as a very cheap first-line test.
"""

from __future__ import annotations

import os

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)


def test_app_imports_and_routes_are_registered() -> None:
    from app.main import app

    # OpenAPI is the source of truth: it walks nested routers and reflects the
    # final URL surface, independent of FastAPI's internal Route/Mount split.
    paths = set(app.openapi()["paths"].keys())

    # Ops
    assert "/health" in paths

    # Auth
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/refresh" in paths
    assert "/api/v1/auth/reissue" in paths

    # Users
    assert "/api/v1/users/me" in paths
    assert "/api/v1/users" in paths

    # Farms
    assert "/api/v1/farms" in paths
    assert "/api/v1/farms/me" in paths

    # Plots
    assert "/api/v1/plots" in paths
    assert "/api/v1/plots/{plot_id}" in paths
    assert "/api/v1/plots/{plot_id}/observations" in paths

    # Media
    assert "/api/v1/media/upload-intent" in paths
    assert "/api/v1/media/{media_id}/finalize" in paths
    assert "/api/v1/media/{media_id}" in paths


def test_openapi_schema_generates() -> None:
    """Guards against Pydantic model mistakes that only surface at schema time."""
    from app.main import app

    schema = app.openapi()
    assert schema["info"]["title"] == "Agroloxify API"
    assert "paths" in schema and len(schema["paths"]) > 0
