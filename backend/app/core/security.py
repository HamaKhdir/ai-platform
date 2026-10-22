import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

# پارامێتەرەکان بە گریمانەی argon2-cffi ماون. بۆ production دەبێت بەپێی
# سەرچاوەی سێرڤەر و ڕێنمایی OWASP ڕێک بخرێن.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    """True تەنها ئەگەر پاسوۆرد ڕاست بێت. هەرگیز هەڵە ڕاناگەیەنێت."""
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    """True ئەگەر hash ەکە بە پارامێتەری کۆن دروست کرابێت."""
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


ALGORITHM = "HS256"
ACCESS_TOKEN_TTL = timedelta(minutes=15)
_REQUIRED_CLAIMS = ["sub", "tid", "exp", "iat", "jti"]


class TokenError(Exception):
    """هەر token ێکی نادروست: بەسەرچوو، دەستکاریکراو، claim ی نەماو، هتد."""


def create_access_token(
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    expires_in: timedelta = ACCESS_TOKEN_TTL,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "iat": now,
        "exp": now + expires_in,
        "jti": str(uuid.uuid4()),
    }
    secret = get_settings().jwt_secret.get_secret_value()
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    """(user_id, tenant_id) دەگەڕێنێتەوە، یان TokenError."""
    secret = get_settings().jwt_secret.get_secret_value()
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"require": _REQUIRED_CLAIMS},
        )
        return uuid.UUID(claims["sub"]), uuid.UUID(claims["tid"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise TokenError("invalid token") from exc
