"""tasks of the manager

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

TENANT_MATCH = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def _timestamp(name: str, *, default: bool = True, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default else None,
        nullable=nullable,
    )


def upgrade() -> None:
    op.create_table(
        "task",
        sa.Column("title", sa.String(), nullable=False),
        _timestamp("due_at", default=False, nullable=True),
        _timestamp("done_at", default=False, nullable=True),
        _timestamp("reminded_at", default=False, nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        _timestamp("updated_at"),
        _timestamp("created_at"),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("created_by IN ('agent', 'user')", name=op.f("ck_task_created_by")),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenant.id"], name=op.f("fk_task_tenant_id_tenant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task")),
    )
    op.create_index(op.f("ix_task_tenant_id"), "task", ["tenant_id"])
    op.execute("ALTER TABLE task ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE task FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON task USING ({TENANT_MATCH}) WITH CHECK ({TENANT_MATCH})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON task TO fangni_app")


def downgrade() -> None:
    op.drop_table("task")
