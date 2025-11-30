"""Add item evaluation system tables

Revision ID: a1b2c3d4e5f6
Revises: 7b32ac4b3b4a
Create Date: 2025-11-19 10:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '7b32ac4b3b4a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Таблица item_templates
    op.create_table(
        'item_templates',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('object_id', sa.String(length=36), nullable=False),
        sa.Column('schema_version', sa.String(length=10), nullable=False, server_default='2.0'),
        sa.Column('category_path', sa.String(length=500), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('is_typical_template', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('template_data', sa.JSON(), nullable=False),
        sa.Column('base_price_rub', sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column('model', sa.String(length=255), nullable=True),
        sa.Column('brand', sa.String(length=255), nullable=True),
        sa.Column('file_path', sa.String(length=500), nullable=True),
        sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('object_id')
    )
    op.create_index('ix_item_templates_object_id', 'item_templates', ['object_id'], unique=False)
    op.create_index('idx_item_template_category_typical', 'item_templates', ['category_path', 'is_typical_template'], unique=False)

    # Таблица devices
    op.create_table(
        'devices',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('template_id', sa.Integer(), nullable=False),
        sa.Column('template_object_id', sa.String(length=36), nullable=False),
        sa.Column('category_path', sa.String(length=500), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('serial_or_imei', sa.String(length=100), nullable=True),
        sa.Column('device_data', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['template_id'], ['item_templates.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_devices_template_object_id', 'devices', ['template_object_id'], unique=False)

    # Таблица item_evaluations
    op.create_table(
        'item_evaluations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('device_id', sa.Integer(), nullable=False),
        sa.Column('template_id', sa.Integer(), nullable=False),
        sa.Column('template_object_id', sa.String(length=36), nullable=False),
        sa.Column('evaluator_id', sa.Integer(), nullable=True),
        sa.Column('base_price_rub', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('final_price_rub', sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column('total_percent', sa.Numeric(precision=6, scale=2), nullable=False, server_default='0'),
        sa.Column('total_fixed', sa.Numeric(precision=12, scale=2), nullable=False, server_default='0'),
        sa.Column('raw_result_json', sa.JSON(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['device_id'], ['devices.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['template_id'], ['item_templates.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['evaluator_id'], ['users.u_id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_item_evaluations_template_object_id', 'item_evaluations', ['template_object_id'], unique=False)
    op.create_index('idx_item_evaluation_template_object', 'item_evaluations', ['template_object_id'], unique=False)
    op.create_index('idx_item_evaluation_created', 'item_evaluations', ['created_at'], unique=False)

    # Таблица template_stats
    op.create_table(
        'template_stats',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('template_object_id', sa.String(length=36), nullable=False),
        sa.Column('avg_final_price_rub', sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column('median_final_price_rub', sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column('count_evaluations', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('recommended_base_price_rub', sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column('common_options_json', sa.JSON(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('template_object_id')
    )
    op.create_index('ix_template_stats_template_object_id', 'template_stats', ['template_object_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_template_stats_template_object_id', table_name='template_stats')
    op.drop_table('template_stats')
    op.drop_index('idx_item_evaluation_created', table_name='item_evaluations')
    op.drop_index('idx_item_evaluation_template_object', table_name='item_evaluations')
    op.drop_index('ix_item_evaluations_template_object_id', table_name='item_evaluations')
    op.drop_table('item_evaluations')
    op.drop_index('ix_devices_template_object_id', table_name='devices')
    op.drop_table('devices')
    op.drop_index('idx_item_template_category_typical', table_name='item_templates')
    op.drop_index('ix_item_templates_object_id', table_name='item_templates')
    op.drop_table('item_templates')

