"""User & auth Pydantic schemas.

Naming discipline:
    * `*Create` — write-side DTOs accepted by POST endpoints
    * `*Update` — partial-update DTOs for PATCH endpoints
    * `*Out`    — response DTOs, never contain password_hash
    * `*Token*` — auth-flow DTOs
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ------------------ Registration (owner signup) ------------------

class OwnerRegister(BaseModel):
    """Public signup endpoint — creates an owner account with no farm yet."""

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=128)
    language: str = Field(default="en", max_length=8)


# ------------------ Provisioning (owner creates managers/workers) ------------------

class ProvisionedUserCreate(BaseModel):
    """An owner or manager creates a manager/worker account under their farm."""

    full_name: str = Field(min_length=1, max_length=200)
    role: Literal["manager", "worker"]
    # Workers typically identify by phone; managers usually have email
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=6, max_length=128)
    language: str = Field(default="en", max_length=8)
    whatsapp_opt_in: bool = False

    @model_validator(mode="after")
    def _at_least_one_identifier(self) -> ProvisionedUserCreate:
        if not self.email and not self.phone:
            raise ValueError("Either email or phone is required")
        return self

    @field_validator("phone")
    @classmethod
    def _normalise_phone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = "".join(ch for ch in v if ch.isdigit() or ch == "+")
        if not cleaned:
            raise ValueError("Phone must contain digits")
        return cleaned


# ------------------ Login ------------------

class LoginRequest(BaseModel):
    """Login accepts either email or phone as the identifier."""

    identifier: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class AccessTokenOnly(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


# ------------------ Email links ------------------

class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(max_length=4096)
    password: str = Field(min_length=10, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(max_length=4096)


class Done(BaseModel):
    ok: Literal[True] = True


# ------------------ Read-side ------------------

class UserOut(BaseModel):
    id: UUID
    farm_id: UUID | None
    email: str | None
    phone: str | None
    full_name: str
    role: str
    language: str
    whatsapp_opt_in: bool
    is_active: bool
    email_check_pending: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    language: str | None = Field(default=None, max_length=8)
    whatsapp_opt_in: bool | None = None
