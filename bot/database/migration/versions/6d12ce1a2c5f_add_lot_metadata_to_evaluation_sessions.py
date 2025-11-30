"""Add lot metadata fields to evaluation sessions."""

from __future__ import annotations

from datetime import datetime

from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session


# revision identifiers, used by Alembic.
revision = "6d12ce1a2c5f"
down_revision = "4b2c5f1e9a6d"
branch_labels = None
depends_on = None


evaluation_sessions = sa.table(
    "evaluation_sessions",
    sa.column("id", sa.Integer),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("lot_code", sa.String),
    sa.column("lot_label", sa.String),
)


def _bootstrap_legacy_lots(session: Session) -> None:
    rows = session.execute(
        sa.select(
            evaluation_sessions.c.id,
            evaluation_sessions.c.created_at,
        )
    ).all()

    for row in rows:
        created_at = row.created_at or datetime.utcnow()
        lot_code = f"LEGACY-{created_at.strftime('%Y%m%d%H%M%S')}-{row.id}"
        lot_label = f"Lot #{row.id} - {created_at.strftime('%d.%m.%Y %H:%M')}"
        session.execute(
            evaluation_sessions.update()
            .where(evaluation_sessions.c.id == row.id)
            .values(
                lot_code=lot_code,
                lot_label=lot_label,
            )
        )

    session.commit()


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("evaluation_sessions")}

    if "lot_code" not in columns:
        op.add_column("evaluation_sessions", sa.Column("lot_code", sa.String(length=64), nullable=True))
    if "lot_label" not in columns:
        op.add_column("evaluation_sessions", sa.Column("lot_label", sa.String(length=255), nullable=True))
    if "category_id" not in columns:
        op.add_column("evaluation_sessions", sa.Column("category_id", sa.Integer, nullable=True))
    if "brand_id" not in columns:
        op.add_column("evaluation_sessions", sa.Column("brand_id", sa.Integer, nullable=True))
    if "model_id" not in columns:
        op.add_column("evaluation_sessions", sa.Column("model_id", sa.Integer, nullable=True))
    if "custom_item_name" not in columns:
        op.add_column("evaluation_sessions", sa.Column("custom_item_name", sa.String(length=255), nullable=True))

    inspector = sa.inspect(bind)
    columns_info = {column["name"]: column for column in inspector.get_columns("evaluation_sessions")}

    session = Session(bind=bind)
    try:
        _bootstrap_legacy_lots(session)
    finally:
        session.close()

    dialect = bind.dialect.name
    uniques = {uc["name"] for uc in inspector.get_unique_constraints("evaluation_sessions")}
    fks = {fk["name"] for fk in inspector.get_foreign_keys("evaluation_sessions")}

    if dialect == "sqlite":
        needs_not_null = (
            columns_info.get("lot_code", {}).get("nullable", False)
            or columns_info.get("lot_label", {}).get("nullable", False)
        )
        unique_missing = "uq_evaluation_sessions_lot_code" not in uniques
        if needs_not_null or unique_missing:
            with op.batch_alter_table("evaluation_sessions", recreate="always") as batch_op:
                if columns_info.get("lot_code", {}).get("nullable", False):
                    batch_op.alter_column("lot_code", nullable=False)
                if columns_info.get("lot_label", {}).get("nullable", False):
                    batch_op.alter_column("lot_label", nullable=False)
                if unique_missing:
                    batch_op.create_unique_constraint(
                        "uq_evaluation_sessions_lot_code",
                        ["lot_code"],
                    )
    else:
        if columns_info.get("lot_code", {}).get("nullable", False):
            op.alter_column("evaluation_sessions", "lot_code", nullable=False)
        if columns_info.get("lot_label", {}).get("nullable", False):
            op.alter_column("evaluation_sessions", "lot_label", nullable=False)
        if "uq_evaluation_sessions_lot_code" not in uniques:
            op.create_unique_constraint(
                "uq_evaluation_sessions_lot_code",
                "evaluation_sessions",
                ["lot_code"],
            )
        if "fk_evaluation_sessions_category" not in fks:
            op.create_foreign_key(
                "fk_evaluation_sessions_category",
                "evaluation_sessions",
                "categories",
                ["category_id"],
                ["id"],
            )
        if "fk_evaluation_sessions_brand" not in fks:
            op.create_foreign_key(
                "fk_evaluation_sessions_brand",
                "evaluation_sessions",
                "brands",
                ["brand_id"],
                ["id"],
            )
        if "fk_evaluation_sessions_model" not in fks:
            op.create_foreign_key(
                "fk_evaluation_sessions_model",
                "evaluation_sessions",
                "models",
                ["model_id"],
                ["id"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    inspector = sa.inspect(bind)

    if dialect == "sqlite":
        columns = {column["name"] for column in inspector.get_columns("evaluation_sessions")}
        if {"lot_code", "lot_label"}.issubset(columns):
            uniques = {uc["name"] for uc in inspector.get_unique_constraints("evaluation_sessions")}
            with op.batch_alter_table("evaluation_sessions", recreate="always") as batch_op:
                if "uq_evaluation_sessions_lot_code" in uniques:
                    batch_op.drop_constraint("uq_evaluation_sessions_lot_code", type_="unique")
                for column_name in (
                    "custom_item_name",
                    "model_id",
                    "brand_id",
                    "category_id",
                    "lot_label",
                    "lot_code",
                ):
                    if column_name in columns:
                        batch_op.drop_column(column_name)
    else:
        fks = {fk["name"] for fk in inspector.get_foreign_keys("evaluation_sessions")}
        uniques = {uc["name"] for uc in inspector.get_unique_constraints("evaluation_sessions")}

        if "fk_evaluation_sessions_model" in fks:
            op.drop_constraint("fk_evaluation_sessions_model", "evaluation_sessions", type_="foreignkey")
        if "fk_evaluation_sessions_brand" in fks:
            op.drop_constraint("fk_evaluation_sessions_brand", "evaluation_sessions", type_="foreignkey")
        if "fk_evaluation_sessions_category" in fks:
            op.drop_constraint("fk_evaluation_sessions_category", "evaluation_sessions", type_="foreignkey")
        if "uq_evaluation_sessions_lot_code" in uniques:
            op.drop_constraint("uq_evaluation_sessions_lot_code", "evaluation_sessions", type_="unique")

        columns = {column["name"] for column in inspector.get_columns("evaluation_sessions")}
        for column_name in (
            "custom_item_name",
            "model_id",
            "brand_id",
            "category_id",
            "lot_label",
            "lot_code",
        ):
            if column_name in columns:
                op.drop_column("evaluation_sessions", column_name)

