"""add evaluation messages table

Revision ID: 26a19d9c51fb
Revises: 25cd4907d5c3
Create Date: 2025-11-01 08:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '26a19d9c51fb'
down_revision: Union[str, None] = '25cd4907d5c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'evaluation_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('sender_role', sa.String(), nullable=False),
        sa.Column('sender_tg_id', sa.BigInteger(), nullable=False),
        sa.Column('message_type', sa.String(), nullable=False, server_default='text'),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('file_id', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['session_id'], ['evaluation_sessions.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_evaluation_messages_id'), 'evaluation_messages', ['id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_evaluation_messages_id'), table_name='evaluation_messages')
    op.drop_table('evaluation_messages')

