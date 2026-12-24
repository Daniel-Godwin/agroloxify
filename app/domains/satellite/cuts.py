"""Spot a possible cut (harvest or clearing) in a plot's radar passes.

Standing plants scatter radar back in the VH channel. When they are cut, VH drops
within days, while the land around the plot stays as it was. So the signal used
here is VH of the plot minus VH of its surroundings.

The limits below come from one rice field in 2026: its two sections fell
by 2.4 and 3.0 dB, one of them at the same time as its greenness, and nothing
else in ten months passed 1.8 dB. Neither cut was confirmed by someone on the
ground, and flooding or ploughing can look the same. Treat a result as "possible".
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Protocol

MIN_FALL_DB = 2.0
MIN_FALL_PER_PASS_DB = 1.2
# Radar is grainy. A smaller plot has too few pixels to average that out.
MIN_AREA_HA = 0.5
# Passes on each side of the drop that have to agree.
MIN_PASSES = 3
PASSES_PER_ANGLE = 2
WINDOW = timedelta(days=40)
# A drop between passes further apart than this can't be called sudden.
MAX_GAP = timedelta(days=20)
# The passes around one drop all show part of it. Report the steepest only.
SAME_CUT = timedelta(days=30)
# One viewing angle passes over at the same time of day, to within seconds.
SAME_ANGLE_MINUTES = 4


class Pass(Protocol):
    acquired_at: datetime
    vh_db: float
    around_vh_db: float


@dataclass(frozen=True)
class PossibleCut:
    """It happened after the pass on `after` and before the one on `before`."""

    after: date
    before: date
    fall_db: float


def _angles(passes: Sequence[Pass]) -> list[int]:
    """Number the viewing angle of each pass, told apart by time of day."""
    known: list[int] = []
    numbers = []
    for p in passes:
        minute = p.acquired_at.hour * 60 + p.acquired_at.minute
        match = next((i for i, m in enumerate(known) if abs(m - minute) <= SAME_ANGLE_MINUTES), None)
        if match is None:
            known.append(minute)
            match = len(known) - 1
        numbers.append(match)
    return numbers


def _fall_at(k: int, passes: Sequence[Pass], angles: list[int]) -> float | None:
    """Average fall between the passes before number `k` and those from it on.

    Each viewing angle is only compared with itself. None if there are too few
    passes, or if any pass afterwards is not clearly lower.
    """
    last_before, first_after = passes[k - 1].acquired_at, passes[k].acquired_at
    signal = [p.vh_db - p.around_vh_db for p in passes]
    total = weights = 0.0
    used_before = used_after = 0
    for angle in set(angles):
        before = [
            signal[i] for i in range(k)
            if angles[i] == angle and first_after - passes[i].acquired_at <= WINDOW
        ][-PASSES_PER_ANGLE:]
        after = [
            signal[i] for i in range(k, len(passes))
            if angles[i] == angle and passes[i].acquired_at - last_before <= WINDOW
        ][:PASSES_PER_ANGLE]
        if not before or not after:
            continue
        level = sum(before) / len(before)
        if level - max(after) < MIN_FALL_PER_PASS_DB:
            return None
        fall = level - sum(after) / len(after)
        weight = min(len(before), len(after))
        total += weight * fall
        weights += weight
        used_before += len(before)
        used_after += len(after)
    if min(used_before, used_after) < MIN_PASSES:
        return None
    return total / weights


def find_possible_cuts(passes: Sequence[Pass], *, area_ha: float) -> list[PossibleCut]:
    """Possible cuts, oldest first. A new one shows up once a few passes agree,
    which takes one to three weeks."""
    if area_ha < MIN_AREA_HA:
        return []
    passes = sorted(passes, key=lambda p: p.acquired_at)
    angles = _angles(passes)
    found: list[tuple[float, datetime, datetime]] = []
    for k in range(1, len(passes)):
        after, before = passes[k - 1].acquired_at, passes[k].acquired_at
        if before - after > MAX_GAP:
            continue
        fall = _fall_at(k, passes, angles)
        if fall is not None and fall >= MIN_FALL_DB:
            found.append((fall, after, before))

    kept: list[tuple[float, datetime, datetime]] = []
    for candidate in sorted(found, reverse=True):
        if all(abs(candidate[1] - other[1]) > SAME_CUT for other in kept):
            kept.append(candidate)
    return [
        PossibleCut(after=after.date(), before=before.date(), fall_db=round(fall, 1))
        for fall, after, before in sorted(kept, key=lambda c: c[1])
    ]
