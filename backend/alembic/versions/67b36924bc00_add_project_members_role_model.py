"""add project_members role model

Revision ID: 67b36924bc00
Revises: 4389ab295fa5
Create Date: 2026-12-05 14:53:38.855997

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '67b36924bc00'
down_revision: Union[str, Sequence[str], None] = '4389ab295fa5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('project_members', sa.Column('id', sa.String(length=64), nullable=True))
    op.add_column(
        'project_members',
        sa.Column('role', sa.String(length=20), nullable=False, server_default='Member'),
    )
    op.add_column(
        'project_members',
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text('CURRENT_TIMESTAMP'),
        ),
    )

    bind = op.get_bind()
    # Ensure every existing project includes its parent workspace owner
    op.execute(
        """
        INSERT INTO project_members (project_id, member_id, role)
        SELECT p.id, w.owner_id, 'Owner'
        FROM projects p
        JOIN workspaces w ON w.id = p.workspace_id
        WHERE w.owner_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM project_members pm
              WHERE pm.project_id = p.id AND pm.member_id = w.owner_id
          )
        """
    )

    if bind.dialect.name == 'postgresql':
        op.execute(
            """
            UPDATE project_members
            SET id = 'pm-' || substr(md5(project_id || ':' || member_id), 1, 10)
            WHERE id IS NULL
            """
        )
    else:
        rows = bind.execute(sa.text("SELECT project_id, member_id FROM project_members WHERE id IS NULL")).fetchall()
        for idx, (pid, mid) in enumerate(rows, start=1):
            bind.execute(
                sa.text("UPDATE project_members SET id = :id WHERE project_id = :pid AND member_id = :mid"),
                {"id": f"pm-mig-{idx}", "pid": pid, "mid": mid},
            )

    # Backfill project roles from workspace ownership/roles without overwriting explicit Owner
    op.execute(
        """
        UPDATE project_members
        SET role = 'Owner'
        WHERE EXISTS (
            SELECT 1
            FROM projects p
            JOIN workspaces w ON w.id = p.workspace_id
            WHERE p.id = project_members.project_id
              AND w.owner_id = project_members.member_id
        )
        """
    )
    op.execute(
        """
        UPDATE project_members
        SET role = 'Admin'
        WHERE role != 'Owner'
          AND EXISTS (
              SELECT 1
              FROM projects p
              JOIN workspace_members wm ON wm.workspace_id = p.workspace_id
              WHERE p.id = project_members.project_id
                AND wm.member_id = project_members.member_id
                AND wm.role = 'Admin'
          )
        """
    )

    op.alter_column('project_members', 'id', existing_type=sa.String(length=64), nullable=False)

    pk_info = sa.inspect(bind).get_pk_constraint('project_members')
    pk_name = pk_info.get('name') if pk_info else None
    if pk_name:
        op.drop_constraint(pk_name, 'project_members', type_='primary')
    op.create_primary_key('pk_project_members', 'project_members', ['id'])

    op.create_index(op.f('ix_project_members_member_id'), 'project_members', ['member_id'], unique=False)
    op.create_index(op.f('ix_project_members_project_id'), 'project_members', ['project_id'], unique=False)
    op.create_unique_constraint('uq_project_members_project_member', 'project_members', ['project_id', 'member_id'])


def downgrade() -> None:
    op.drop_constraint('uq_project_members_project_member', 'project_members', type_='unique')
    op.drop_index(op.f('ix_project_members_project_id'), table_name='project_members')
    op.drop_index(op.f('ix_project_members_member_id'), table_name='project_members')
    op.drop_constraint('pk_project_members', 'project_members', type_='primary')
    op.create_primary_key('project_members_pkey', 'project_members', ['project_id', 'member_id'])
    op.drop_column('project_members', 'created_at')
    op.drop_column('project_members', 'role')
    op.drop_column('project_members', 'id')
