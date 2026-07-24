from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from app.core.db import SessionDep
from app.core.tenancy import CurrentUserDep
from app.domains.media.schemas import (
    MediaOut,
    UploadCompleteResponse,
    UploadIntent,
    UploadIntentResponse,
)
from app.domains.media.service import MediaService

router = APIRouter(prefix="/media", tags=["media"])


@router.post(
    "/upload-intent",
    response_model=UploadIntentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_upload_intent(
    payload: UploadIntent, session: SessionDep, user: CurrentUserDep
) -> UploadIntentResponse:
    """Reserve an upload slot and return a presigned PUT URL.

    Client uploads bytes directly to R2 using the returned `upload_url` (HTTP
    PUT with the same content-type), then calls `/media/{id}/finalize`.
    """
    svc = MediaService(session)
    return await svc.create_upload_intent(actor=user, payload=payload)


@router.post("/{media_id}/finalize", response_model=UploadCompleteResponse)
async def finalize_upload(
    media_id: UUID, session: SessionDep, user: CurrentUserDep
) -> UploadCompleteResponse:
    """Confirm the upload landed in R2 and run the trust pipeline.

    Downloads the object, computes sha256/phash, extracts EXIF, checks for
    duplicates. Returns the final status: FINALIZED or REJECTED (with reason).
    """
    svc = MediaService(session)
    return await svc.finalize_upload(actor=user, media_id=media_id)


@router.get("/{media_id}", response_model=MediaOut)
async def get_media(
    media_id: UUID, session: SessionDep, user: CurrentUserDep
) -> MediaOut:
    """Return the asset with a presigned download URL if finalized."""
    svc = MediaService(session)
    return await svc.get_for_actor(actor=user, media_id=media_id)
