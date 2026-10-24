import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RefreshToken

REFRESH_TTL = timedelta(days=30)


class InvalidRefreshToken(Exception):
    pass


class ReuseDetected(Exception):
    pass


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def issue(session: AsyncSession, user_id: uuid.UUID,
                tenant_id: uuid.UUID, family_id: uuid.UUID | None = None) -> str:
    raw = secrets.token_urlsafe(32)
    session.add(RefreshToken(
        tenant_id=tenant_id, user_id=user_id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_token(raw),
        expires_at=datetime.now(UTC) + REFRESH_TTL,
    ))
    await session.flush()
    return raw


REUSED = object()


async def find_owner(session: AsyncSession, raw: str):
    q = text("SELECT * FROM lookup_refresh_token(:h)")
    row = (await session.execute(q, {"h": hash_token(raw)})).first()
    return None if row is None else tuple(row)


_ROTATE = text(
    "UPDATE refresh_tokens SET used_at = now() "
    "WHERE token_hash = :h AND used_at IS NULL AND revoked_at IS NULL "
    "AND expires_at > now() RETURNING user_id, tenant_id, family_id"
)


async def rotate(session: AsyncSession, raw: str):
    """New raw token, None (unknown/expired) or REUSED (family revoked)."""
    h = hash_token(raw)
    row = (await session.execute(_ROTATE, {"h": h})).first()
    if row is not None:
        user_id, tenant_id, family_id = (
            uuid.UUID(str(v)) for v in tuple(row)
        )
        return await issue(session, user_id, tenant_id, family_id)
    seen = (await session.execute(
        text("SELECT family_id, used_at, revoked_at FROM refresh_tokens "
             "WHERE token_hash = :h"), {"h": h})).first()
    if seen is None or (seen.used_at is None and seen.revoked_at is None):
        return None
    await session.execute(
        text("UPDATE refresh_tokens SET revoked_at = now() "
             "WHERE family_id = :f AND revoked_at IS NULL"),
        {"f": seen.family_id})
    return REUSED


async def revoke_family(session: AsyncSession, family_id: uuid.UUID) -> None:
    await session.execute(
        text("UPDATE refresh_tokens SET revoked_at = now() "
             "WHERE family_id = :f AND revoked_at IS NULL"),
        {"f": family_id})


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        text("UPDATE refresh_tokens SET revoked_at = now() "
             "WHERE user_id = :u AND revoked_at IS NULL"),
        {"u": user_id})
