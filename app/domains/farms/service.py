"""Farm service.

Central rule: creating a farm ALSO binds the calling owner to it via
UserRepository.bind_to_farm, in the same DB transaction. Either both succeed
or both roll back — we never leave an orphaned farm with no owner, or an owner
with a farm_id pointing at a farm that was rolled back.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.tenancy import CurrentUser
from app.domains.farms.models import Farm
from app.domains.farms.repository import FarmRepository
from app.domains.farms.schemas import FarmCreate, FarmUpdate
from app.domains.users.repository import UserRepository


class FarmService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = FarmRepository(session)
        self.users = UserRepository(session)

    async def create_farm_for_owner(
        self, *, actor: CurrentUser, payload: FarmCreate
    ) -> Farm:
        """Owner path only. First-time-owner flow: creates the farm row and
        binds the owner's user record to it in the same transaction."""
        actor.require_role("owner")

        # An owner can only have one farm in v1 — this rule may relax later
        # for portfolio owners, but for now we enforce it explicitly so the
        # single-farm mental model everyone has actually matches the DB.
        existing = await self.repo.get_by_owner(actor.id)
        if existing is not None:
            raise ConflictError(
                "This owner already has a farm. Multi-farm portfolios are not "
                "supported yet."
            )

        farm = Farm(
            name=payload.name.strip(),
            country=payload.country.upper(),
            region=payload.region,
            timezone=payload.timezone,
            owner_id=actor.id,
        )
        await self.repo.add(farm)
        await self.users.bind_to_farm(user_id=actor.id, farm_id=farm.id)
        return farm

    async def get_for_actor(self, *, actor: CurrentUser) -> Farm:
        farm_id = actor.require_farm()
        farm = await self.repo.get(farm_id)
        if farm is None:
            raise NotFoundError("Farm not found")
        return farm

    async def update(
        self, *, actor: CurrentUser, payload: FarmUpdate
    ) -> Farm:
        actor.require_role("owner", "manager")
        farm = await self.get_for_actor(actor=actor)
        if payload.name is not None:
            farm.name = payload.name.strip()
        if payload.region is not None:
            farm.region = payload.region
        if payload.timezone is not None:
            farm.timezone = payload.timezone
        await self.session.flush()
        return farm
