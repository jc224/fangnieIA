"""restrict webhook_event to the platform role and allow payload purge

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("webhook_event", "payload", nullable=True)
    op.execute("REVOKE ALL ON webhook_event FROM fangni_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON webhook_event TO fangni_platform")


def downgrade() -> None:
    op.execute("REVOKE ALL ON webhook_event FROM fangni_platform")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON webhook_event TO fangni_app")
    op.execute("UPDATE webhook_event SET payload = '{}'::jsonb WHERE payload IS NULL")
    op.alter_column("webhook_event", "payload", nullable=False)
