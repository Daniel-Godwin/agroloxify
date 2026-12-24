"""Which radar drops count as a possible cut."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from app.domains.satellite.cuts import find_possible_cuts

START = datetime(2026, 1, 3, 17, 21, tzinfo=UTC)
ANGLE_OFFSET_DB = 1.5


def _passes(signal: list[float], *, around=lambda i: -15.0) -> list[SimpleNamespace]:
    """One pass every 6 days, alternating between two viewing angles. `signal` is
    the plot's VH above its surroundings."""
    return [
        SimpleNamespace(
            acquired_at=START + timedelta(days=6 * i, minutes=8 * (i % 2)),
            vh_db=around(i) + value + ANGLE_OFFSET_DB * (i % 2),
            around_vh_db=around(i),
        )
        for i, value in enumerate(signal)
    ]


def _day(i: int) -> date:
    return (START + timedelta(days=6 * i)).date()


def test_a_sudden_drop_is_found_once_between_the_right_passes() -> None:
    [cut] = find_possible_cuts(_passes([1.0] * 6 + [-2.0] * 8), area_ha=1.0)
    assert (cut.after, cut.before, cut.fall_db) == (_day(5), _day(6), 3.0)


def test_two_harvests_in_a_year_are_both_found() -> None:
    signal = [1.0] * 6 + [-2.0] * 6 + [1.0] * 8 + [-2.0] * 6
    cuts = find_possible_cuts(_passes(signal), area_ha=1.0)
    assert [c.before for c in cuts] == [_day(6), _day(20)]


def test_rain_that_moves_the_whole_area_is_not_a_cut() -> None:
    wet_then_dry = _passes([1.0] * 14, around=lambda i: -12.0 if i < 6 else -16.0)
    assert find_possible_cuts(wet_then_dry, area_ha=1.0) == []


def test_slow_drops_single_dips_and_scatter_are_not_cuts() -> None:
    slow = [1.0 - 0.3 * i for i in range(14)]
    dip = [1.0] * 6 + [-3.0] + [1.0] * 7
    scatter = [0.6 * (-1) ** (i // 2) for i in range(14)]
    for signal in (slow, dip, scatter):
        assert find_possible_cuts(_passes(signal), area_ha=1.0) == []


def test_a_new_drop_waits_for_enough_passes() -> None:
    signal = [1.0] * 6 + [-2.0] * 3
    assert find_possible_cuts(_passes(signal[:-1]), area_ha=1.0) == []
    assert len(find_possible_cuts(_passes(signal), area_ha=1.0)) == 1


def test_a_plot_too_small_for_radar_is_left_out() -> None:
    assert find_possible_cuts(_passes([1.0] * 6 + [-2.0] * 8), area_ha=0.3) == []
