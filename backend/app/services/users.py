import uuid

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.refresh import revoke_all_for_user
from app.core.security import hash_password
from app.models import User

MIN_PASSWORD = 12
ROLES = ("admin", "member")


class UserError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


async def create_user(
    session: AsyncSession, tenant_id: uuid.UUID, email: str, password: str, role: str = "member"
) -> User:
    email = email.strip().lower()
    if "@" not in email or len(email) > 320:
        raise UserError("invalid_email")
    if len(password) < MIN_PASSWORD:
        raise UserError("weak_password")
    if role not in ROLES:
        raise UserError("invalid_role")
    user = User(tenant_id=tenant_id, email=email,
                password_hash=hash_password(password), role=role)
    sp = await session.begin_nested()
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        await sp.rollback()
        raise UserError("exists") from None
    await sp.commit()
    return user


async def _active_admins(session: AsyncSession) -> int:
    q = text("SELECT id FROM users WHERE role = 'admin' AND is_active "
             "ORDER BY id FOR UPDATE")
    return len((await session.execute(q)).all())


async def update_user(
    session: AsyncSession, user_id: uuid.UUID,
    role: str | None = None, is_active: bool | None = None,
) -> User:
    if role is not None and role not in ROLES:
        raise UserError("invalid_role")
    admins = await _active_admins(session)  # lock all admins first, in id order: no deadlock
    user = (await session.execute(
        select(User).where(User.id == user_id).with_for_update())).scalar_one_or_none()
    if user is None:
        raise UserError("not_found")
    was_active_admin = user.role == "admin" and user.is_active
    new_role = user.role if role is None else role
    new_active = user.is_active if is_active is None else is_active
    demoting = was_active_admin and not (new_role == "admin" and new_active)
    if demoting and admins <= 1:
        raise UserError("last_admin")
    user.role, user.is_active = new_role, new_active
    await session.flush()
    if not new_active:
        await revoke_all_for_user(session, user.id)
    return user
