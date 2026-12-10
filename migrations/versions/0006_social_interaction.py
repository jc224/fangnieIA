"""comments and Messenger messages received on the pages

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
CHECKS = {
    "kind": "'comment', 'message'",
    "urgency": "'normal', 'high', 'critical'",
    "status": "'new', 'draft_ready', 'replied', 'hidden', 'escalated', 'ignored'",
}


def _timestamp(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _text(name: str, *, nullable: bool = False, default: str | None = None) -> sa.Column:
    server_default = sa.text(f"'{default}'") if default else None
    return sa.Column(name, sa.String(), server_default=server_default, nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "social_interaction",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        _text("kind"),
        _text("external_id"),
        _text("author_external_id"),
        _text("author_name", nullable=True),
        _text("text"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        _text("status", default="new"),
        _text("intent", nullable=True),
        _text("urgency", default="normal"),
        sa.Column("confidence", sa.Float(), nullable=True),
        _text("escalation_reason", nullable=True),
        _text("reply_draft", nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        *(
            sa.CheckConstraint(
                f"{column} IN ({values})", name=op.f(f"ck_social_interaction_{column}")
            )
            for column, values in CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["social_account.id"],
            name=op.f("fk_social_interaction_account_id_social_account"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_social_interaction_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_social_interaction")),
        sa.UniqueConstraint(
            "tenant_id", "external_id", name=op.f("uq_social_interaction_tenant_id_external_id")
        ),
    )
    op.create_index(op.f("ix_social_interaction_tenant_id"), "social_interaction", ["tenant_id"])
    op.execute("ALTER TABLE social_interaction ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE social_interaction FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON social_interaction "
        f"USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON social_interaction TO fangni_app")


def downgrade() -> None:
    op.drop_index(op.f("ix_social_interaction_tenant_id"), table_name="social_interaction")
    op.drop_table("social_interaction")
