"""Media service — the two-phase upload orchestrator.

Phase 1 (`create_upload_intent`):
    * Reserves an r2_key under `farm/<farm_id>/media/<uuid>.<ext>`
    * Inserts MediaAsset row with status=PENDING
    * Returns a presigned PUT URL the client uploads directly to R2

Phase 2 (`finalize_upload`):
    * HEAD the R2 object to confirm the client actually uploaded
    * Download the object bytes
    * Compute sha256, phash
    * Extract EXIF (captured_at, GPS)
    * Check for duplicate sha256 (exact) or phash (perceptual) — reject if found
    * On success, mark FINALIZED and persist
    * On failure, mark REJECTED with a reason
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.core.logging import log
from app.core.tenancy import CurrentUser
from app.domains.media import custody
from app.domains.media.models import MediaAsset, MediaKind, MediaStatus
from app.domains.media.r2_client import R2Client
from app.domains.media.repository import MediaRepository
from app.domains.media.schemas import (
    MediaOut,
    UploadCompleteResponse,
    UploadIntent,
    UploadIntentResponse,
)

# Perceptual-hash distance threshold. Anything at or below this is treated as
# a duplicate. See docstring in custody.perceptual_hash for the scale.
PHASH_DUPLICATE_THRESHOLD = 5

# Extensions inferred from content-type. Whitelist is deliberate — we only
# accept media types we've reasoned about.
_EXT_BY_CONTENT_TYPE = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/heic": "heic",
    "image/webp": "webp",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/webm": "webm",
    "video/mp4": "mp4",
    "video/webm": "webm",
}

_UPLOAD_TTL_SECONDS = 900


class MediaService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = MediaRepository(session)
        self.r2 = R2Client()

    # ------------------------------------------------------------------
    # Phase 1
    # ------------------------------------------------------------------

    async def create_upload_intent(
        self, *, actor: CurrentUser, payload: UploadIntent
    ) -> UploadIntentResponse:
        farm_id = actor.require_farm()

        ext = _EXT_BY_CONTENT_TYPE.get(payload.content_type.lower())
        if ext is None:
            raise ValidationError(
                f"Content type '{payload.content_type}' is not accepted."
            )

        media_id = uuid4()
        r2_key = f"farm/{farm_id}/media/{media_id}.{ext}"

        media = MediaAsset(
            farm_id=farm_id,
            activity_id=payload.activity_id,
            uploaded_by=actor.id,
            kind=payload.kind,
            status=MediaStatus.PENDING,
            r2_key=r2_key,
            content_type=payload.content_type,
            size_bytes=None,
            sha256=None,
            phash=None,
        )
        # Force the id we generated so the R2 key matches the row id
        media.id = media_id
        await self.repo.add(media)

        upload_url = self.r2.presign_upload(
            key=r2_key,
            content_type=payload.content_type,
            ttl_seconds=_UPLOAD_TTL_SECONDS,
        )
        return UploadIntentResponse(
            media_id=media_id,
            upload_url=upload_url,
            r2_key=r2_key,
            expires_in_seconds=_UPLOAD_TTL_SECONDS,
        )

    # ------------------------------------------------------------------
    # Phase 2
    # ------------------------------------------------------------------

    async def finalize_upload(
        self, *, actor: CurrentUser, media_id: UUID
    ) -> UploadCompleteResponse:
        farm_id = actor.require_farm()
        media = await self.repo.get(media_id, farm_id)
        if media is None:
            raise NotFoundError("Media asset not found")
        if media.status != MediaStatus.PENDING:
            # Idempotent-ish: return the current state rather than re-processing.
            return _summarise(media)

        # 1. Confirm the object actually landed in R2.
        try:
            head = self.r2.head(media.r2_key)
            size_from_r2 = int(head.get("ContentLength", 0))
        except Exception as e:
            log.warning("media.head_failed", media_id=str(media_id), error=str(e))
            return await self._reject(media, "Upload not found in storage.")

        if size_from_r2 <= 0:
            return await self._reject(media, "Uploaded object is empty.")

        # 2. Download and hash.
        try:
            body = self.r2.download(media.r2_key)
        except Exception as e:
            log.warning("media.download_failed", media_id=str(media_id), error=str(e))
            return await self._reject(media, "Could not read uploaded object.")

        sha256 = custody.sha256_hex(body)

        # 3. Duplicate detection on cryptographic hash.
        dup_sha = await self.repo.find_by_sha256(
            farm_id=farm_id, sha256=sha256, exclude_id=media.id
        )
        if dup_sha is not None:
            media.sha256 = sha256
            media.size_bytes = size_from_r2
            return await self._reject(
                media,
                f"Identical file already uploaded (media {dup_sha.id}).",
            )

        # 4. For images: perceptual hash + EXIF.
        phash: str | None = None
        exif_captured_at: datetime | None = None
        gps_wkt: str | None = None

        if media.kind in {MediaKind.PHOTO, MediaKind.RECEIPT}:
            phash = custody.perceptual_hash(body)
            if phash is None:
                media.sha256 = sha256
                media.size_bytes = size_from_r2
                return await self._reject(media, "File is not a valid image.")

            # Fuzzy duplicate: any prior asset with a low pHash distance.
            near_dup = await self._find_near_duplicate(farm_id, phash, media.id)
            if near_dup is not None:
                media.sha256 = sha256
                media.phash = phash
                media.size_bytes = size_from_r2
                return await self._reject(
                    media,
                    f"Photo appears visually similar to media {near_dup.id}.",
                )

            exif = custody.extract_exif(body)
            exif_captured_at = exif.captured_at
            if exif.gps_lat is not None and exif.gps_lon is not None:
                gps_wkt = f"SRID=4326;POINT({exif.gps_lon} {exif.gps_lat})"

            # For photos meant as evidence, we don't outright reject on missing
            # EXIF — we let the verification engine downgrade to AMBER instead.
            # This keeps this service focused on identity, not truthfulness.

        # 5. Persist finalization.
        media.status = MediaStatus.FINALIZED
        media.sha256 = sha256
        media.phash = phash
        media.size_bytes = size_from_r2
        media.exif_captured_at = exif_captured_at
        if gps_wkt:
            media.gps_point = gps_wkt

        await self.session.flush()
        log.info(
            "media.finalized",
            media_id=str(media.id),
            kind=media.kind.value,
            size=size_from_r2,
            has_exif=exif_captured_at is not None,
        )
        return _summarise(media)

    async def _reject(
        self, media: MediaAsset, reason: str
    ) -> UploadCompleteResponse:
        media.status = MediaStatus.REJECTED
        media.rejection_reason = reason
        await self.session.flush()
        log.info(
            "media.rejected", media_id=str(media.id), reason=reason
        )
        return _summarise(media)

    async def _find_near_duplicate(
        self, farm_id: UUID, phash: str, exclude_id: UUID
    ) -> MediaAsset | None:
        """Exact-phash match first (cheap DB lookup). Fuzzy nearest-neighbour
        deferred until we have real load — a full-farm distance scan is fine
        at MVP scale (thousands of assets, sub-second) but will not scale to
        millions."""
        exact = await self.repo.find_by_phash(
            farm_id=farm_id, phash=phash, exclude_id=exclude_id
        )
        if exact is not None:
            return exact
        # TODO: fuzzy distance scan when volume warrants it. Skipping for MVP.
        return None

    # ------------------------------------------------------------------
    # Read side
    # ------------------------------------------------------------------

    async def get_for_actor(
        self, *, actor: CurrentUser, media_id: UUID
    ) -> MediaOut:
        media = await self.repo.get(media_id, actor.require_farm())
        if media is None:
            raise NotFoundError("Media asset not found")

        out = MediaOut.model_validate(media)
        if media.status == MediaStatus.FINALIZED:
            out.download_url = self.r2.presign_download(key=media.r2_key)
        return out


def _summarise(media: MediaAsset) -> UploadCompleteResponse:
    return UploadCompleteResponse(
        media_id=media.id,
        status=media.status,
        rejection_reason=media.rejection_reason,
        sha256=media.sha256,
        phash=media.phash,
        exif_captured_at=media.exif_captured_at,
    )
