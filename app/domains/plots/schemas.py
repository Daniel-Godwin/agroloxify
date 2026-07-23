from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field


class GeoJSONPolygon(BaseModel):
    type: str = Field(pattern="^Polygon$")
    coordinates: list[list[list[float]]]


class PlotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    crop: str | None = Field(default=None, max_length=80)
    planted_at: date | None = None
    boundary: GeoJSONPolygon


class PlotOut(BaseModel):
    id: UUID
    farm_id: UUID
    name: str
    crop: str | None
    planted_at: date | None
    active: bool
    area_ha: float

    model_config = {"from_attributes": True}
