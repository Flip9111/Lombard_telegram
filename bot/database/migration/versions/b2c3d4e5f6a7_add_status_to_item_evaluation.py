"""Add status to item_evaluation

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2025-11-19 18:00:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Добавляем поле status в item_evaluations
    # Возможные значения: 'completed', 'cancelled', 'rejected'
    op.add_column(
        'item_evaluations',
        sa.Column(
            'status',
            sa.String(length=20),
            nullable=False,
            server_default='completed'
        )
    )
    
    # Добавляем индекс для быстрого поиска по статусу
    op.create_index(
        'idx_item_evaluation_status',
        'item_evaluations',
        ['status'],
        unique=False
    )
    
    # Добавляем причину отмены/отклонения (необязательное поле)
    op.add_column(
        'item_evaluations',
        sa.Column('cancellation_reason', sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_index('idx_item_evaluation_status', table_name='item_evaluations')
    op.drop_column('item_evaluations', 'cancellation_reason')
    op.drop_column('item_evaluations', 'status')

