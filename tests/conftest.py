"""Shared pytest fixtures and light stubs.

The verification engine test is a pure-logic unit test — importing
`app.domains.verification.models` normally pulls SQLAlchemy + GeoAlchemy2.
For unit tests we stub the enum so the test can run without the DB stack.

Integration tests (in tests/integration/) do NOT use this stub.
"""

import sys
import types
from enum import StrEnum


def _install_verification_models_stub() -> None:
    if "app.domains.verification.models" in sys.modules:
        return
    mod = types.ModuleType("app.domains.verification.models")

    class VerificationStatus(StrEnum):
        GREEN = "green"
        AMBER = "amber"
        RED = "red"

    class VerificationSubjectType(StrEnum):
        ACTIVITY = "activity"
        EXPENSE = "expense"
        HARVEST = "harvest"

    mod.VerificationStatus = VerificationStatus
    mod.VerificationSubjectType = VerificationSubjectType
    sys.modules["app.domains.verification.models"] = mod


_install_verification_models_stub()
