"""Satellite repository: read access to stored observations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.satellite.models import SatelliteObservation


class SatelliteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_plot(self, *, plot_id: UUID, farm_id: UUID) -> list[SatelliteObservation]:
        stmt = (
            select(SatelliteObservation)
            .where(
                SatelliteObservation.plot_id == plot_id,
                SatelliteObservation.farm_id == farm_id,
            )
            .order_by(SatelliteObservation.acquired_at)
        )
        return list((await self.session.execute(stmt)).scalars().all())
