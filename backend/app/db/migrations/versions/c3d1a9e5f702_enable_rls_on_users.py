"""enable rls on users

Revision ID: c3d1a9e5f702
Revises: bf02006211e4
"""
from typing import Sequence, Union

from alembic import op

revision: str = "c3d1a9e5f702"
down_revision: Union[str, Sequence[str], None] = "bf02006211e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_EXPR = (
    "CAST(NULLIF(current_setting('app.current_tenant', true), '') AS uuid)"
)


def upgrade() -> None:
    # ڕۆڵی ئەپ: ئەگەر نەبوو دروست دەکرێت بە NOLOGIN. LOGIN و پاسوۆرد
    # لە دەرەوەی migration بەڕێوە دەبرێن (پاسوۆرد نابێت لە Git دا بێت).
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') THEN
                CREATE ROLE app_runtime NOLOGIN NOSUPERUSER NOCREATEDB
                    NOCREATEROLE NOREPLICATION NOBYPASSRLS;
            END IF;
        END
        $$;
        """
    )

    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON users "
        f"USING (tenant_id = {TENANT_EXPR}) "
        f"WITH CHECK (tenant_id = {TENANT_EXPR})"
    )

    op.execute("GRANT USAGE ON SCHEMA public TO app_runtime")
    op.execute("GRANT SELECT ON tenants TO app_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON users TO app_runtime")


def downgrade() -> None:
    op.execute("REVOKE ALL ON users FROM app_runtime")
    op.execute("REVOKE ALL ON tenants FROM app_runtime")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON users")
    op.execute("ALTER TABLE users NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE users DISABLE ROW LEVEL SECURITY")
