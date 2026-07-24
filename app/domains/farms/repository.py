"""Farm repository — data access only."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.farms.models import Farm


class FarmRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, farm_id: UUID) -> Farm | None:
        return await self.session.get(Farm, farm_id)

    async def get_by_owner(self, owner_id: UUID) -> Farm | None:
        stmt = select(Farm).where(Farm.owner_id == owner_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def add(self, farm: Farm) -> Farm:
        self.session.add(farm)
        await self.session.flush()
        return farm
