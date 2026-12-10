"""videos and choices of the TikTok publications

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both tables already have their Row-Level Security policy and privileges.
    op.add_column("media_asset", sa.Column("duration_s", sa.Integer(), nullable=True))
    op.add_column("social_post", sa.Column("tiktok_options", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("social_post", "tiktok_options")
    op.drop_column("media_asset", "duration_s")
