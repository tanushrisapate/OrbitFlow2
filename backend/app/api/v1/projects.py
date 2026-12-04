from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.helpers import delete_project_notifications, record_activity, resolve_members
from app.core.database import get_db
from app.models import Project, Workspace
from app.schemas import ProjectCreate, ProjectOut, ProjectUpdate
from app.seed import make_id, offset_iso_date

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    db: Session = Depends(get_db),
) -> list[Project]:
    stmt = select(Project).options(selectinload(Project.members)).order_by(Project.created_at.desc())
    if workspace_id:
        stmt = stmt.where(Project.workspace_id == workspace_id)
    return list(db.scalars(stmt))


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    ws = db.get(Workspace, payload.workspace_id)
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    members = resolve_members(db, payload.member_ids, fallback_default=True)
    project = Project(
        id=make_id("proj"),
        workspace_id=payload.workspace_id,
        name=payload.name,
        description=payload.description.strip() or "Project plan and milestones.",
        due_date=offset_iso_date(14) if payload.due_date is None else payload.due_date,
        symbol=payload.symbol,
        variant=payload.variant,
        members=members,
    )
    db.add(project)
    record_activity(
        db,
        activity_type="create",
        project_id=project.id,
        message="created a new project",
        detail=project.name,
    )
    db.commit()
    db.refresh(project)
    return project


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
) -> Project:
    project = db.scalar(
        select(Project).options(selectinload(Project.members)).where(Project.id == project_id)
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    if payload.workspace_id is not None:
        if db.get(Workspace, payload.workspace_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")
        project.workspace_id = payload.workspace_id
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description.strip()
    if payload.due_date is not None:
        project.due_date = payload.due_date
    if payload.symbol is not None:
        project.symbol = payload.symbol
    if payload.variant is not None:
        project.variant = payload.variant
    if payload.member_ids is not None:
        project.members = resolve_members(db, payload.member_ids)

    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, db: Session = Depends(get_db)) -> Response:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")

    delete_project_notifications(db, {project_id})
    proj_name = project.name
    db.delete(project)
    record_activity(
        db,
        activity_type="update",
        message="deleted project",
        detail=proj_name,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
