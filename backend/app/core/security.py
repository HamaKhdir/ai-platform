import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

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
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "iat": now,
        "exp": now + expires_in,
        "jti": str(uuid.uuid4()),
    }
    secret = get_settings().jwt_secret.get_secret_value()
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


@dataclass(frozen=True)
class Claims:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    jti: str
    exp: int


def decode_claims(token: str) -> Claims:
    """Claims ی ڕاستکراوە دەگەڕێنێتەوە، یان TokenError."""
    secret = get_settings().jwt_secret.get_secret_value()
    try:
        c = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"require": _REQUIRED_CLAIMS},
        )
        return Claims(uuid.UUID(c["sub"]), uuid.UUID(c["tid"]), str(c["jti"]), int(c["exp"]))
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise TokenError("invalid token") from exc


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    """(user_id, tenant_id) دەگەڕێنێتەوە، یان TokenError."""
    c = decode_claims(token)
    return c.user_id, c.tenant_id
