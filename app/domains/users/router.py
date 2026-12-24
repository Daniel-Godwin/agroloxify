"""Users & auth HTTP surface.

Two routers exported from this module:
    * `auth_router` — public paths under /auth (register, login, refresh)
    * `router`      — authenticated paths under /users (me, list, provision)

Routers are thin. All logic is in UserService.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request, status

from app.core import rate_limit
from app.core.db import SessionDep
from app.core.email import email_enabled, send_link_email, web_link
from app.core.exceptions import UnavailableError
from app.core.tenancy import CurrentUserDep
from app.domains.users.models import User, UserRole
from app.domains.users.schemas import (
    AccessTokenOnly,
    Done,
    ForgotPasswordRequest,
    LoginRequest,
    OwnerRegister,
    ProvisionedUserCreate,
    RefreshRequest,
    ResetPasswordRequest,
    TokenPair,
    UserOut,
    UserUpdate,
    VerifyEmailRequest,
)
from app.domains.users.service import UserService

# ---------- /auth ----------

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post(
    "/register", response_model=UserOut, status_code=status.HTTP_201_CREATED
)
async def register_owner(
    payload: OwnerRegister,
    request: Request,
    background: BackgroundTasks,
    session: SessionDep,
) -> UserOut:
    await rate_limit.hit_address(
        "register", request, limit=5, window=timedelta(hours=1)
    )
    svc = UserService(session)
    user = await svc.register_owner(payload)
    if email_enabled():
        _send_email_check(background, user)
    return UserOut.model_validate(user)


@auth_router.post("/login", response_model=TokenPair)
async def login(
    payload: LoginRequest, request: Request, session: SessionDep
) -> TokenPair:
    # Per address against trying many accounts, per account against guessing one
    # password from many addresses. Ten wrong tries only pause the account.
    window = timedelta(minutes=15)
    account = payload.identifier.strip().lower()
    await rate_limit.hit_address("login", request, limit=30, window=window)
    await rate_limit.hit("login-account", account, limit=10, window=window)

    svc = UserService(session)
    tokens = await svc.login(identifier=payload.identifier, password=payload.password)
    await rate_limit.clear("login-account", account)
    return tokens


@auth_router.post("/refresh", response_model=AccessTokenOnly)
async def refresh(payload: RefreshRequest, session: SessionDep) -> AccessTokenOnly:
    svc = UserService(session)
    return await svc.refresh(refresh_token=payload.refresh_token)


@auth_router.post("/reissue", response_model=AccessTokenOnly)
async def reissue(session: SessionDep, user: CurrentUserDep) -> AccessTokenOnly:
    """Reissue an access token reflecting the caller's current farm binding.

    Called immediately after `POST /farms` so the new farm_id claim takes
    effect without requiring the client to re-login.
    """
    svc = UserService(session)
    return await svc.reissue_access_token(
        user_id=user.id, token_version=user.token_version
    )


# The emails leave out the user's name: anyone can sign up with any address and
# any name, and could otherwise use us to send their own text to strangers.


def _send_email_check(background: BackgroundTasks, user: User) -> None:
    background.add_task(
        send_link_email,
        to=user.email or "",
        subject="Confirm your email for Agroloxify",
        intro="Please confirm that this is your email address.",
        button="Confirm my email",
        link=web_link("/verify-email", UserService.email_check_token(user)),
        outro="The link works for 3 days. If you did not sign up, ignore this email.",
    )


@auth_router.post("/forgot-password", response_model=Done, status_code=202)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    background: BackgroundTasks,
    session: SessionDep,
) -> Done:
    """Answers the same whether or not the account exists."""
    if not email_enabled():
        raise UnavailableError("Password reset by email is not set up yet.")
    email = payload.email.lower()
    window = timedelta(hours=1)
    await rate_limit.hit_address("forgot", request, limit=10, window=window)
    await rate_limit.hit("forgot-account", email, limit=3, window=window)

    token = await UserService(session).password_reset_token(email=email)
    if token:
        background.add_task(
            send_link_email,
            to=email,
            subject="Reset your Agroloxify password",
            intro="Someone asked to reset the password for your account.",
            button="Choose a new password",
            link=web_link("/reset-password", token),
            outro=(
                "The link works once, for 1 hour. If you did not ask for this, "
                "ignore this email and your password stays the same."
            ),
        )
    return Done()


@auth_router.post("/reset-password", response_model=TokenPair)
async def reset_password(
    payload: ResetPasswordRequest, session: SessionDep
) -> TokenPair:
    svc = UserService(session)
    user, tokens = await svc.reset_password(
        token=payload.token, password=payload.password
    )
    # Someone who guessed too often must be able to use the new password now.
    await rate_limit.clear("login-account", user.email or "")
    return tokens


@auth_router.post("/verify-email", response_model=Done)
async def verify_email(payload: VerifyEmailRequest, session: SessionDep) -> Done:
    await UserService(session).verify_email(token=payload.token)
    return Done()


@auth_router.post("/resend-verification", response_model=Done, status_code=202)
async def resend_verification(
    background: BackgroundTasks, session: SessionDep, user: CurrentUserDep
) -> Done:
    me = await UserService(session).get_self(user.id)
    if me.email_check_pending:
        await rate_limit.hit(
            "resend-verification", str(me.id), limit=3, window=timedelta(hours=1)
        )
        _send_email_check(background, me)
    return Done()


# ---------- /users ----------

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserOut)
async def me(session: SessionDep, user: CurrentUserDep) -> UserOut:
    svc = UserService(session)
    return UserOut.model_validate(await svc.get_self(user.id))


@router.patch("/me", response_model=UserOut)
async def update_me(
    payload: UserUpdate, session: SessionDep, user: CurrentUserDep
) -> UserOut:
    svc = UserService(session)
    return UserOut.model_validate(
        await svc.update_self(user_id=user.id, payload=payload)
    )


@router.get("", response_model=list[UserOut])
async def list_farm_users(
    session: SessionDep,
    user: CurrentUserDep,
    role: UserRole | None = Query(default=None),
) -> list[UserOut]:
    svc = UserService(session)
    users = await svc.list_farm_users(actor=user, role=role)
    return [UserOut.model_validate(u) for u in users]


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def provision_user(
    payload: ProvisionedUserCreate, session: SessionDep, user: CurrentUserDep
) -> UserOut:
    svc = UserService(session)
    created = await svc.provision_user(actor=user, payload=payload)
    return UserOut.model_validate(created)


@router.delete("/{target_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(
    target_user_id: UUID, session: SessionDep, user: CurrentUserDep
) -> None:
    svc = UserService(session)
    await svc.deactivate(actor=user, target_user_id=target_user_id)
