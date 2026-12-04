from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.helpers import record_activity
from app.core.database import get_db
from app.models import Comment, Member, Project, Task
from app.models.entities import utc_now
from app.schemas import CommentCreate, CommentOut, TaskCreate, TaskOut, TaskPriority, TaskStatus, TaskUpdate
from app.seed import DEFAULT_OWNER_ID, make_id, offset_iso_date

router = APIRouter(prefix="/tasks", tags=["Tasks"])

STATUS_LABELS = {
    "todo": "To Do",
    "in_progress": "In Progress",
    "review": "Review",
    "done": "Done",
}


@router.get("", response_model=list[TaskOut])
def list_tasks(
    project_id: str | None = Query(default=None, alias="projectId"),
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Task]:
    stmt = select(Task).options(selectinload(Task.comments)).order_by(Task.created_at.desc())
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    if task_status:
        stmt = stmt.where(Task.status == task_status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Task.title.ilike(pattern), Task.description.ilike(pattern)))
    return list(db.scalars(stmt))


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)) -> Task:
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    assignee_id = payload.assignee_id or DEFAULT_OWNER_ID
    if assignee_id and db.get(Member, assignee_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignee not found.")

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
    db.add(task)
    record_activity(
        db,
        activity_type="create",
        project_id=task.project_id,
        task_id=task.id,
        message="created a new task",
        detail=task.title,
    )
    db.commit()
    db.refresh(task)
    return task


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
) -> Task:
    task = db.scalar(select(Task).options(selectinload(Task.comments)).where(Task.id == task_id))
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

    if payload.project_id is not None:
        if db.get(Project, payload.project_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
        task.project_id = payload.project_id

    if payload.assignee_id is not None:
        if payload.assignee_id != "" and db.get(Member, payload.assignee_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignee not found.")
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
        record_activity(
            db,
            activity_type="complete" if is_complete else "status",
            project_id=task.project_id,
            task_id=task.id,
            message="completed a task"
            if is_complete
            else f"updated task status to {STATUS_LABELS.get(payload.status, payload.status)}",
            detail=task.title,
        )

    db.commit()
    db.refresh(task)
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: str, db: Session = Depends(get_db)) -> Response:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

    proj_id = task.project_id
    title = task.title
    db.delete(task)
    record_activity(
        db,
        activity_type="update",
        project_id=proj_id,
        task_id=None,
        message="deleted a task",
        detail=title,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{task_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    task_id: str,
    payload: CommentCreate,
    db: Session = Depends(get_db),
) -> Comment:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")

    author_id = payload.author_id or DEFAULT_OWNER_ID
    if author_id and db.get(Member, author_id) is None:
        author_id = DEFAULT_OWNER_ID

    comment = Comment(
        id=make_id("c"),
        task_id=task_id,
        author_id=author_id,
        text=payload.text,
    )
    db.add(comment)
    record_activity(
        db,
        activity_type="comment",
        actor_id=author_id,
        project_id=task.project_id,
        task_id=task.id,
        message="commented on a task",
        comment_text=payload.text,
        detail=task.title,
    )
    db.commit()
    db.refresh(comment)
    return comment
