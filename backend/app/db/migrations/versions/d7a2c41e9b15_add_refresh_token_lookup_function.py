"""add refresh token lookup function

Revision ID: d7a2c41e9b15
Revises: 44ee9d4411f9
"""
from typing import Sequence, Union

from alembic import op

revision: str = "d7a2c41e9b15"
down_revision: Union[str, Sequence[str], None] = "44ee9d4411f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION lookup_refresh_token(p_hash text)
        RETURNS TABLE (tenant_id uuid, user_id uuid, family_id uuid)
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT rt.tenant_id, rt.user_id, rt.family_id
            FROM refresh_tokens rt
            WHERE rt.token_hash = p_hash
            LIMIT 1
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION lookup_refresh_token(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION lookup_refresh_token(text) TO app_runtime")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS lookup_refresh_token(text)")
