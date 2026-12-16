"""Password hashing and JWT tokens. Designed to be swapped for an OIDC provider later (spec 6.1)."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except VerifyMismatchError:
        return False


def create_token(user_id: uuid.UUID, kind: str = "access") -> str:
    s = get_settings()
    now = datetime.now(UTC)
    ttl = (
        timedelta(minutes=s.access_token_minutes)
        if kind == "access"
        else timedelta(days=s.refresh_token_days)
    )
    payload = {
        "sub": str(user_id),
        "iss": s.jwt_issuer,
        "iat": now,
        "exp": now + ttl,
        "typ": kind,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str, kind: str = "access") -> uuid.UUID:
    s = get_settings()
    payload = jwt.decode(token, s.jwt_secret, algorithms=["HS256"], issuer=s.jwt_issuer)
    if payload.get("typ") != kind:
        raise jwt.InvalidTokenError("wrong token type")
    return uuid.UUID(payload["sub"])
