"""Farm Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class FarmCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    country: str = Field(default="NG", min_length=2, max_length=2)
    region: str | None = Field(default=None, max_length=100)
    timezone: str = Field(default="Africa/Lagos", max_length=64)


class FarmUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    region: str | None = Field(default=None, max_length=100)
    timezone: str | None = Field(default=None, max_length=64)


class FarmOut(BaseModel):
    id: UUID
    name: str
    country: str
    region: str | None
    timezone: str
    owner_id: UUID
    created_at: datetime

    model_config = {"from_attributes": True}
