import re

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import Tenant, User

_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
MIN_PASSWORD = 12


class TenantError(Exception):
    """Invalid input or a duplicate; safe to show to the operator."""


def validate(name: str, slug: str, email: str, password: str) -> str:
    if not name.strip() or len(name) > 200:
        raise TenantError("name must be 1-200 characters")
    if not _SLUG.fullmatch(slug):
        raise TenantError("slug must be lowercase letters, digits and hyphens (max 63)")
    email = email.strip().lower()
    if "@" not in email or len(email) > 320:
        raise TenantError("invalid email")
    if len(password) < MIN_PASSWORD:
        raise TenantError(f"password must be at least {MIN_PASSWORD} characters")
    return email


async def create_tenant(
    session: AsyncSession, name: str, slug: str, admin_email: str, password: str
) -> Tenant:
    email = validate(name, slug, admin_email, password)
    tenant = Tenant(name=name.strip(), slug=slug)
    session.add(tenant)
    try:
        await session.flush()
    except IntegrityError:
        raise TenantError(f"slug '{slug}' already exists") from None
    session.add(User(tenant_id=tenant.id, email=email,
                     password_hash=hash_password(password), role="admin"))
    await session.flush()
    return tenant
