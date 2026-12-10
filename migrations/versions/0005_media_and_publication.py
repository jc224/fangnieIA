"""photos and publication of the social posts

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
POST_REFERENCES = {"account_id": "social_account", "media_id": "media_asset"}


def _timestamp(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "media_asset",
        sa.Column("storage_path", sa.String(), nullable=False),
        sa.Column("mime", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_media_asset_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_asset")),
    )
    op.create_index(op.f("ix_media_asset_tenant_id"), "media_asset", ["tenant_id"])
    op.execute("ALTER TABLE media_asset ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE media_asset FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON media_asset "
        f"USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON media_asset TO fangni_app")

    for column, table in POST_REFERENCES.items():
        op.add_column("social_post", sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_social_post_{column}_{table}"), "social_post", table, [column], ["id"]
        )
    for column in ("message", "external_post_id", "error"):
        op.add_column("social_post", sa.Column(column, sa.String(), nullable=True))
    for column in ("attempted_at", "published_at"):
        op.add_column("social_post", sa.Column(column, sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for column in ("published_at", "attempted_at", "error", "external_post_id", "message"):
        op.drop_column("social_post", column)
    for column, table in POST_REFERENCES.items():
        op.drop_constraint(op.f(f"fk_social_post_{column}_{table}"), "social_post")
        op.drop_column("social_post", column)
    op.drop_index(op.f("ix_media_asset_tenant_id"), table_name="media_asset")
    op.drop_table("media_asset")
