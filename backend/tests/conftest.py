import os

import pytest
import pytest_asyncio

# پێش import ی ئەپ: تێستەکان هەمیشە لەسەر داتابەیسی تێست ڕادەکەن
os.environ["POSTGRES_DB"] = "ai_platform_test"
os.environ["REDIS_DB"] = "15"

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core.config import get_settings  # noqa: E402

TRUNCATE_ALL = "TRUNCATE audit_log, chunks, documents, refresh_tokens, usage, users, tenants"


@pytest.fixture(scope="session", autouse=True)
def _require_test_database():
    name = get_settings().postgres_db
    if not name.endswith("_test"):
        pytest.exit(
            f"Refusing to run tests against database '{name}': "
            "its name must end with '_test'",
            returncode=2,
        )


async def _truncate_tenants(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        # پاسەوانی دووەم: ناوی داتابەیسی ڕاستەقینە لە Postgres ەوە
        db = (await conn.execute(text("SELECT current_database()"))).scalar_one()
        if not db.endswith("_test"):
            pytest.exit(
                f"Refusing to TRUNCATE in database '{db}': "
                "its name must end with '_test'",
                returncode=2,
            )
        await conn.execute(text(TRUNCATE_ALL))


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine: AsyncEngine):
    await _truncate_tenants(db_engine)
    maker = async_sessionmaker(db_engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await _truncate_tenants(db_engine)


@pytest_asyncio.fixture
async def redis_client():
    import redis.asyncio as aioredis

    settings = get_settings()
    # پاسەوان: تەنها db 15 ی تێست. db 0 ی گەشەپێدان هەرگیز ناسڕدرێتەوە
    if settings.redis_db != 15:
        pytest.exit(
            f"Refusing to FLUSHDB redis db {settings.redis_db}: tests use db 15",
            returncode=2,
        )
    client = aioredis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password.get_secret_value(),
        db=settings.redis_db,
    )
    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()
