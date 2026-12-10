"""prospects coming from the pages and statistics of the publications

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
STAGES = "'new', 'contacted', 'qualified', 'quote_sent', 'negotiation', 'won', 'lost'"


def _timestamp(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _create(table: str, *items: sa.Column | sa.Constraint) -> None:
    """A business table: identifiers, dates and Row-Level Security."""
    op.create_table(
        table,
        *items,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f(f"fk_{table}_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    )
    op.create_index(op.f(f"ix_{table}_tenant_id"), table, ["tenant_id"])
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO fangni_app")


def _reference(table: str, column: str, target: str, ondelete: str) -> sa.Constraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete=ondelete,
    )


def upgrade() -> None:
    op.add_column("social_post", sa.Column("story_id", sa.String(), nullable=True))
    op.add_column("social_interaction", sa.Column("post_external_id", sa.String(), nullable=True))
    _create(
        "contact",
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False),
        sa.CheckConstraint("source IN ('facebook', 'messenger')", name=op.f("ck_contact_source")),
        sa.UniqueConstraint(
            "tenant_id", "external_id", name=op.f("uq_contact_tenant_id_external_id")
        ),
    )
    _create(
        "lead",
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.String(), server_default=sa.text("'new'"), nullable=False),
        sa.Column("source_interaction_id", sa.Uuid(), nullable=True),
        _timestamp("last_activity_at"),
        sa.CheckConstraint(f"stage IN ({STAGES})", name=op.f("ck_lead_stage")),
        _reference("lead", "contact_id", "contact", "CASCADE"),
        _reference("lead", "source_interaction_id", "social_interaction", "SET NULL"),
    )
    op.create_index(op.f("ix_lead_contact_id"), "lead", ["contact_id"])
    _create(
        "post_metric",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("captured_on", sa.Date(), nullable=False),
        sa.Column("reach", sa.Integer(), nullable=True),
        sa.Column("views", sa.Integer(), nullable=True),
        sa.Column("reactions", sa.Integer(), nullable=False),
        sa.Column("comments", sa.Integer(), nullable=False),
        sa.Column("shares", sa.Integer(), nullable=False),
        sa.Column("clicks", sa.Integer(), nullable=True),
        sa.UniqueConstraint(
            "post_id", "captured_on", name=op.f("uq_post_metric_post_id_captured_on")
        ),
        _reference("post_metric", "post_id", "social_post", "CASCADE"),
    )


def downgrade() -> None:
    for table in ("post_metric", "lead", "contact"):
        op.drop_table(table)
    op.drop_column("social_interaction", "post_external_id")
    op.drop_column("social_post", "story_id")
