"""User repository. All SQL for the users table lives here.

The repository is deliberately dumb — it only knows how to read and write. Any
business rule (password hashing, role validation, tenant scoping) belongs in the
service layer, so the repository can be reused, mocked, or replaced.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User, UserRole


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_for_update(self, user_id: UUID) -> User | None:
        """Locks the row until the transaction ends."""
        return await self.session.get(
            User, user_id, with_for_update=True, populate_existing=True
        )

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_phone(self, phone: str) -> User | None:
        stmt = select(User).where(User.phone == phone)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_identifier(self, identifier: str) -> User | None:
        """Look up by email OR phone in a single query."""
        needle = identifier.strip()
        stmt = select(User).where(
            or_(User.email == needle.lower(), User.phone == needle)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_by_farm(
        self, *, farm_id: UUID, role: UserRole | None = None
    ) -> list[User]:
        stmt = select(User).where(User.farm_id == farm_id).order_by(User.created_at)
        if role is not None:
            stmt = stmt.where(User.role == role)
        return list((await self.session.execute(stmt)).scalars().all())

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user

    async def bind_to_farm(self, *, user_id: UUID, farm_id: UUID) -> None:
        """Attach an owner account to the farm they just created."""
        user = await self.get(user_id)
        if user is not None:
            user.farm_id = farm_id
            await self.session.flush()
