from uuid import UUID

from fastapi import APIRouter, status

from app.core.db import SessionDep
from app.core.tenancy import CurrentUserDep
from app.domains.plots.schemas import PlotCreate, PlotOut, PlotUpdate, SplitRequest
from app.domains.plots.service import PlotService

router = APIRouter(prefix="/plots", tags=["plots"])


@router.post("", response_model=PlotOut, status_code=status.HTTP_201_CREATED)
async def create_plot(
    payload: PlotCreate,
    session: SessionDep,
    user: CurrentUserDep,
) -> PlotOut:
    user.require_role("owner", "manager")
    svc = PlotService(session)
    plot = await svc.create_plot(
        farm_id=user.require_farm(),
        name=payload.name,
        boundary_geojson=payload.boundary.model_dump(),
        crop=payload.crop,
        boundary_is_approximate=payload.boundary_is_approximate,
        part_of_id=payload.part_of_id,
    )
    return PlotOut.model_validate(plot)


@router.get("", response_model=list[PlotOut])
async def list_plots(session: SessionDep, user: CurrentUserDep) -> list[PlotOut]:
    svc = PlotService(session)
    plots = await svc.list_for_farm(farm_id=user.require_farm())
    return [PlotOut.model_validate(p) for p in plots]


@router.get("/{plot_id}", response_model=PlotOut)
async def get_plot(plot_id: UUID, session: SessionDep, user: CurrentUserDep) -> PlotOut:
    svc = PlotService(session)
    plot = await svc.get(plot_id=plot_id, farm_id=user.require_farm())
    return PlotOut.model_validate(plot)


@router.patch("/{plot_id}", response_model=PlotOut)
async def update_plot(
    plot_id: UUID, payload: PlotUpdate, session: SessionDep, user: CurrentUserDep
) -> PlotOut:
    user.require_role("owner", "manager")
    svc = PlotService(session)
    plot = await svc.update(plot_id=plot_id, farm_id=user.require_farm(), payload=payload)
    return PlotOut.model_validate(plot)


@router.post(
    "/{plot_id}/sections", response_model=list[PlotOut], status_code=status.HTTP_201_CREATED
)
async def split_plot(
    plot_id: UUID, payload: SplitRequest, session: SessionDep, user: CurrentUserDep
) -> list[PlotOut]:
    """Divide a plot into sections. The plot keeps its own readings."""
    user.require_role("owner", "manager")
    sections = await PlotService(session).split(
        plot_id=plot_id, farm_id=user.require_farm(), sections=payload.sections
    )
    return [PlotOut.model_validate(s) for s in sections]


@router.delete("/{plot_id}/sections", response_model=PlotOut)
async def remove_sections(
    plot_id: UUID, session: SessionDep, user: CurrentUserDep
) -> PlotOut:
    """Delete a plot's sections with their readings, and return the plot."""
    user.require_role("owner", "manager")
    plot = await PlotService(session).remove_sections(
        plot_id=plot_id, farm_id=user.require_farm()
    )
    return PlotOut.model_validate(plot)
