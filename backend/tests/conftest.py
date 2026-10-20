import os

import pytest
import pytest_asyncio

# پێش import ی ئەپ: تێستەکان هەمیشە لەسەر داتابەیسی تێست ڕادەکەن
os.environ["POSTGRES_DB"] = "ai_platform_test"

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core.config import get_settings  # noqa: E402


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
        await conn.execute(text("TRUNCATE users, tenants"))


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
