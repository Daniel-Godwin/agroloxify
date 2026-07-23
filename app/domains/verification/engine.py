"""Rule-based verification engine.

Each rule inspects a Claim (a fact reported by a human) and the evidence
available (activity logs, media assets, satellite observations, expenses). It
returns a `RuleOutcome` marking pass / fail / inconclusive with a short
machine-readable reason and a human-readable message.

The engine collects outcomes and reduces them to a single VerificationStatus:
    - any FAIL          -> RED
    - any INCONCLUSIVE  -> AMBER
    - all PASS          -> GREEN

New rules are added by writing a subclass of `Rule` and registering it in
`RULES_FOR`. This is deliberately simple — a declarative registry, not a DSL.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from app.domains.verification.models import VerificationStatus


class RuleResult(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"


@dataclass(frozen=True)
class RuleOutcome:
    rule: str
    result: RuleResult
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ClaimContext:
    """Everything a rule needs to evaluate a claim. Assembled by the service
    layer before the engine runs, so rules stay pure and testable."""

    claim_kind: str  # e.g. "planting", "weeding", "expense"
    claim_date: date
    plot_id: UUID
    claimed_by: UUID

    # Attestation evidence
    activity_present: bool = False
    geofence_ok: bool | None = None  # None = no check-in to verify against
    checkin_duration_min: float | None = None

    # Media evidence
    media_count: int = 0
    media_is_camera_captured: bool | None = None
    media_phash_duplicates: int = 0

    # Satellite evidence
    ndvi_before: float | None = None
    ndvi_after: float | None = None
    ndvi_change: float | None = None
    cloud_blocked: bool = False

    # Financial evidence
    expense_amount: float | None = None
    expense_expected_range: tuple[float, float] | None = None
    receipt_media_present: bool = False


class Rule(Protocol):
    name: str

    def applies(self, ctx: ClaimContext) -> bool: ...

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome: ...


# ------------------ Rules ------------------

class GeofenceRule:
    name = "geofence_ok"

    def applies(self, ctx: ClaimContext) -> bool:
        return ctx.claim_kind in {"planting", "weeding", "spraying", "fertilizing", "harvest"}

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome:
        if not ctx.activity_present:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                "No worker check-in recorded for this claim.",
            )
        if ctx.geofence_ok is False:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                "Check-in location was outside the plot boundary.",
            )
        if ctx.geofence_ok is None:
            return RuleOutcome(
                self.name,
                RuleResult.INCONCLUSIVE,
                "Check-in present but geofence could not be verified.",
            )
        return RuleOutcome(self.name, RuleResult.PASS, "Worker checked in inside plot.")


class CheckinDurationRule:
    name = "checkin_duration_reasonable"

    _MIN_MINUTES = 5.0  # avoid ghost check-ins

    def applies(self, ctx: ClaimContext) -> bool:
        return ctx.activity_present

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome:
        if ctx.checkin_duration_min is None:
            return RuleOutcome(
                self.name, RuleResult.INCONCLUSIVE, "No check-out recorded."
            )
        if ctx.checkin_duration_min < self._MIN_MINUTES:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                f"Check-in duration was only {ctx.checkin_duration_min:.1f} minutes.",
                details={"minutes": ctx.checkin_duration_min},
            )
        return RuleOutcome(
            self.name,
            RuleResult.PASS,
            f"Check-in duration {ctx.checkin_duration_min:.0f} minutes.",
        )


class MediaEvidenceRule:
    name = "media_present_and_original"

    def applies(self, ctx: ClaimContext) -> bool:
        return ctx.claim_kind in {"planting", "weeding", "spraying", "harvest", "expense"}

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome:
        if ctx.media_count == 0:
            return RuleOutcome(self.name, RuleResult.FAIL, "No photos submitted.")
        if ctx.media_is_camera_captured is False:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                "Photo appears to be gallery-uploaded, not camera-captured.",
            )
        if ctx.media_phash_duplicates > 0:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                f"{ctx.media_phash_duplicates} submitted photo(s) match earlier uploads.",
                details={"duplicates": ctx.media_phash_duplicates},
            )
        return RuleOutcome(
            self.name, RuleResult.PASS, f"{ctx.media_count} original photo(s) attached."
        )


class SatelliteConsistencyRule:
    """Cross-check the claim against NDVI change over the surrounding window."""

    name = "satellite_consistent"

    # Sign of expected NDVI change per claim kind, over ~1–3 weeks
    _EXPECTED_SIGN: dict[str, str] = {
        "planting": "rise_later",       # bare→green within 3 weeks
        "land_prep": "drop_now",        # green→bare immediately
        "harvest": "drop_now",          # green→bare/stubble immediately
        "weeding": "flat_or_slight_rise",
        "fertilizing": "rise_within_2w",
        "spraying": "flat",
    }

    def applies(self, ctx: ClaimContext) -> bool:
        return ctx.claim_kind in self._EXPECTED_SIGN

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome:
        if ctx.cloud_blocked:
            return RuleOutcome(
                self.name,
                RuleResult.INCONCLUSIVE,
                "Cloud cover blocked optical satellite verification.",
            )
        if ctx.ndvi_change is None:
            return RuleOutcome(
                self.name,
                RuleResult.INCONCLUSIVE,
                "Not enough satellite observations yet to verify.",
            )

        change = ctx.ndvi_change
        expected = self._EXPECTED_SIGN[ctx.claim_kind]

        if expected == "drop_now" and change > -0.05:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                f"Expected vegetation drop but NDVI change is {change:+.2f}.",
                details={"ndvi_change": change},
            )
        if expected == "rise_later" and ctx.ndvi_after is not None and ctx.ndvi_after < 0.2:
            # 3+ weeks after planting we should see germination
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                f"NDVI has not risen since claimed planting date (now {ctx.ndvi_after:.2f}).",
                details={"ndvi_after": ctx.ndvi_after},
            )
        return RuleOutcome(
            self.name,
            RuleResult.PASS,
            f"Satellite signal consistent with claim (NDVI change {change:+.2f}).",
        )


class ExpensePriceSanityRule:
    name = "expense_within_price_index"

    def applies(self, ctx: ClaimContext) -> bool:
        return ctx.claim_kind == "expense"

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome:
        if ctx.expense_amount is None or ctx.expense_expected_range is None:
            return RuleOutcome(
                self.name, RuleResult.INCONCLUSIVE, "No price index reference available."
            )
        lo, hi = ctx.expense_expected_range
        if ctx.expense_amount > hi * 1.25:
            return RuleOutcome(
                self.name,
                RuleResult.FAIL,
                f"Amount ₦{ctx.expense_amount:,.0f} exceeds regional range ₦{lo:,.0f}–₦{hi:,.0f}.",
                details={"amount": ctx.expense_amount, "range": [lo, hi]},
            )
        if ctx.expense_amount < lo * 0.6:
            return RuleOutcome(
                self.name,
                RuleResult.INCONCLUSIVE,
                f"Amount ₦{ctx.expense_amount:,.0f} is well below the regional range; verify supplier.",
            )
        return RuleOutcome(self.name, RuleResult.PASS, "Amount is within regional price range.")


class ReceiptPresenceRule:
    name = "expense_has_receipt"

    def applies(self, ctx: ClaimContext) -> bool:
        return ctx.claim_kind == "expense"

    def evaluate(self, ctx: ClaimContext) -> RuleOutcome:
        if not ctx.receipt_media_present:
            return RuleOutcome(self.name, RuleResult.FAIL, "No receipt photo attached.")
        return RuleOutcome(self.name, RuleResult.PASS, "Receipt attached.")


# The registry — order is documentary, not functional
ALL_RULES: list[Rule] = [
    GeofenceRule(),
    CheckinDurationRule(),
    MediaEvidenceRule(),
    SatelliteConsistencyRule(),
    ExpensePriceSanityRule(),
    ReceiptPresenceRule(),
]


# ------------------ Engine ------------------

@dataclass
class EngineResult:
    status: VerificationStatus
    outcomes: list[RuleOutcome]
    summary: str

    def as_reasons_json(self) -> list[dict]:
        return [
            {
                "rule": o.rule,
                "result": o.result.value,
                "message": o.message,
                "details": o.details,
            }
            for o in self.outcomes
        ]


def run_verification(ctx: ClaimContext) -> EngineResult:
    outcomes = [r.evaluate(ctx) for r in ALL_RULES if r.applies(ctx)]

    has_fail = any(o.result == RuleResult.FAIL for o in outcomes)
    has_inconclusive = any(o.result == RuleResult.INCONCLUSIVE for o in outcomes)

    if has_fail:
        status = VerificationStatus.RED
        summary = "One or more evidence pillars contradict this claim."
    elif has_inconclusive:
        status = VerificationStatus.AMBER
        summary = "Evidence is partial. Reassessing as new observations arrive."
    else:
        status = VerificationStatus.GREEN
        summary = "All applicable evidence pillars align."

    return EngineResult(status=status, outcomes=outcomes, summary=summary)


__all__ = [
    "ClaimContext",
    "EngineResult",
    "Rule",
    "RuleOutcome",
    "RuleResult",
    "run_verification",
]
