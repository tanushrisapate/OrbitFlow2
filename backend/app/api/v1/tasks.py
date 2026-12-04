from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_task_service
from app.models import Comment, Task
from app.schemas import (
    CommentCreate,
    CommentOut,
    TaskCreate,
    TaskPriority,
    TaskResponse,
    TaskStatus,
    TaskUpdate,
)
from app.services import SortOrder, TaskService, TaskSortBy

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("", response_model=list[TaskResponse])
def list_tasks(
    project_id: str | None = Query(default=None, alias="projectId"),
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    assignee_id: str | None = Query(default=None, alias="assigneeId"),
    overdue: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    sort_by: TaskSortBy = Query(default="recent", alias="sortBy"),
    sort_order: SortOrder = Query(default="desc", alias="sortOrder"),
    service: TaskService = Depends(get_task_service),
) -> list[Task]:
    return service.list_tasks(
        project_id=project_id,
        task_status=task_status,
        priority=priority,
        assignee_id=assignee_id,
        overdue=overdue,
        q=q,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    service: TaskService = Depends(get_task_service),
) -> Task:
    return service.create_task(payload)


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
) -> Task:
    return service.get_task(task_id)


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    service: TaskService = Depends(get_task_service),
) -> Task:
    return service.update_task(task_id, payload)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: str,
    service: TaskService = Depends(get_task_service),
) -> Response:
    service.delete_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{task_id}/comments", response_model=list[CommentOut])
def list_comments(
    task_id: str,
    service: TaskService = Depends(get_task_service),
) -> list[Comment]:
    return service.list_task_comments(task_id)


@router.post("/{task_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    task_id: str,
    payload: CommentCreate,
    service: TaskService = Depends(get_task_service),
) -> Comment:
    return service.add_task_comment(task_id, payload)
