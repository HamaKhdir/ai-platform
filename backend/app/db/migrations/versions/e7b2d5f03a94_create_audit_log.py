"""create audit_log

Revision ID: e7b2d5f03a94
Revises: d6a1c4e92f83
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e7b2d5f03a94'
down_revision: Union[str, Sequence[str], None] = 'd6a1c4e92f83'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'audit_log',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('tenant_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('target_id', sa.Uuid(), nullable=True),
        sa.Column('target_title', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_audit_log_tenant_id_tenants'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_log')),
    )
    op.create_index(op.f('ix_audit_log_tenant_id'), 'audit_log', ['tenant_id'], unique=False)
    expr = "CAST(NULLIF(current_setting('app.current_tenant', true), '') AS uuid)"
    op.execute('ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE audit_log FORCE ROW LEVEL SECURITY')
    op.execute(
        'CREATE POLICY tenant_isolation ON audit_log '
        f'USING (tenant_id = {expr}) WITH CHECK (tenant_id = {expr})'
    )
    op.execute('GRANT SELECT, INSERT ON audit_log TO app_runtime')


def downgrade() -> None:
    op.drop_index(op.f('ix_audit_log_tenant_id'), table_name='audit_log')
    op.drop_table('audit_log')
