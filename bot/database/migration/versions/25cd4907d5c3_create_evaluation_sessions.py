"""create evaluation sessions table

Revision ID: 25cd4907d5c3
Revises: 1fddf3ea3241
Create Date: 2025-11-01 00:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '25cd4907d5c3'
down_revision: Union[str, None] = '1fddf3ea3241'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'evaluation_sessions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('cashier_id', sa.Integer(), nullable=False),
        sa.Column('evaluator_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['cashier_id'], ['users.u_id'], ),
        sa.ForeignKeyConstraint(['evaluator_id'], ['users.u_id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_evaluation_sessions_id'), 'evaluation_sessions', ['id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_evaluation_sessions_id'), table_name='evaluation_sessions')
    op.drop_table('evaluation_sessions')

