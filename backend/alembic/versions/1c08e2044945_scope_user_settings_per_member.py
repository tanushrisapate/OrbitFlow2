"""scope user_settings per member

Revision ID: 1c08e2044945
Revises: bfc96ce74caf
Create Date: 2026-12-05 14:21:13.399070

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '1c08e2044945'
down_revision: Union[str, Sequence[str], None] = 'bfc96ce74caf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('user_settings', sa.Column('member_id', sa.String(length=64), nullable=True))

    # Safely migrate existing singleton settings row(s) to their matching member.
    op.execute(
        """
        UPDATE user_settings
        SET member_id = (
            SELECT m.id
            FROM members m
            WHERE LOWER(m.email) = LOWER(user_settings.user_email)
            LIMIT 1
        )
        WHERE member_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE user_settings
        SET member_id = 'm-ts'
        WHERE member_id IS NULL
          AND EXISTS (SELECT 1 FROM members WHERE id = 'm-ts')
        """
    )
    op.execute(
        """
        UPDATE user_settings
        SET member_id = (SELECT id FROM members ORDER BY id ASC LIMIT 1)
        WHERE member_id IS NULL
          AND EXISTS (SELECT 1 FROM members)
        """
    )
    op.execute("DELETE FROM user_settings WHERE member_id IS NULL")
    op.execute(
        """
        DELETE FROM user_settings
        WHERE id NOT IN (
            SELECT MIN(id) FROM user_settings GROUP BY member_id
        )
        """
    )

    op.alter_column('user_settings', 'member_id', existing_type=sa.String(length=64), nullable=False)
    op.create_index(op.f('ix_user_settings_member_id'), 'user_settings', ['member_id'], unique=True)
    op.create_foreign_key(
        'fk_user_settings_member_id_members',
        'user_settings',
        'members',
        ['member_id'],
        ['id'],
        ondelete='CASCADE',
    )

    if op.get_bind().dialect.name == 'postgresql':
        op.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('user_settings', 'id'),
                COALESCE((SELECT MAX(id) FROM user_settings), 1),
                true
            )
            """
        )


def downgrade() -> None:
    op.drop_constraint('fk_user_settings_member_id_members', 'user_settings', type_='foreignkey')
    op.drop_index(op.f('ix_user_settings_member_id'), table_name='user_settings')
    op.drop_column('user_settings', 'member_id')
