"""add activities task_id index

Revision ID: 5bd33703fc6e
Revises: 45e1a1da9f8a
Create Date: 2026-12-06 18:22:57.676885

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '5bd33703fc6e'
down_revision: Union[str, Sequence[str], None] = '45e1a1da9f8a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(op.f('ix_activities_task_id'), 'activities', ['task_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_activities_task_id'), table_name='activities')
