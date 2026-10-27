"""create usage

Revision ID: d6a1c4e92f83
Revises: c5f9b3a81e72
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd6a1c4e92f83'
down_revision: Union[str, Sequence[str], None] = 'c5f9b3a81e72'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'usage',
        sa.Column('tenant_id', sa.Uuid(), nullable=False),
        sa.Column('month', sa.Date(), nullable=False),
        sa.Column('questions', sa.Integer(), server_default='0', nullable=False),
        sa.Column('llm_prompt_tokens', sa.BigInteger(), server_default='0', nullable=False),
        sa.Column('llm_completion_tokens', sa.BigInteger(), server_default='0', nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_usage_tenant_id_tenants'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('tenant_id', 'month', name=op.f('pk_usage')),
    )
    expr = "CAST(NULLIF(current_setting('app.current_tenant', true), '') AS uuid)"
    op.execute('ALTER TABLE usage ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE usage FORCE ROW LEVEL SECURITY')
    op.execute(
        'CREATE POLICY tenant_isolation ON usage '
        f'USING (tenant_id = {expr}) WITH CHECK (tenant_id = {expr})'
    )
    op.execute('GRANT SELECT, INSERT, UPDATE ON usage TO app_runtime')


def downgrade() -> None:
    op.drop_table('usage')
