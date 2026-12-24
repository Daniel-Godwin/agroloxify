from uuid import UUID

from fastapi import APIRouter

from app.core.db import SessionDep
from app.core.tenancy import CurrentUserDep
from app.domains.plots.service import PlotService
from app.domains.satellite.models import measured_on_earlier_outline
from app.domains.satellite.repository import SatelliteRepository
from app.domains.satellite.schemas import ObservationOut

router = APIRouter(prefix="/plots/{plot_id}/observations", tags=["satellite"])


@router.get("", response_model=list[ObservationOut])
async def list_observations(
    plot_id: UUID, session: SessionDep, user: CurrentUserDep
) -> list[ObservationOut]:
    """Satellite readings of one plot, oldest first."""
    farm_id = user.require_farm()
    # 404 if the plot is not theirs
    plot = await PlotService(session).get(plot_id=plot_id, farm_id=farm_id)
    rows = await SatelliteRepository(session).list_for_plot(plot_id=plot_id, farm_id=farm_id)
    return [
        ObservationOut.model_validate(r).model_copy(
            update={"on_earlier_outline": measured_on_earlier_outline(r, plot)}
        )
        for r in rows
    ]
