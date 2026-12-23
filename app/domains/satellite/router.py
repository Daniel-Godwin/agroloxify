from uuid import UUID

from fastapi import APIRouter

from app.core.db import SessionDep
from app.core.tenancy import CurrentUserDep
from app.domains.plots.service import PlotService
from app.domains.satellite.repository import SatelliteRepository
from app.domains.satellite.schemas import ObservationOut

router = APIRouter(prefix="/plots/{plot_id}/observations", tags=["satellite"])


@router.get("", response_model=list[ObservationOut])
async def list_observations(
    plot_id: UUID, session: SessionDep, user: CurrentUserDep
) -> list[ObservationOut]:
    """Satellite readings of one plot, oldest first."""
    farm_id = user.require_farm()
    await PlotService(session).get(plot_id=plot_id, farm_id=farm_id)  # 404 if not theirs
    rows = await SatelliteRepository(session).list_for_plot(plot_id=plot_id, farm_id=farm_id)
    return [ObservationOut.model_validate(r) for r in rows]
