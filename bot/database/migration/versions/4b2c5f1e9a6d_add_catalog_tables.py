"""add catalog and evaluation tables

Revision ID: 4b2c5f1e9a6d
Revises: 26a19d9c51fb
Create Date: 2025-11-03 13:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4b2c5f1e9a6d'
down_revision: Union[str, None] = '26a19d9c51fb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'categories',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['parent_id'], ['categories.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name', 'parent_id', name='uq_category_name_parent')
    )
    op.create_index(op.f('ix_categories_id'), 'categories', ['id'], unique=False)

    op.create_table(
        'brands',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )
    op.create_index(op.f('ix_brands_id'), 'brands', ['id'], unique=False)

    op.create_table(
        'attribute_types',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('key', sa.String(), nullable=False),
        sa.Column('label', sa.String(), nullable=False),
        sa.Column('data_type', sa.String(), nullable=False),
        sa.Column('allowed_values', sa.JSON(), nullable=True),
        sa.Column('help_text', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key')
    )
    op.create_index(op.f('ix_attribute_types_id'), 'attribute_types', ['id'], unique=False)

    op.create_table(
        'model_attribute_templates',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('category_id', sa.Integer(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_model_attribute_templates_id'), 'model_attribute_templates', ['id'], unique=False)

    op.create_table(
        'model_attribute_template_items',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('template_id', sa.Integer(), nullable=False),
        sa.Column('attribute_type_id', sa.Integer(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('is_required', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('config', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['attribute_type_id'], ['attribute_types.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['template_id'], ['model_attribute_templates.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('template_id', 'attribute_type_id', name='uq_template_attribute_type')
    )
    op.create_index(op.f('ix_model_attribute_template_items_id'), 'model_attribute_template_items', ['id'], unique=False)

    op.create_table(
        'models',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('brand_id', sa.Integer(), nullable=False),
        sa.Column('category_id', sa.Integer(), nullable=False),
        sa.Column('model_name', sa.String(), nullable=False),
        sa.Column('base_price', sa.Numeric(12, 2), nullable=True),
        sa.Column('price_list_url', sa.String(), nullable=True),
        sa.Column('attributes_template_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['attributes_template_id'], ['model_attribute_templates.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], ),
        sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('brand_id', 'model_name', name='uq_model_brand_name')
    )
    op.create_index(op.f('ix_models_id'), 'models', ['id'], unique=False)

    op.create_table(
        'defect_types',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )
    op.create_index(op.f('ix_defect_types_id'), 'defect_types', ['id'], unique=False)

    op.create_table(
        'severity_levels',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('adjustment_type', sa.String(), nullable=False, server_default='percent'),
        sa.Column('value', sa.Numeric(12, 4), nullable=False, server_default='0'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
    )
    op.create_index(op.f('ix_severity_levels_id'), 'severity_levels', ['id'], unique=False)

    op.create_table(
        'adjustment_rules',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('condition', sa.JSON(), nullable=True),
        sa.Column('adjustment_type', sa.String(), nullable=False),
        sa.Column('value', sa.Numeric(12, 4), nullable=False),
        sa.Column('priority', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('category_id', sa.Integer(), nullable=True),
        sa.Column('model_id', sa.Integer(), nullable=True),
        sa.Column('defect_type_id', sa.Integer(), nullable=True),
        sa.Column('severity_level_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['defect_type_id'], ['defect_types.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['model_id'], ['models.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['severity_level_id'], ['severity_levels.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_adjustment_rules_id'), 'adjustment_rules', ['id'], unique=False)

    op.create_table(
        'evaluations',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('model_id', sa.Integer(), nullable=False),
        sa.Column('inspector_id', sa.Integer(), nullable=True),
        sa.Column('evaluator_role', sa.String(), nullable=True),
        sa.Column('attribute_answers', sa.JSON(), nullable=True),
        sa.Column('defect_report', sa.JSON(), nullable=True),
        sa.Column('computed_base_price', sa.Numeric(12, 2), nullable=True),
        sa.Column('total_adjustment', sa.Numeric(12, 2), nullable=True),
        sa.Column('final_price', sa.Numeric(12, 2), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['inspector_id'], ['users.u_id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['model_id'], ['models.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_evaluations_id'), 'evaluations', ['id'], unique=False)

    op.create_table(
        'change_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('entity_type', sa.String(), nullable=False),
        sa.Column('entity_id', sa.Integer(), nullable=False),
        sa.Column('change_type', sa.String(), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=True),
        sa.Column('changed_by', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['changed_by'], ['users.u_id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_change_logs_id'), 'change_logs', ['id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_change_logs_id'), table_name='change_logs')
    op.drop_table('change_logs')
    op.drop_index(op.f('ix_evaluations_id'), table_name='evaluations')
    op.drop_table('evaluations')
    op.drop_index(op.f('ix_adjustment_rules_id'), table_name='adjustment_rules')
    op.drop_table('adjustment_rules')
    op.drop_index(op.f('ix_severity_levels_id'), table_name='severity_levels')
    op.drop_table('severity_levels')
    op.drop_index(op.f('ix_defect_types_id'), table_name='defect_types')
    op.drop_table('defect_types')
    op.drop_index(op.f('ix_models_id'), table_name='models')
    op.drop_table('models')
    op.drop_index(op.f('ix_model_attribute_template_items_id'), table_name='model_attribute_template_items')
    op.drop_table('model_attribute_template_items')
    op.drop_index(op.f('ix_model_attribute_templates_id'), table_name='model_attribute_templates')
    op.drop_table('model_attribute_templates')
    op.drop_index(op.f('ix_attribute_types_id'), table_name='attribute_types')
    op.drop_table('attribute_types')
    op.drop_index(op.f('ix_brands_id'), table_name='brands')
    op.drop_table('brands')
    op.drop_index(op.f('ix_categories_id'), table_name='categories')
    op.drop_table('categories')













