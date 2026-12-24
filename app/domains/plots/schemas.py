from datetime import date
from typing import Any
from uuid import UUID

from geoalchemy2.elements import WKBElement, WKTElement
from geoalchemy2.shape import to_shape
from pydantic import BaseModel, Field, field_validator
from shapely.geometry import mapping


class GeoJSONPolygon(BaseModel):
    type: str = Field(pattern="^Polygon$")
    coordinates: list[list[list[float]]]


class PlotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    crop: str | None = Field(default=None, max_length=80)
    planted_at: date | None = None
    boundary: GeoJSONPolygon
    boundary_is_approximate: bool = False
    part_of_id: UUID | None = None


class PlotUpdate(BaseModel):
    """Only the fields that are sent change. A null `crop` clears it."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    crop: str | None = Field(default=None, max_length=80)
    boundary: GeoJSONPolygon | None = None
    boundary_is_approximate: bool | None = None


class SectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    boundary: GeoJSONPolygon


class SplitRequest(BaseModel):
    """The sections a plot is divided into. Together they have to fill it."""

    sections: list[SectionIn] = Field(min_length=2, max_length=10)


class PlotOut(BaseModel):
    id: UUID
    farm_id: UUID
    part_of_id: UUID | None
    name: str
    crop: str | None
    planted_at: date | None
    active: bool
    area_ha: float
    boundary: GeoJSONPolygon
    boundary_is_approximate: bool

    model_config = {"from_attributes": True}

    @field_validator("boundary", mode="before")
    @classmethod
    def _geometry_to_geojson(cls, value: Any) -> Any:
        """Database rows hold PostGIS geometry; clients get GeoJSON."""
        if isinstance(value, str):  # a plot created in this request, not yet re-read
            value = WKTElement(value, extended=True)
        if isinstance(value, WKBElement | WKTElement):
            return mapping(to_shape(value))
        return value
