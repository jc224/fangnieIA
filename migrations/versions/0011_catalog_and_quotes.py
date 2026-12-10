"""catalog, quotes and their settings

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _timestamp(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _reference(table: str, column: str, target: str, ondelete: str | None = None) -> sa.Constraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete=ondelete,
    )


def _tenant_table(name: str, *items: sa.schema.SchemaItem) -> None:
    op.create_table(
        name,
        *items,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        _reference(name, "tenant_id", "tenant"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{name}")),
    )
    op.create_index(op.f(f"ix_{name}_tenant_id"), name, ["tenant_id"])
    op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {name} "
        f"USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {name} TO fangni_app")


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "quote_settings",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    _tenant_table(
        "product",
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), server_default=sa.text("''"), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("unit_price_gnf", sa.BigInteger(), nullable=False),
        sa.Column(
            "price_is_minimum", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("unit_price_gnf > 0", name=op.f("ck_product_unit_price_gnf")),
        sa.UniqueConstraint("tenant_id", "name", name=op.f("uq_product_tenant_id_name")),
    )
    _tenant_table(
        "quote",
        sa.Column("lead_id", sa.Uuid(), nullable=True),
        sa.Column("number", sa.String(), nullable=False),
        sa.Column(
            "status", sa.String(), server_default=sa.text("'pending_approval'"), nullable=False
        ),
        sa.Column("customer_name", sa.String(), nullable=False),
        sa.Column("total_gnf", sa.BigInteger(), nullable=False),
        sa.Column("deposit_gnf", sa.BigInteger(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=False),
        sa.Column("pdf_path", sa.String(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending_approval', 'sent', 'cancelled', 'failed')",
            name=op.f("ck_quote_status"),
        ),
        sa.UniqueConstraint("tenant_id", "number", name=op.f("uq_quote_tenant_id_number")),
        _reference("quote", "lead_id", "lead", "SET NULL"),
    )
    op.create_index(op.f("ix_quote_lead_id"), "quote", ["lead_id"])
    _tenant_table(
        "quote_line",
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_gnf", sa.BigInteger(), nullable=False),
        sa.Column("line_total_gnf", sa.BigInteger(), nullable=False),
        sa.Column("price_is_minimum", sa.Boolean(), nullable=False),
        _reference("quote_line", "quote_id", "quote", "CASCADE"),
    )
    op.create_index(op.f("ix_quote_line_quote_id"), "quote_line", ["quote_id"])


def downgrade() -> None:
    op.drop_table("quote_line")
    op.drop_table("quote")
    op.drop_table("product")
    op.drop_column("tenant", "quote_settings")
