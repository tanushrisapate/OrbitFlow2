"""add workspace owner and member roles

Revision ID: bfc96ce74caf
Revises: 8fe1746af005
Create Date: 2026-12-04 22:07:17.638835

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'bfc96ce74caf'
down_revision: Union[str, Sequence[str], None] = '8fe1746af005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'workspace_members',
        sa.Column('role', sa.String(length=20), nullable=False, server_default='Member'),
    )
    op.add_column(
        'workspace_members',
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('CURRENT_TIMESTAMP'),
        ),
    )
    op.add_column('workspaces', sa.Column('owner_id', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_workspaces_owner_id'), 'workspaces', ['owner_id'], unique=False)
    op.create_foreign_key(
        'fk_workspaces_owner_id_members',
        'workspaces',
        'members',
        ['owner_id'],
        ['id'],
        ondelete='SET NULL',
    )

    # Backfill owner_id and per-workspace roles for existing demo/seeded data
    op.execute(
        """
        UPDATE workspaces
        SET owner_id = 'm-ts'
        WHERE EXISTS (
            SELECT 1 FROM workspace_members wm
            WHERE wm.workspace_id = workspaces.id AND wm.member_id = 'm-ts'
        )
        """
    )
    op.execute(
        """
        UPDATE workspaces
        SET owner_id = (
            SELECT wm.member_id
            FROM workspace_members wm
            WHERE wm.workspace_id = workspaces.id
            ORDER BY wm.member_id ASC
            LIMIT 1
        )
        WHERE owner_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE workspace_members
        SET role = 'Owner'
        WHERE EXISTS (
            SELECT 1 FROM workspaces w
            WHERE w.id = workspace_members.workspace_id
              AND w.owner_id = workspace_members.member_id
        )
        """
    )
    op.execute(
        """
        UPDATE workspace_members
        SET role = 'Admin'
        WHERE role != 'Owner'
          AND EXISTS (
              SELECT 1 FROM members m
              WHERE m.id = workspace_members.member_id
                AND m.role = 'Admin'
          )
        """
    )


def downgrade() -> None:
    op.drop_constraint('fk_workspaces_owner_id_members', 'workspaces', type_='foreignkey')
    op.drop_index(op.f('ix_workspaces_owner_id'), table_name='workspaces')
    op.drop_column('workspaces', 'owner_id')
    op.drop_column('workspace_members', 'created_at')
    op.drop_column('workspace_members', 'role')
