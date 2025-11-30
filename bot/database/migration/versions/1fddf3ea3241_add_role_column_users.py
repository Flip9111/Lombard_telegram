"""add role column to users

Revision ID: 1fddf3ea3241
Revises: dc1011446f0c
Create Date: 2025-11-01 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1fddf3ea3241'
down_revision: Union[str, None] = 'dc1011446f0c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('role', sa.String(), nullable=False, server_default='user')
    )


def downgrade() -> None:
    op.drop_column('users', 'role')

