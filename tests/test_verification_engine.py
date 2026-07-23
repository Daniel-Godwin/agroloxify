"""Unit tests for the rule-based verification engine.

These tests exercise the pure-logic engine — no DB, no I/O. They lock in the
expected pillar-fusion behaviour so future rule changes don't silently break it.
"""

from datetime import date
from uuid import uuid4

import pytest

from app.domains.verification.engine import ClaimContext, RuleResult, run_verification
from app.domains.verification.models import VerificationStatus


def _base(kind: str = "planting") -> ClaimContext:
    return ClaimContext(
        claim_kind=kind,
        claim_date=date(2026, 10, 15),
        plot_id=uuid4(),
        claimed_by=uuid4(),
    )


def test_honest_planting_is_green() -> None:
    ctx = _base("planting")
    ctx.activity_present = True
    ctx.geofence_ok = True
    ctx.checkin_duration_min = 180
    ctx.media_count = 3
    ctx.media_is_camera_captured = True
    ctx.ndvi_before = 0.10
    ctx.ndvi_after = 0.45
    ctx.ndvi_change = 0.35

    result = run_verification(ctx)
    assert result.status == VerificationStatus.GREEN
    assert all(o.result == RuleResult.PASS for o in result.outcomes)


def test_phantom_planting_is_red_with_multiple_failures() -> None:
    ctx = _base("planting")
    ctx.activity_present = False
    ctx.ndvi_after = 0.10
    ctx.ndvi_change = 0.01

    result = run_verification(ctx)
    assert result.status == VerificationStatus.RED
    fails = [o for o in result.outcomes if o.result == RuleResult.FAIL]
    assert len(fails) >= 2, "phantom planting should fail multiple independent pillars"


def test_cloud_blocked_is_amber_not_red() -> None:
    ctx = _base("planting")
    ctx.activity_present = True
    ctx.geofence_ok = True
    ctx.checkin_duration_min = 120
    ctx.media_count = 2
    ctx.media_is_camera_captured = True
    ctx.cloud_blocked = True

    result = run_verification(ctx)
    assert result.status == VerificationStatus.AMBER


def test_duplicate_receipt_photo_flags_red() -> None:
    ctx = _base("expense")
    ctx.media_count = 1
    ctx.media_is_camera_captured = True
    ctx.media_phash_duplicates = 1
    ctx.expense_amount = 45_000.0
    ctx.expense_expected_range = (35_000.0, 55_000.0)
    ctx.receipt_media_present = True

    result = run_verification(ctx)
    assert result.status == VerificationStatus.RED


def test_inflated_expense_over_price_index_is_red() -> None:
    ctx = _base("expense")
    ctx.media_count = 1
    ctx.media_is_camera_captured = True
    ctx.expense_amount = 120_000.0
    ctx.expense_expected_range = (35_000.0, 55_000.0)
    ctx.receipt_media_present = True

    result = run_verification(ctx)
    assert result.status == VerificationStatus.RED


def test_gallery_upload_is_red_even_if_everything_else_ok() -> None:
    ctx = _base("planting")
    ctx.activity_present = True
    ctx.geofence_ok = True
    ctx.checkin_duration_min = 120
    ctx.media_count = 3
    ctx.media_is_camera_captured = False  # <-- the trigger
    ctx.ndvi_change = 0.30

    result = run_verification(ctx)
    assert result.status == VerificationStatus.RED


@pytest.mark.parametrize(
    "duration,expected_result",
    [(0.5, RuleResult.FAIL), (3.0, RuleResult.FAIL), (30.0, RuleResult.PASS)],
)
def test_checkin_duration_threshold(duration: float, expected_result: RuleResult) -> None:
    ctx = _base("weeding")
    ctx.activity_present = True
    ctx.geofence_ok = True
    ctx.checkin_duration_min = duration
    ctx.media_count = 1
    ctx.media_is_camera_captured = True
    result = run_verification(ctx)
    duration_rule = next(o for o in result.outcomes if o.rule == "checkin_duration_reasonable")
    assert duration_rule.result == expected_result
