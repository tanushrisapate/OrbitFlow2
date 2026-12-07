"""scope activities per workspace

Revision ID: 8bc99d28ce4b
Revises: 33ad0be21921
Create Date: 2026-12-06 17:11:09.243855

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '8bc99d28ce4b'
down_revision: Union[str, Sequence[str], None] = '33ad0be21921'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('activities', sa.Column('workspace_id', sa.String(length=64), nullable=True))

    # Deterministically backfill workspace_id only for activities linked to an existing project.
    # Never assign an arbitrary workspace to historical projectless or orphaned rows.
    op.execute(
        """
        UPDATE activities
        SET workspace_id = (
            SELECT p.workspace_id
            FROM projects p
            WHERE p.id = activities.project_id
        )
        WHERE workspace_id IS NULL
          AND project_id IS NOT NULL
          AND EXISTS (SELECT 1 FROM projects p WHERE p.id = activities.project_id)
        """
    )

    # Preserve historical activity rows while ensuring orphaned references cannot block FK creation.
    op.execute(
        """
        UPDATE activities
        SET project_id = NULL
        WHERE project_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM projects p WHERE p.id = activities.project_id)
        """
    )
    op.execute(
        """
        UPDATE activities
        SET task_id = NULL
        WHERE task_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = activities.task_id)
        """
    )
    op.execute(
        """
        UPDATE activities
        SET actor_id = NULL
        WHERE actor_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM members m WHERE m.id = activities.actor_id)
        """
    )

    with op.batch_alter_table('activities', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_activities_workspace_id'), ['workspace_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_activities_actor_id_members',
            'members',
            ['actor_id'],
            ['id'],
            ondelete='SET NULL',
        )
        batch_op.create_foreign_key(
            'fk_activities_workspace_id_workspaces',
            'workspaces',
            ['workspace_id'],
            ['id'],
            ondelete='CASCADE',
        )
        batch_op.create_foreign_key(
            'fk_activities_project_id_projects',
            'projects',
            ['project_id'],
            ['id'],
            ondelete='CASCADE',
        )
        batch_op.create_foreign_key(
            'fk_activities_task_id_tasks',
            'tasks',
            ['task_id'],
            ['id'],
            ondelete='SET NULL',
        )


def downgrade() -> None:
    with op.batch_alter_table('activities', schema=None) as batch_op:
        batch_op.drop_constraint('fk_activities_task_id_tasks', type_='foreignkey')
        batch_op.drop_constraint('fk_activities_project_id_projects', type_='foreignkey')
        batch_op.drop_constraint('fk_activities_workspace_id_workspaces', type_='foreignkey')
        batch_op.drop_constraint('fk_activities_actor_id_members', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_activities_workspace_id'))
        batch_op.drop_column('workspace_id')
