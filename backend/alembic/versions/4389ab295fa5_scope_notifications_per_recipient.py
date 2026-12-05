"""scope notifications per recipient

Revision ID: 4389ab295fa5
Revises: 1c08e2044945
Create Date: 2026-12-05 14:39:59.239252

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '4389ab295fa5'
down_revision: Union[str, Sequence[str], None] = '1c08e2044945'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('notifications', sa.Column('recipient_id', sa.String(length=64), nullable=True))

    # Safely backfill existing notifications to their project's workspace owner, or default owner
    op.execute(
        """
        UPDATE notifications
        SET recipient_id = (
            SELECT w.owner_id
            FROM projects p
            JOIN workspaces w ON w.id = p.workspace_id
            WHERE p.id = notifications.project_id
              AND w.owner_id IS NOT NULL
            LIMIT 1
        )
        WHERE recipient_id IS NULL
          AND project_id IS NOT NULL
          AND project_id NOT IN ('', 'all')
        """
    )
    op.execute(
        """
        UPDATE notifications
        SET recipient_id = 'm-ts'
        WHERE recipient_id IS NULL
          AND EXISTS (SELECT 1 FROM members WHERE id = 'm-ts')
        """
    )
    op.execute(
        """
        UPDATE notifications
        SET recipient_id = (SELECT id FROM members ORDER BY id ASC LIMIT 1)
        WHERE recipient_id IS NULL
          AND EXISTS (SELECT 1 FROM members)
        """
    )
    op.execute("DELETE FROM notifications WHERE recipient_id IS NULL")

    op.alter_column('notifications', 'recipient_id', existing_type=sa.String(length=64), nullable=False)
    op.create_index(op.f('ix_notifications_recipient_id'), 'notifications', ['recipient_id'], unique=False)
    op.create_foreign_key(
        'fk_notifications_recipient_id_members',
        'notifications',
        'members',
        ['recipient_id'],
        ['id'],
        ondelete='CASCADE',
    )


def downgrade() -> None:
    op.drop_constraint('fk_notifications_recipient_id_members', 'notifications', type_='foreignkey')
    op.drop_index(op.f('ix_notifications_recipient_id'), table_name='notifications')
    op.drop_column('notifications', 'recipient_id')
