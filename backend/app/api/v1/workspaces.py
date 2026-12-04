from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.helpers import delete_project_notifications, record_activity, resolve_members
from app.core.database import get_db
from app.models import Project, Workspace
from app.schemas import WorkspaceCreate, WorkspaceOut, WorkspaceUpdate
from app.seed import make_id

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(db: Session = Depends(get_db)) -> list[Workspace]:
    stmt = (
        select(Workspace)
        .options(selectinload(Workspace.members))
        .order_by(Workspace.created_at.desc())
    )
    return list(db.scalars(stmt))


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db)) -> Workspace:
    members = resolve_members(db, payload.member_ids, fallback_default=True)
    ws = Workspace(
        id=make_id("ws"),
        name=payload.name,
        description=payload.description.strip() or "Team collaboration workspace.",
        theme_id=payload.theme_id,
        members=members,
    )
    db.add(ws)
    record_activity(
        db,
        activity_type="create",
        message="created a new workspace",
        detail=ws.name,
    )
    db.commit()
    db.refresh(ws)
    return ws


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(
    workspace_id: str,
    payload: WorkspaceUpdate,
    db: Session = Depends(get_db),
) -> Workspace:
    ws = db.scalar(
        select(Workspace).options(selectinload(Workspace.members)).where(Workspace.id == workspace_id)
    )
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    if payload.name is not None:
        ws.name = payload.name
    if payload.description is not None:
        ws.description = payload.description.strip()
    if payload.theme_id is not None:
        ws.theme_id = payload.theme_id
    if payload.member_ids is not None:
        ws.members = resolve_members(db, payload.member_ids)

    db.commit()
    db.refresh(ws)
    return ws


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace_id: str, db: Session = Depends(get_db)) -> Response:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    removed_project_ids = set(
        db.scalars(select(Project.id).where(Project.workspace_id == workspace_id))
    )
    delete_project_notifications(db, removed_project_ids)
    ws_name = ws.name
    db.delete(ws)
    record_activity(
        db,
        activity_type="update",
        message="removed workspace",
        detail=ws_name,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
