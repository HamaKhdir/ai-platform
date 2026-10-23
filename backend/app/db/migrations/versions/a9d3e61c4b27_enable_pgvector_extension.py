"""enable pgvector extension

Revision ID: a9d3e61c4b27
Revises: f1c4a7b92d60
"""
from typing import Sequence, Union

from alembic import op

revision: str = "a9d3e61c4b27"
down_revision: Union[str, Sequence[str], None] = "f1c4a7b92d60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # Deliberately keep the extension: another database user may rely on it.
    pass
