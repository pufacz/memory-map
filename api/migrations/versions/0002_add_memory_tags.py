"""Add memory tags

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12 14:24:02.886584

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("memory", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("tags", sa.JSON(), server_default=sa.text("'[]'"), nullable=False)
        )


def downgrade() -> None:
    """Keep the original memory columns. Downgrading discards all tags."""
    with op.batch_alter_table("memory", schema=None) as batch_op:
        batch_op.drop_column("tags")
