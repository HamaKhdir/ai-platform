"""add status and error to documents

Revision ID: f8c3e6a14b05
Revises: e7b2d5f03a94
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f8c3e6a14b05'
down_revision: Union[str, Sequence[str], None] = 'e7b2d5f03a94'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('documents', sa.Column(
        'status', sa.String(length=20), server_default='ready', nullable=False))
    op.add_column('documents', sa.Column('error', sa.String(length=200), nullable=True))
    op.create_check_constraint(
        'status', 'documents',
        "status IN ('processing', 'ready', 'failed')")


def downgrade() -> None:
    op.drop_constraint(op.f('ck_documents_status'), 'documents', type_='check')
    op.drop_column('documents', 'error')
    op.drop_column('documents', 'status')
