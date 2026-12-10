"""drafts of the editorial calendar

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _timestamp(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "social_post",
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("status", sa.String(), server_default="draft", nullable=False),
        sa.Column("theme", sa.String(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("text_soussou", sa.String(), nullable=False),
        sa.Column("hashtags", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("call_to_action", sa.String(), nullable=False),
        sa.Column("media_idea", sa.String(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("week_of", sa.Date(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "platform IN ('facebook', 'tiktok')", name=op.f("ck_social_post_platform")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'pending_approval', 'scheduled', 'published', 'failed', "
            "'rejected')",
            name=op.f("ck_social_post_status"),
        ),
        sa.CheckConstraint(
            "format IN ('text', 'photo', 'video')", name=op.f("ck_social_post_format")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_social_post_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_social_post")),
    )
    op.create_index(op.f("ix_social_post_tenant_id"), "social_post", ["tenant_id"])
    op.execute("ALTER TABLE social_post ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE social_post FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON social_post "
        f"USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON social_post TO fangni_app")


def downgrade() -> None:
    op.drop_index(op.f("ix_social_post_tenant_id"), table_name="social_post")
    op.drop_table("social_post")
