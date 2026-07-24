"""Media repository — data access for MediaAsset rows."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.media.models import MediaAsset, MediaStatus


class MediaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, media_id: UUID, farm_id: UUID) -> MediaAsset | None:
        stmt = select(MediaAsset).where(
            MediaAsset.id == media_id, MediaAsset.farm_id == farm_id
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def add(self, media: MediaAsset) -> MediaAsset:
        self.session.add(media)
        await self.session.flush()
        return media

    async def find_by_phash(
        self, *, farm_id: UUID, phash: str, exclude_id: UUID
    ) -> MediaAsset | None:
        """Find any prior finalized asset in this farm with the same phash.

        Exact-match only for now. Fuzzy nearest-neighbour is a Phase 2 upgrade
        (needs an ANN index or precomputed buckets to scale).
        """
        stmt = select(MediaAsset).where(
            MediaAsset.farm_id == farm_id,
            MediaAsset.phash == phash,
            MediaAsset.status == MediaStatus.FINALIZED,
            MediaAsset.id != exclude_id,
        ).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def find_by_sha256(
        self, *, farm_id: UUID, sha256: str, exclude_id: UUID
    ) -> MediaAsset | None:
        stmt = select(MediaAsset).where(
            MediaAsset.farm_id == farm_id,
            MediaAsset.sha256 == sha256,
            MediaAsset.status == MediaStatus.FINALIZED,
            MediaAsset.id != exclude_id,
        ).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none()
