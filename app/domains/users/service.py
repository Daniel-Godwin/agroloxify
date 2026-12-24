"""User service. Registration, login, and role-scoped provisioning.

Business rules enforced here:
    * Emails are stored lowercased. Lookups also lowercase.
    * Passwords are hashed with bcrypt before touching the DB.
    * Only owners can provision managers.
    * Owners and managers can provision workers.
    * Provisioned users inherit the current farm_id (no cross-tenant leaks).
    * Refresh tokens do not carry the farm scope; access tokens do.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.core.security import (
    create_access_token,
    create_email_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.core.tenancy import CurrentUser
from app.domains.users.models import User, UserRole
from app.domains.users.repository import UserRepository
from app.domains.users.schemas import (
    AccessTokenOnly,
    OwnerRegister,
    ProvisionedUserCreate,
    TokenPair,
    UserUpdate,
)
_RESET_TTL = timedelta(hours=1)
_VERIFY_TTL = timedelta(days=3)

# Checked when no user matches, so that a miss takes as long as a wrong password.
_NO_USER_HASH = hash_password("no such user")


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = UserRepository(session)

    # ---------- registration ----------

    async def register_owner(self, payload: OwnerRegister) -> User:
        """Public signup path. Creates an owner with farm_id NULL — the owner
        binds it to a farm as their next step via the /farms endpoint."""
        email = payload.email.lower()
        if await self.repo.get_by_email(email):
            raise ConflictError("An account with this email already exists")

        user = User(
            farm_id=None,
            email=email,
            phone=None,
            full_name=payload.full_name.strip(),
            role=UserRole.OWNER,
            password_hash=hash_password(payload.password),
            language=payload.language,
            whatsapp_opt_in=False,
            is_active=True,
        )
        try:
            return await self.repo.add(user)
        except IntegrityError as e:
            # Two sign-ups with the same email at once: both pass the check above.
            raise ConflictError("An account with this email already exists") from e

    # ---------- provisioning ----------

    async def provision_user(
        self, *, actor: CurrentUser, payload: ProvisionedUserCreate
    ) -> User:
        """Owner or manager creates a manager/worker under their farm."""
        farm_id = actor.require_farm()

        if payload.role == "manager":
            actor.require_role("owner")
        elif payload.role == "worker":
            actor.require_role("owner", "manager")
        else:
            raise ValidationError(f"Cannot provision role '{payload.role}' here")

        email = payload.email.lower() if payload.email else None
        phone = payload.phone
        if email and await self.repo.get_by_email(email):
            raise ConflictError("An account with this email already exists")
        if phone and await self.repo.get_by_phone(phone):
            raise ConflictError("An account with this phone already exists")

        user = User(
            farm_id=farm_id,
            email=email,
            phone=phone,
            full_name=payload.full_name.strip(),
            role=UserRole(payload.role),
            password_hash=hash_password(payload.password),
            language=payload.language,
            whatsapp_opt_in=payload.whatsapp_opt_in,
            is_active=True,
        )
        return await self.repo.add(user)

    # ---------- login ----------

    async def login(self, *, identifier: str, password: str) -> TokenPair:
        user = await self.repo.get_by_identifier(identifier)
        # Same message and same work whichever check fails, so neither the reply
        # nor its timing shows which identifiers exist.
        matches = verify_password(password, user.password_hash if user else _NO_USER_HASH)
        if user is None or not user.is_active or not matches:
            raise AuthenticationError("Invalid credentials")

        return self._token_pair(user)

    async def refresh(self, *, refresh_token: str) -> AccessTokenOnly:
        payload = decode_token(refresh_token)
        if payload.get("typ") != "refresh":
            raise AuthenticationError("Not a refresh token")
        return await self.reissue_access_token(
            user_id=UUID(payload["sub"]), token_version=payload.get("ver", 0)
        )

    async def reissue_access_token(
        self, *, user_id: UUID, token_version: int
    ) -> AccessTokenOnly:
        """Issue a fresh access token for the current user, reflecting any
        changes to farm binding, role, or active status. Callers use this after
        creating a farm so the new farm_id claim shows up without a full
        logout/login cycle. Refused for tokens from before the user's sign-ins
        were ended."""
        user = await self.repo.get(user_id)
        if user is None or not user.is_active or user.token_version != token_version:
            raise AuthenticationError("Sign in again")
        return AccessTokenOnly(access_token=self._access_token(user))

    def _token_pair(self, user: User) -> TokenPair:
        return TokenPair(
            access_token=self._access_token(user),
            refresh_token=create_refresh_token(
                user_id=user.id, token_version=user.token_version
            ),
        )

    @staticmethod
    def _access_token(user: User) -> str:
        return create_access_token(
            user_id=user.id,
            farm_id=user.farm_id,
            role=str(user.role),
            token_version=user.token_version,
        )

    # ---------- email links ----------

    async def password_reset_token(self, *, email: str) -> str | None:
        """None when no active account has this address."""
        user = await self.repo.get_by_email(email)
        if user is None or not user.is_active or user.email is None:
            return None
        return create_email_token(
            user_id=user.id,
            email=user.email,
            purpose="reset_password",
            token_version=user.token_version,
            ttl=_RESET_TTL,
        )

    async def reset_password(self, *, token: str, password: str) -> tuple[User, TokenPair]:
        """Set a new password and end all earlier sign-ins. Raising the token
        version also makes the link itself work only once."""
        user = await self._user_from_link(token, "reset_password")
        user.password_hash = hash_password(password)
        user.token_version += 1
        # Opening the link proves the address is theirs.
        user.email_verified_at = user.email_verified_at or datetime.now(UTC)
        await self.session.flush()
        return user, self._token_pair(user)

    @staticmethod
    def email_check_token(user: User) -> str:
        return create_email_token(
            user_id=user.id,
            email=user.email or "",
            purpose="verify_email",
            token_version=user.token_version,
            ttl=_VERIFY_TTL,
        )

    async def verify_email(self, *, token: str) -> None:
        user = await self._user_from_link(token, "verify_email")
        user.email_verified_at = user.email_verified_at or datetime.now(UTC)
        await self.session.flush()

    async def _user_from_link(self, token: str, purpose: str) -> User:
        problem = ValidationError("This link has expired or was already used.")
        try:
            payload = decode_token(token)
        except AuthenticationError as e:
            raise problem from e
        if payload.get("typ") != purpose:
            raise problem
        # Locked, so two requests with one link cannot both pass.
        user = await self.repo.get_for_update(UUID(payload["sub"]))
        if (
            user is None
            or not user.is_active
            or user.token_version != payload["ver"]
            or user.email != payload["email"]
        ):
            raise problem
        return user

    # ---------- read / update ----------

    async def get_self(self, user_id: UUID) -> User:
        user = await self.repo.get(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user

    async def list_farm_users(
        self, *, actor: CurrentUser, role: UserRole | None = None
    ) -> list[User]:
        actor.require_role("owner", "manager")
        return await self.repo.list_by_farm(farm_id=actor.require_farm(), role=role)

    async def update_self(self, *, user_id: UUID, payload: UserUpdate) -> User:
        user = await self.get_self(user_id)
        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()
        if payload.language is not None:
            user.language = payload.language
        if payload.whatsapp_opt_in is not None:
            user.whatsapp_opt_in = payload.whatsapp_opt_in
        await self.session.flush()
        return user

    async def deactivate(self, *, actor: CurrentUser, target_user_id: UUID) -> None:
        """Owner-only. Deactivates (does not delete) a user on the same farm."""
        actor.require_role("owner")
        target = await self.repo.get(target_user_id)
        if target is None or target.farm_id != actor.require_farm():
            raise NotFoundError("User not found on this farm")
        if target.role == UserRole.OWNER:
            raise AuthorizationError("Cannot deactivate an owner")
        target.is_active = False
        await self.session.flush()
