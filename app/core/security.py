"""Security primitives: password hashing and JWT issuance/verification.

Kept small and standalone. Domain code touches these via
`hash_password`, `verify_password`, `create_access_token`, `decode_token`.

Uses bcrypt directly (not passlib) because passlib's bcrypt backend has
compatibility issues with bcrypt >= 4.1 and passlib is effectively unmaintained.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import bcrypt
import jwt

from app.core.config import settings
from app.core.exceptions import AuthenticationError

# bcrypt operates on the first 72 bytes of the password. Rather than surprise
# users whose passphrases exceed that, we pre-hash with SHA-256 then bcrypt
# the digest. Two implications: (a) no length surprise, (b) hashes issued
# under this scheme must always be verified under it — never migrate to raw
# bcrypt without a re-hash step.
import hashlib

_BCRYPT_ROUNDS = 12


def _prepare(password: str) -> bytes:
    """Pre-hash long passphrases so bcrypt's 72-byte cap doesn't silently
    truncate. Also normalises to bytes."""
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    # base64 keeps it printable and within bcrypt's input range
    import base64
    return base64.b64encode(digest)


def hash_password(plain: str) -> str:
    salted = bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)
    return bcrypt.hashpw(_prepare(plain), salted).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_prepare(plain), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    *,
    user_id: UUID,
    farm_id: UUID | None,
    role: str,
    token_version: int = 0,
    ttl_minutes: int | None = None,
) -> str:
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=ttl_minutes or settings.jwt_access_ttl_min)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "farm_id": str(farm_id) if farm_id else None,
        "role": role,
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "typ": "access",
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(*, user_id: UUID, token_version: int = 0) -> str:
    now = datetime.now(UTC)
    exp = now + timedelta(days=settings.jwt_refresh_ttl_days)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "typ": "refresh",
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def create_email_token(
    *, user_id: UUID, email: str, purpose: str, token_version: int, ttl: timedelta
) -> str:
    """A link token sent to `email`. `purpose` becomes the token's type, so a
    token for one purpose is refused for every other."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "email": email,
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "typ": purpose,
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.app_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as e:
        raise AuthenticationError("Token expired") from e
    except jwt.PyJWTError as e:
        raise AuthenticationError("Invalid token") from e
