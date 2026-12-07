"""add workspace invitations

Revision ID: 45e1a1da9f8a
Revises: 8bc99d28ce4b
Create Date: 2026-12-06 17:30:12.999719

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '45e1a1da9f8a'
down_revision: Union[str, Sequence[str], None] = '8bc99d28ce4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'workspace_invitations',
        sa.Column('id', sa.String(length=64), nullable=False),
        sa.Column('workspace_id', sa.String(length=64), nullable=False),
        sa.Column('inviter_member_id', sa.String(length=64), nullable=True),
        sa.Column('invited_email', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('token_hash', sa.String(length=128), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['inviter_member_id'], ['members.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_workspace_invitations_expires_at'), 'workspace_invitations', ['expires_at'], unique=False)
    op.create_index(op.f('ix_workspace_invitations_invited_email'), 'workspace_invitations', ['invited_email'], unique=False)
    op.create_index(op.f('ix_workspace_invitations_inviter_member_id'), 'workspace_invitations', ['inviter_member_id'], unique=False)
    op.create_index(op.f('ix_workspace_invitations_token_hash'), 'workspace_invitations', ['token_hash'], unique=True)
    op.create_index(op.f('ix_workspace_invitations_workspace_id'), 'workspace_invitations', ['workspace_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_workspace_invitations_workspace_id'), table_name='workspace_invitations')
    op.drop_index(op.f('ix_workspace_invitations_token_hash'), table_name='workspace_invitations')
    op.drop_index(op.f('ix_workspace_invitations_inviter_member_id'), table_name='workspace_invitations')
    op.drop_index(op.f('ix_workspace_invitations_invited_email'), table_name='workspace_invitations')
    op.drop_index(op.f('ix_workspace_invitations_expires_at'), table_name='workspace_invitations')
    op.drop_table('workspace_invitations')
