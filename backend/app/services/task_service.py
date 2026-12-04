from datetime import date
from typing import Literal

from app.core.exceptions import NotFoundError
from app.models import Comment, Task
from app.models.entities import utc_now
from app.repositories import CommentRepository, MemberRepository, ProjectRepository, TaskRepository
from app.schemas import CommentCreate, TaskCreate, TaskPriority, TaskStatus, TaskUpdate
from app.seed import DEFAULT_OWNER_ID, make_id, offset_iso_date
from app.services.activity_service import ActivityService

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
    ) -> None:
        self.task_repo = task_repo
        self.project_repo = project_repo
        self.member_repo = member_repo
        self.comment_repo = comment_repo
        self.activity_service = activity_service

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
    ) -> list[Task]:
        """Filter, search, and sort tasks."""
        tasks = self.task_repo.list_all(
            project_id=project_id,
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

        return tasks

    def get_task(self, task_id: str) -> Task:
        task = self.task_repo.get_by_id(task_id, with_comments=True)
        if task is None:
            raise NotFoundError("Task not found.")
        return task

    def list_task_comments(self, task_id: str) -> list[Comment]:
        if self.task_repo.get_by_id(task_id) is None:
            raise NotFoundError("Task not found.")
        return self.comment_repo.list_by_task(task_id)

    def create_task(self, payload: TaskCreate) -> Task:
        """Create a task with project/assignee validation and default deadline."""
        if self.project_repo.get_by_id(payload.project_id) is None:
            raise NotFoundError("Project not found.")

        assignee_id = payload.assignee_id or DEFAULT_OWNER_ID
        if assignee_id and self.member_repo.get_by_id(assignee_id) is None:
            raise NotFoundError("Assignee not found.")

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
            project_id=task.project_id,
            task_id=task.id,
            message="created a new task",
            detail=task.title,
        )
        self.task_repo.commit()
        self.task_repo.refresh(task)
        return task

    def update_task(self, task_id: str, payload: TaskUpdate) -> Task:
        """Update task attributes, validate relations, and track status completion."""
        task = self.task_repo.get_by_id(task_id, with_comments=True)
        if task is None:
            raise NotFoundError("Task not found.")

        if payload.project_id is not None:
            if self.project_repo.get_by_id(payload.project_id) is None:
                raise NotFoundError("Project not found.")
            task.project_id = payload.project_id

        if payload.assignee_id is not None:
            if payload.assignee_id != "" and self.member_repo.get_by_id(payload.assignee_id) is None:
                raise NotFoundError("Assignee not found.")
            task.assignee_id = payload.assignee_id or None

        if payload.title is not None:
            task.title = payload.title
        if payload.description is not None:
            task.description = payload.description.strip()
        if payload.priority is not None:
            task.priority = payload.priority
        if payload.due_date is not None:
            task.due_date = payload.due_date

        if payload.status is not None and payload.status != task.status:
            task.status = payload.status
            is_complete = payload.status == "done"
            task.completed_at = utc_now() if is_complete else None
            self.activity_service.record_activity(
                activity_type="complete" if is_complete else "status",
                project_id=task.project_id,
                task_id=task.id,
                message="completed a task"
                if is_complete
                else f"updated task status to {STATUS_LABELS.get(payload.status, payload.status)}",
                detail=task.title,
            )

        self.task_repo.commit()
        self.task_repo.refresh(task)
        return task

    def delete_task(self, task_id: str) -> None:
        """Delete a task and log deletion activity."""
        task = self.task_repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError("Task not found.")

        proj_id = task.project_id
        title = task.title
        self.task_repo.delete(task)
        self.activity_service.record_activity(
            activity_type="update",
            project_id=proj_id,
            task_id=None,
            message="deleted a task",
            detail=title,
        )
        self.task_repo.commit()

    def add_task_comment(self, task_id: str, payload: CommentCreate) -> Comment:
        """Add a comment to a task and record a comment activity."""
        task = self.task_repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError("Task not found.")

        if payload.author_id is not None:
            if self.member_repo.get_by_id(payload.author_id) is None:
                raise NotFoundError("Author not found.")
            author_id = payload.author_id
        else:
            author_id = DEFAULT_OWNER_ID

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
        self.comment_repo.commit()
        self.comment_repo.refresh(comment)
        return comment
