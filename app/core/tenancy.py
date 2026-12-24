"""Tenancy enforcement.

Every request that touches farm data carries a resolved `CurrentUser` with the
farm the user is scoped to. Repositories accept `farm_id` as an explicit argument
and filter by it in every query. There is no ambient tenant context — passing
farm_id explicitly makes it impossible to forget.
"""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import decode_token


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    farm_id: UUID | None
    role: str  # "owner" | "manager" | "worker"
    token_version: int = 0

    def require_farm(self) -> UUID:
        if self.farm_id is None:
            raise AuthorizationError("User is not scoped to a farm")
        return self.farm_id

    def require_role(self, *allowed: str) -> None:
        if self.role not in allowed:
            raise AuthorizationError(f"Role '{self.role}' not permitted")

_bearer_scheme = HTTPBearer(auto_error=False)

async def resolve_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ] = None,
) -> CurrentUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing bearer token")
    payload = decode_token(credentials.credentials)
    if payload.get("typ") != "access":
        raise AuthenticationError("Not an access token")
    return CurrentUser(
        id=UUID(payload["sub"]),
        farm_id=UUID(payload["farm_id"]) if payload.get("farm_id") else None,
        role=payload["role"],
        token_version=payload.get("ver", 0),
    )


CurrentUserDep = Annotated[CurrentUser, Depends(resolve_current_user)]
