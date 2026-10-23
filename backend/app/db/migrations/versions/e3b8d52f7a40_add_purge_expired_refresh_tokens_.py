"""add purge expired refresh tokens function

Revision ID: e3b8d52f7a40
Revises: d7a2c41e9b15
"""
from typing import Sequence, Union

from alembic import op

revision: str = "e3b8d52f7a40"
down_revision: Union[str, Sequence[str], None] = "d7a2c41e9b15"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SIG = "purge_expired_refresh_tokens(interval)"


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION purge_expired_refresh_tokens(
            p_keep interval DEFAULT interval '7 days')
        RETURNS bigint
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            WITH d AS (
                DELETE FROM refresh_tokens
                WHERE expires_at < now() - p_keep
                RETURNING 1
            )
            SELECT count(*) FROM d
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {_SIG} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_SIG} TO app_runtime")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {_SIG}")
