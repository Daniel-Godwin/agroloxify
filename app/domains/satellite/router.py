from uuid import UUID

from fastapi import APIRouter

from app.core.db import SessionDep
from app.core.tenancy import CurrentUserDep
from app.domains.plots.service import PlotService
from app.domains.satellite.cuts import find_possible_cuts
from app.domains.satellite.models import measured_on_earlier_outline
from app.domains.satellite.repository import SatelliteRepository
from app.domains.satellite.schemas import ObservationOut, PossibleCutOut

router = APIRouter(prefix="/plots/{plot_id}", tags=["satellite"])


@router.get("/observations", response_model=list[ObservationOut])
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


@router.get("/possible-cuts", response_model=list[PossibleCutOut])
async def list_possible_cuts(
    plot_id: UUID, session: SessionDep, user: CurrentUserDep
) -> list[PossibleCutOut]:
    """Sudden radar drops that may be a harvest, oldest first. Not confirmed."""
    farm_id = user.require_farm()
    plot = await PlotService(session).get(plot_id=plot_id, farm_id=farm_id)
    rows = await SatelliteRepository(session).list_radar_passes(plot_id=plot_id, farm_id=farm_id)
    current = [r for r in rows if not measured_on_earlier_outline(r, plot)]
    return [
        PossibleCutOut.model_validate(cut)
        for cut in find_possible_cuts(current, area_ha=plot.area_ha)
    ]
