"""Add restore request metadata to evaluation sessions."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "7b32ac4b3b4a"
down_revision = "6d12ce1a2c5f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("evaluation_sessions", recreate="always") as batch_op:
            batch_op.add_column(sa.Column("restore_requested_by", sa.Integer, nullable=True))
            batch_op.add_column(sa.Column("restore_requested_at", sa.DateTime(timezone=True), nullable=True))
    else:
        op.add_column("evaluation_sessions", sa.Column("restore_requested_by", sa.Integer, nullable=True))
        op.add_column("evaluation_sessions", sa.Column("restore_requested_at", sa.DateTime(timezone=True), nullable=True))
        op.create_foreign_key(
            "fk_evaluation_sessions_restore_requester",
            "evaluation_sessions",
            "users",
            ["restore_requested_by"],
            ["u_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "sqlite":
        with op.batch_alter_table("evaluation_sessions", recreate="always") as batch_op:
            batch_op.drop_column("restore_requested_at")
            batch_op.drop_column("restore_requested_by")
    else:
        op.drop_constraint("fk_evaluation_sessions_restore_requester", "evaluation_sessions", type_="foreignkey")
        op.drop_column("evaluation_sessions", "restore_requested_at")
        op.drop_column("evaluation_sessions", "restore_requested_by")

