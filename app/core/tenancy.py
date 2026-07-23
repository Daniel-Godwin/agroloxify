"""Tenancy enforcement.

Every request that touches farm data carries a resolved `CurrentUser` with the
farm the user is scoped to. Repositories accept `farm_id` as an explicit argument
and filter by it in every query. There is no ambient tenant context — passing
farm_id explicitly makes it impossible to forget.
"""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_token


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    farm_id: UUID | None
    role: str  # "owner" | "manager" | "worker"

    def require_farm(self) -> UUID:
        if self.farm_id is None:
            raise AuthorizationError("User is not scoped to a farm")
        return self.farm_id

    def require_role(self, *allowed: str) -> None:
        if self.role not in allowed:
            raise AuthorizationError(f"Role '{self.role}' not permitted")


async def resolve_current_user(
    authorization: Annotated[str | None, Header()] = None,
) -> CurrentUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationError("Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_token(token)
    if payload.get("typ") != "access":
        raise AuthenticationError("Not an access token")
    return CurrentUser(
        id=UUID(payload["sub"]),
        farm_id=UUID(payload["farm_id"]) if payload.get("farm_id") else None,
        role=payload["role"],
    )


CurrentUserDep = Annotated[CurrentUser, Depends(resolve_current_user)]
