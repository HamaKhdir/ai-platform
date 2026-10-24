from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.runtime_database_url,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    pool_recycle=1800,
    pool_pre_ping=True,
    hide_parameters=True,
)

SessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# تەنها بۆ کاری ئەدمین (superuser). RLS تێدەپەڕێنێت، بۆیە لە API ی ئاسایی بەکارنایەت.
admin_engine = create_async_engine(
    settings.admin_database_url,
    pool_size=2,
    max_overflow=2,
    pool_pre_ping=True,
    hide_parameters=True,
)
