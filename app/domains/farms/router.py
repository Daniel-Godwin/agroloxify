from __future__ import annotations

from fastapi import APIRouter, status

from app.core.db import SessionDep
from app.core.tenancy import CurrentUserDep
from app.domains.farms.schemas import FarmCreate, FarmOut, FarmUpdate
from app.domains.farms.service import FarmService

router = APIRouter(prefix="/farms", tags=["farms"])


@router.post("", response_model=FarmOut, status_code=status.HTTP_201_CREATED)
async def create_farm(
    payload: FarmCreate, session: SessionDep, user: CurrentUserDep
) -> FarmOut:
    """Owner creates their farm and is automatically bound to it.

    After this call, the caller should hit `/auth/reissue` to get a JWT
    that carries the new farm scope. Existing tokens still work but do not
    include the farm claim.
    """
    svc = FarmService(session)
    farm = await svc.create_farm_for_owner(actor=user, payload=payload)
    return FarmOut.model_validate(farm)


@router.get("/me", response_model=FarmOut)
async def get_my_farm(session: SessionDep, user: CurrentUserDep) -> FarmOut:
    svc = FarmService(session)
    farm = await svc.get_for_actor(actor=user)
    return FarmOut.model_validate(farm)


@router.patch("/me", response_model=FarmOut)
async def update_my_farm(
    payload: FarmUpdate, session: SessionDep, user: CurrentUserDep
) -> FarmOut:
    svc = FarmService(session)
    farm = await svc.update(actor=user, payload=payload)
    return FarmOut.model_validate(farm)
