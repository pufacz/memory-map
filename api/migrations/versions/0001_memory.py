"""A memory holds at most one photo."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "memory",
        sa.Column("id", sa.Integer, primary_key=True, nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("notes", sa.String(4000), nullable=False),
        sa.Column("latitude", sa.Float, nullable=False),
        sa.Column("longitude", sa.Float, nullable=False),
        sa.Column("photo_key", sa.String),
        sa.Column("photo_type", sa.String),
    )


def downgrade():
    op.drop_table("memory")
