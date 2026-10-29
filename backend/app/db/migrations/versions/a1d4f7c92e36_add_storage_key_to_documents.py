"""add storage_key to documents

Revision ID: a1d4f7c92e36
Revises: f8c3e6a14b05
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a1d4f7c92e36'
down_revision: Union[str, Sequence[str], None] = 'f8c3e6a14b05'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('documents', sa.Column('storage_key', sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column('documents', 'storage_key')
