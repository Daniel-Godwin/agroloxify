from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel

from app.domains.satellite.models import SatelliteSource


class ObservationOut(BaseModel):
    """One satellite reading of a plot. `acquired_at` is the day of the image."""

    id: UUID
    source: SatelliteSource
    acquired_at: datetime
    ndvi_mean: float | None
    ndwi_mean: float | None
    ndmi_mean: float | None
    evi_mean: float | None
    savi_mean: float | None
    rvi_mean: float | None
    cloud_pct: float | None
    # Measured before the plot's outline was last changed.
    on_earlier_outline: bool = False

    model_config = {"from_attributes": True}


class PossibleCutOut(BaseModel):
    """A sudden radar drop between two passes. A harvest looks like this, but so
    can clearing, ploughing or flooding, so never present it as confirmed."""

    after: date
    before: date
    fall_db: float

    model_config = {"from_attributes": True}
