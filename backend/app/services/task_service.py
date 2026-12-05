from datetime import date
from typing import Literal

from app.core.exceptions import ForbiddenError, NotFoundError
from app.models import Comment, Project, Task
from app.models.entities import utc_now
from app.repositories import CommentRepository, MemberRepository, ProjectRepository, TaskRepository
from app.schemas import CommentCreate, TaskCreate, TaskPriority, TaskStatus, TaskUpdate
from app.seed import DEFAULT_OWNER_ID, make_id, offset_iso_date
from app.services.activity_service import ActivityService
from app.services.authorization_service import (
    PROJECT_MANAGE_ROLES,
    PROJECT_TASK_WRITE_ROLES,
    AuthorizationService,
)

TaskSortBy = Literal["recent", "dueDate", "priority", "title"]
SortOrder = Literal["asc", "desc"]

STATUS_LABELS = {
    "todo": "To Do",
    "in_progress": "In Progress",
    "review": "Review",
    "done": "Done",
}

PRIORITY_WEIGHT = {
    "high": 3,
    "medium": 2,
    "low": 1,
}


def is_task_overdue(task: Task, today_str: str | None = None) -> bool:
    """Return True when an unfinished task has a due date strictly before today."""
    if not task.due_date or task.status == "done":
        return False
    ref_day = today_str or date.today().isoformat()
    return task.due_date < ref_day


class TaskService:
    """Business logic for Task CRUD, status transitions, filtering, sorting, and comments."""

    def __init__(
        self,
        task_repo: TaskRepository,
        project_repo: ProjectRepository,
        member_repo: MemberRepository,
        comment_repo: CommentRepository,
        activity_service: ActivityService,
        authz: AuthorizationService | None = None,
    ) -> None:
        self.task_repo = task_repo
        self.project_repo = project_repo
        self.member_repo = member_repo
        self.comment_repo = comment_repo
        self.activity_service = activity_service
        self.authz = authz

    def list_tasks(
        self,
        *,
        project_id: str | None = None,
        task_status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        assignee_id: str | None = None,
        overdue: bool | None = None,
        q: str | None = None,
        sort_by: TaskSortBy = "recent",
        sort_order: SortOrder = "desc",
        actor_member_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Task]:
        """Filter, search, sort, and optionally paginate accessible tasks."""
        items, _ = self.list_tasks_paginated(
            project_id=project_id,
            task_status=task_status,
            priority=priority,
            assignee_id=assignee_id,
            overdue=overdue,
            q=q,
            sort_by=sort_by,
            sort_order=sort_order,
            actor_member_id=actor_member_id,
            limit=limit,
            offset=offset,
        )
        return items

    def list_tasks_paginated(
        self,
        *,
        project_id: str | None = None,
        task_status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        assignee_id: str | None = None,
        overdue: bool | None = None,
        q: str | None = None,
        sort_by: TaskSortBy = "recent",
        sort_order: SortOrder = "desc",
        actor_member_id: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[Task], int]:
        """Filter, search, and sort accessible tasks with total matching count."""
        project_ids: set[str] | None = None
        if actor_member_id is not None and self.authz is not None:
            if project_id is not None:
                self.authz.require_project_access(project_id, actor_member_id)
            else:
                project_ids = self.authz.get_accessible_project_ids(actor_member_id)

        tasks = self.task_repo.list_all(
            project_id=project_id,
            project_ids=project_ids,
            status=task_status,
            priority=priority,
            assignee_id=assignee_id,
            q=q,
        )

        if overdue is not None:
            today_str = date.today().isoformat()
            tasks = [t for t in tasks if is_task_overdue(t, today_str) is overdue]

        reverse = sort_order == "desc"
        if sort_by == "priority":
            tasks.sort(key=lambda t: PRIORITY_WEIGHT.get(t.priority, 0), reverse=reverse)
        elif sort_by == "dueDate":
            with_due = sorted(
                [t for t in tasks if t.due_date], key=lambda t: t.due_date, reverse=reverse
            )
            without_due = [t for t in tasks if not t.due_date]
            tasks = with_due + without_due
        elif sort_by == "title":
            tasks.sort(key=lambda t: t.title.lower(), reverse=reverse)
        else:
            tasks.sort(key=lambda t: t.created_at, reverse=reverse)

        total = len(tasks)
        end = offset + limit if limit is not None else None
        return tasks[offset:end], total

    def get_task(self, task_id: str, *, actor_member_id: str | None = None) -> Task:
        if actor_member_id is not None and self.authz is not None:
            task, _ = self.authz.require_task_access(
                task_id, actor_member_id, with_comments=True
            )
            return task
        task = self.task_repo.get_by_id(task_id, with_comments=True)
        if task is None:
            raise NotFoundError("Task not found.")
        return task

    def list_task_comments(
        self, task_id: str, *, actor_member_id: str | None = None
    ) -> list[Comment]:
        if actor_member_id is not None and self.authz is not None:
            self.authz.require_task_access(task_id, actor_member_id)
        elif self.task_repo.get_by_id(task_id) is None:
            raise NotFoundError("Task not found.")
        return self.comment_repo.list_by_task(task_id)

    def _actor_name(self, actor_id: str | None) -> str:
        if hasattr(self.activity_service, "get_actor_name"):
            return self.activity_service.get_actor_name(actor_id)
        member = self.member_repo.get_by_id(actor_id) if actor_id else None
        return member.name if member is not None else "A teammate"

    def _notify_recipients(
        self,
        *,
        recipient_ids: list[str | None],
        actor_id: str | None,
        title: str,
        project_id: str | None,
    ) -> None:
        if hasattr(self.activity_service, "notify_recipients"):
            self.activity_service.notify_recipients(
                recipient_ids=recipient_ids,
                actor_id=actor_id,
                title=title,
                target_tab="tasks",
                project_id=project_id,
            )

    def _task_participant_ids(self, task: Task) -> list[str | None]:
        recipients: list[str | None] = [task.assignee_id]
        project = self.project_repo.get_by_id(task.project_id, with_members=True)
        if project is not None:
            recipients.extend(getattr(project, "member_ids", []) or [])
            workspace = getattr(project, "workspace", None)
            if workspace is not None:
                recipients.append(workspace.owner_id)
        return recipients

    def _ensure_assignee_in_workspace(
        self, project: Project, assignee_id: str | None
    ) -> None:
        if not assignee_id or self.authz is None:
            return
        if self.authz.workspace_repo.get_membership(project.workspace_id, assignee_id) is None:
            raise ForbiddenError("Assignee does not belong to this workspace.")

    def create_task(
        self, payload: TaskCreate, *, actor_member_id: str | None = None
    ) -> Task:
        """Create a task with project membership/write-role and assignee validation."""
        if actor_member_id is not None and self.authz is not None:
            project = self.authz.require_project_access(
                payload.project_id,
                actor_member_id,
                allowed_roles=PROJECT_TASK_WRITE_ROLES,
            )
        else:
            project = self.project_repo.get_by_id(payload.project_id)
            if project is None:
                raise NotFoundError("Project not found.")

        assignee_id = payload.assignee_id or actor_member_id or DEFAULT_OWNER_ID
        if assignee_id and self.member_repo.get_by_id(assignee_id) is None:
            raise NotFoundError("Assignee not found.")
        if actor_member_id is not None:
            self._ensure_assignee_in_workspace(project, assignee_id)

        actor_id = actor_member_id or DEFAULT_OWNER_ID
        task = Task(
            id=make_id("task"),
            project_id=payload.project_id,
            title=payload.title,
            description=payload.description.strip(),
            status=payload.status,
            priority=payload.priority,
            due_date=offset_iso_date(7) if payload.due_date is None else payload.due_date,
            assignee_id=assignee_id,
            completed_at=utc_now() if payload.status == "done" else None,
        )
        self.task_repo.add(task)
        self.activity_service.record_activity(
            activity_type="create",
            actor_id=actor_id,
            project_id=task.project_id,
            task_id=task.id,
            message="created a new task",
            detail=task.title,
        )
        if task.assignee_id and task.assignee_id != actor_id:
            actor_name = self._actor_name(actor_id)
            self._notify_recipients(
                recipient_ids=[task.assignee_id],
                actor_id=actor_id,
                title=f'{actor_name} assigned you to "{task.title}"',
                project_id=task.project_id,
            )
        self.task_repo.commit()
        self.task_repo.refresh(task)
        return task

    def update_task(
        self,
        task_id: str,
        payload: TaskUpdate,
        *,
        actor_member_id: str | None = None,
    ) -> Task:
        """Update task attributes, validate relations, and track status completion."""
        if actor_member_id is not None and self.authz is not None:
            task, project = self.authz.require_task_access(
                task_id,
                actor_member_id,
                allowed_roles=PROJECT_TASK_WRITE_ROLES,
                with_comments=True,
            )
        else:
            task = self.task_repo.get_by_id(task_id, with_comments=True)
            if task is None:
                raise NotFoundError("Task not found.")
            project = self.project_repo.get_by_id(task.project_id)

        actor_id = actor_member_id or DEFAULT_OWNER_ID
        previous_assignee_id = task.assignee_id
        previous_status = task.status

        if payload.project_id is not None:
            if actor_member_id is not None and self.authz is not None:
                project = self.authz.require_project_access(
                    payload.project_id,
                    actor_member_id,
                    allowed_roles=PROJECT_TASK_WRITE_ROLES,
                )
            else:
                project = self.project_repo.get_by_id(payload.project_id)
                if project is None:
                    raise NotFoundError("Project not found.")
            task.project_id = payload.project_id

        if payload.assignee_id is not None:
            if payload.assignee_id != "" and self.member_repo.get_by_id(payload.assignee_id) is None:
                raise NotFoundError("Assignee not found.")
            if actor_member_id is not None and project is not None and payload.assignee_id:
                self._ensure_assignee_in_workspace(project, payload.assignee_id)
            task.assignee_id = payload.assignee_id or None

        if payload.title is not None:
            task.title = payload.title
        if payload.description is not None:
            task.description = payload.description.strip()
        if payload.priority is not None:
            task.priority = payload.priority
        if payload.due_date is not None:
            task.due_date = payload.due_date

        actor_name: str | None = None
        if (
            payload.assignee_id is not None
            and task.assignee_id
            and task.assignee_id != previous_assignee_id
            and task.assignee_id != actor_id
        ):
            actor_name = self._actor_name(actor_id)
            self._notify_recipients(
                recipient_ids=[task.assignee_id],
                actor_id=actor_id,
                title=f'{actor_name} assigned you to "{task.title}"',
                project_id=task.project_id,
            )

        if payload.status is not None and payload.status != previous_status:
            task.status = payload.status
            is_complete = payload.status == "done"
            task.completed_at = utc_now() if is_complete else None
            self.activity_service.record_activity(
                activity_type="complete" if is_complete else "status",
                actor_id=actor_id,
                project_id=task.project_id,
                task_id=task.id,
                message="completed a task"
                if is_complete
                else f"updated task status to {STATUS_LABELS.get(payload.status, payload.status)}",
                detail=task.title,
            )
            actor_name = actor_name or self._actor_name(actor_id)
            status_title = (
                f'{actor_name} completed "{task.title}"'
                if is_complete
                else f'{actor_name} moved "{task.title}" to {STATUS_LABELS.get(payload.status, payload.status)}'
            )
            self._notify_recipients(
                recipient_ids=self._task_participant_ids(task),
                actor_id=actor_id,
                title=status_title,
                project_id=task.project_id,
            )

        self.task_repo.commit()
        self.task_repo.refresh(task)
        return task

    def delete_task(
        self, task_id: str, *, actor_member_id: str | None = None
    ) -> None:
        """Delete a task (Project Owner/Admin only) and log deletion activity."""
        if actor_member_id is not None and self.authz is not None:
            task, _ = self.authz.require_task_access(
                task_id, actor_member_id, allowed_roles=PROJECT_MANAGE_ROLES
            )
        else:
            task = self.task_repo.get_by_id(task_id)
            if task is None:
                raise NotFoundError("Task not found.")

        proj_id = task.project_id
        title = task.title
        self.task_repo.delete(task)
        self.activity_service.record_activity(
            activity_type="update",
            actor_id=actor_member_id or DEFAULT_OWNER_ID,
            project_id=proj_id,
            task_id=None,
            message="deleted a task",
            detail=title,
        )
        self.task_repo.commit()

    def add_task_comment(
        self,
        task_id: str,
        payload: CommentCreate,
        *,
        actor_member_id: str | None = None,
    ) -> Comment:
        """Add a comment to a task and record a comment activity."""
        if actor_member_id is not None and self.authz is not None:
            task, project = self.authz.require_task_access(
                task_id, actor_member_id, allowed_roles=PROJECT_TASK_WRITE_ROLES
            )
        else:
            task = self.task_repo.get_by_id(task_id)
            if task is None:
                raise NotFoundError("Task not found.")
            project = self.project_repo.get_by_id(task.project_id)

        if payload.author_id is not None:
            if self.member_repo.get_by_id(payload.author_id) is None:
                raise NotFoundError("Author not found.")
            if (
                actor_member_id is not None
                and payload.author_id != actor_member_id
                and self.authz is not None
                and project is not None
                and self.authz.workspace_repo.get_membership(
                    project.workspace_id, payload.author_id
                )
                is None
            ):
                author_ws = self.authz.workspace_repo.list_workspace_ids_for_member(
                    payload.author_id
                )
                linked_user = (
                    self.authz.user_repo.get_by_member_id(payload.author_id)
                    if self.authz.user_repo is not None
                    else None
                )
                if author_ws or linked_user is not None:
                    raise ForbiddenError(
                        "Cannot attribute comment to a member outside this workspace."
                    )
            author_id = payload.author_id
        else:
            author_id = actor_member_id or DEFAULT_OWNER_ID

        comment = Comment(
            id=make_id("c"),
            task_id=task_id,
            author_id=author_id,
            text=payload.text,
        )
        self.comment_repo.add(comment)
        self.activity_service.record_activity(
            activity_type="comment",
            actor_id=author_id,
            project_id=task.project_id,
            task_id=task_id,
            message="commented on a task",
            comment_text=payload.text,
            detail=task.title,
        )
        author_name = self._actor_name(author_id)
        self._notify_recipients(
            recipient_ids=self._task_participant_ids(task),
            actor_id=author_id,
            title=f'{author_name} commented on "{task.title}"',
            project_id=task.project_id,
        )
        self.comment_repo.commit()
        self.comment_repo.refresh(comment)
        return comment
