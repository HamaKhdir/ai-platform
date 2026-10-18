import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.models.base import Base

config = context.config

"""
کاتێک فۆڵدەری مێگرەیشن و فایلەکانی Alembic بە فەرمانی ئینیت دروست دەبن، Alembic بە شێوازێکی خۆکارانە (Automatic) ئەم دێڕە لە ناو فایلی env.pyـدا دەنووسێت. واتە تۆ نەنووسیوەتە، بەڵکو خودی سیستەمی Alembic لە تەمپڵێتەکەیدا دایناوە.
"""

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Alembic لێرەوە دەزانێت کام خشتەکان لە کۆدەکەدا هەن
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = get_settings().database_url.render_as_string(hide_password=False)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = create_async_engine(
        get_settings().database_url,
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
