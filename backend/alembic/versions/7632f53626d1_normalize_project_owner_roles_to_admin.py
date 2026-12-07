"""normalize project owner roles to admin

Revision ID: 7632f53626d1
Revises: 5bd33703fc6e
Create Date: 2026-12-07 15:55:19.516010

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7632f53626d1'
down_revision: Union[str, Sequence[str], None] = '5bd33703fc6e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE project_members
        SET role = 'Admin'
        WHERE role = 'Owner'
        """
    )


def downgrade() -> None:
    # Data normalization from legacy 'Owner' project roles to 'Admin' is intentionally non-destructive.
    pass
