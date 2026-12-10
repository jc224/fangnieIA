"""scheduled follow-ups of the prospects

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
OPEN = "status IN ('planned', 'pending_approval')"


def _timestamp(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _reference(column: str, target: str, ondelete: str | None = None) -> sa.Constraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_follow_up_{column}_{target}"),
        ondelete=ondelete,
    )


def upgrade() -> None:
    op.create_table(
        "follow_up",
        sa.Column("lead_id", sa.Uuid(), nullable=False),
        sa.Column("interaction_id", sa.Uuid(), nullable=False),
        sa.Column("step", sa.String(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(), server_default=sa.text("'planned'"), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("step IN ('d1', 'd3', 'd7')", name=op.f("ck_follow_up_step")),
        sa.CheckConstraint(
            "status IN ('planned', 'pending_approval', 'sent', 'cancelled', 'failed')",
            name=op.f("ck_follow_up_status"),
        ),
        _reference("tenant_id", "tenant"),
        _reference("lead_id", "lead", "CASCADE"),
        _reference("interaction_id", "social_interaction", "CASCADE"),
        _reference("approval_id", "approval_request", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_follow_up")),
    )
    op.create_index(op.f("ix_follow_up_tenant_id"), "follow_up", ["tenant_id"])
    op.create_index(op.f("ix_follow_up_lead_id"), "follow_up", ["lead_id"])
    op.create_index(
        "uq_follow_up_open",
        "follow_up",
        ["lead_id", "step"],
        unique=True,
        postgresql_where=sa.text(OPEN),
    )
    op.execute("ALTER TABLE follow_up ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE follow_up FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON follow_up "
        f"USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON follow_up TO fangni_app")


def downgrade() -> None:
    op.drop_table("follow_up")
