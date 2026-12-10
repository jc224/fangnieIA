"""lead qualification and WhatsApp conversations

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _check(table: str, name: str, condition: str) -> None:
    constraint = op.f(f"ck_{table}_{name}")
    op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {constraint}")
    op.create_check_constraint(constraint, table, condition)


def upgrade() -> None:
    op.add_column("contact", sa.Column("messenger_id", sa.String(), nullable=True))
    op.create_unique_constraint(
        op.f("uq_contact_tenant_id_messenger_id"), "contact", ["tenant_id", "messenger_id"]
    )
    _check("contact", "source", "source IN ('facebook', 'messenger', 'whatsapp')")
    op.add_column("lead", sa.Column("need", sa.String(), nullable=True))
    op.add_column("lead", sa.Column("budget_gnf", sa.BigInteger(), nullable=True))
    op.add_column("lead", sa.Column("timeline", sa.String(), nullable=True))
    op.add_column("lead", sa.Column("decision_maker", sa.Boolean(), nullable=True))
    _check("lead", "timeline", "timeline IN ('now', 'soon', 'later')")
    op.alter_column("social_interaction", "account_id", existing_type=sa.Uuid(), nullable=True)
    _check("social_interaction", "kind", "kind IN ('comment', 'message', 'whatsapp')")
    _check("social_interaction", "account", "(kind = 'whatsapp') = (account_id IS NULL)")


def _delete_whatsapp_rows(table: str, column: str) -> None:
    """The owner is subject to the forced RLS: it is lifted for this transaction only."""
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"DELETE FROM {table} WHERE {column} = 'whatsapp'")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    """The WhatsApp conversations and prospects cannot be kept by the previous schema."""
    _delete_whatsapp_rows("contact", "source")
    _delete_whatsapp_rows("social_interaction", "kind")
    op.drop_constraint(op.f("ck_social_interaction_account"), "social_interaction")
    _check("social_interaction", "kind", "kind IN ('comment', 'message')")
    op.alter_column("social_interaction", "account_id", existing_type=sa.Uuid(), nullable=False)
    op.drop_constraint(op.f("ck_lead_timeline"), "lead")
    for column in ("decision_maker", "timeline", "budget_gnf", "need"):
        op.drop_column("lead", column)
    _check("contact", "source", "source IN ('facebook', 'messenger')")
    op.drop_constraint(op.f("uq_contact_tenant_id_messenger_id"), "contact")
    op.drop_column("contact", "messenger_id")
