"""add_google_oauth_fields_to_users

Revision ID: b1f6f7249103
Revises: 7632f53626d1
Create Date: 2026-12-08 14:36:06.083962

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b1f6f7249103'
down_revision: Union[str, Sequence[str], None] = '7632f53626d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if 'users' not in inspector.get_table_names():
        return

    existing_columns = {col['name'] for col in inspector.get_columns('users')}
    existing_indexes = {idx['name'] for idx in inspector.get_indexes('users')}
    index_name = op.f('ix_users_google_sub')

    with op.batch_alter_table('users') as batch_op:
        if 'google_sub' not in existing_columns:
            batch_op.add_column(sa.Column('google_sub', sa.String(length=255), nullable=True))
        batch_op.alter_column(
            'password_hash',
            existing_type=sa.VARCHAR(length=255),
            nullable=True,
        )
        if index_name not in existing_indexes:
            batch_op.create_index(index_name, ['google_sub'], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if 'users' not in inspector.get_table_names():
        return

    existing_columns = {col['name'] for col in inspector.get_columns('users')}
    existing_indexes = {idx['name'] for idx in inspector.get_indexes('users')}
    index_name = op.f('ix_users_google_sub')

    with op.batch_alter_table('users') as batch_op:
        if index_name in existing_indexes:
            batch_op.drop_index(index_name)
        batch_op.alter_column(
            'password_hash',
            existing_type=sa.VARCHAR(length=255),
            nullable=False,
        )
        if 'google_sub' in existing_columns:
            batch_op.drop_column('google_sub')
