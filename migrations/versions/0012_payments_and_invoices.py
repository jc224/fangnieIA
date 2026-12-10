"""payments, invoices and paid quotes

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
OLD_QUOTE_STATUSES = "status IN ('pending_approval', 'sent', 'cancelled', 'failed')"
QUOTE_STATUSES = "status IN ('pending_approval', 'sent', 'cancelled', 'failed', 'accepted', 'paid')"


def _timestamp(name: str, *, default: bool = True, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default else None,
        nullable=nullable,
    )


def _text(name: str, default: str | None = None, *, nullable: bool = False) -> sa.Column:
    server_default = sa.text(f"'{default}'") if default else None
    return sa.Column(name, sa.String(), server_default=server_default, nullable=nullable)


def _reference(table: str, column: str, target: str) -> sa.Constraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}")
    )


def _tenant_table(name: str, *items: sa.schema.SchemaItem) -> None:
    op.create_table(
        name,
        *items,
        sa.Column("amount_gnf", sa.BigInteger(), nullable=False),
        _text("currency", "GNF"),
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


def _quote_statuses(condition: str) -> None:
    op.drop_constraint(op.f("ck_quote_status"), "quote")
    op.create_check_constraint(op.f("ck_quote_status"), "quote", condition)


def upgrade() -> None:
    _quote_statuses(QUOTE_STATUSES)
    _tenant_table(
        "invoice",
        _text("number"),
        sa.Column("period_start", sa.Date(), nullable=False),
        _text("status", "due"),
        sa.CheckConstraint("status IN ('due', 'paid', 'overdue')", name=op.f("ck_invoice_status")),
        sa.UniqueConstraint(
            "tenant_id", "period_start", name=op.f("uq_invoice_tenant_id_period_start")
        ),
    )
    _tenant_table(
        "payment",
        sa.Column("quote_id", sa.Uuid(), nullable=True),
        sa.Column("invoice_id", sa.Uuid(), nullable=True),
        _text("status", "pending"),
        _text("provider_ref", nullable=True),
        _text("payment_url", nullable=True),
        _text("method", nullable=True),
        _timestamp("expires_at", default=False),
        _timestamp("paid_at", default=False, nullable=True),
        sa.Column("raw", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint("amount_gnf > 0", name=op.f("ck_payment_amount_gnf")),
        sa.CheckConstraint(
            "(quote_id IS NULL) <> (invoice_id IS NULL)", name=op.f("ck_payment_target")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'paid', 'failed')", name=op.f("ck_payment_status")
        ),
        sa.CheckConstraint(
            "method IN ('orange_money', 'mtn_momo', 'paycard')", name=op.f("ck_payment_method")
        ),
        sa.UniqueConstraint("provider_ref", name=op.f("uq_payment_provider_ref")),
        _reference("payment", "quote_id", "quote"),
        _reference("payment", "invoice_id", "invoice"),
    )
    op.create_index(op.f("ix_payment_quote_id"), "payment", ["quote_id"])
    op.create_index(op.f("ix_payment_invoice_id"), "payment", ["invoice_id"])
    # Webhooks only need to find the owner of a link.
    op.execute("GRANT SELECT (id, tenant_id, provider_ref) ON payment TO fangni_platform")


def downgrade() -> None:
    op.drop_table("payment")
    op.drop_table("invoice")
    # Row-level security would hide every quote from the owner of the table.
    op.execute("ALTER TABLE quote NO FORCE ROW LEVEL SECURITY")
    op.execute("UPDATE quote SET status = 'sent' WHERE status IN ('accepted', 'paid')")
    op.execute("ALTER TABLE quote FORCE ROW LEVEL SECURITY")
    _quote_statuses(OLD_QUOTE_STATUSES)
