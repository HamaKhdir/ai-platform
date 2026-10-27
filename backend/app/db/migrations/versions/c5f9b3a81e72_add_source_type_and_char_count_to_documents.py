"""add source_type and char_count to documents

Revision ID: c5f9b3a81e72
Revises: b4e8c2d17f93
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c5f9b3a81e72'
down_revision: Union[str, Sequence[str], None] = 'b4e8c2d17f93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('documents', sa.Column('source_type', sa.String(length=10), nullable=True))
    op.add_column('documents', sa.Column('char_count', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('documents', 'char_count')
    op.drop_column('documents', 'source_type')
