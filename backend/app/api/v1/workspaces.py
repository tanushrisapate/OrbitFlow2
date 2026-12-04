from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_workspace_service
from app.models import Workspace
from app.schemas import WorkspaceCreate, WorkspaceResponse, WorkspaceUpdate
from app.services import SortOrder, WorkspaceService, WorkspaceSortBy

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("", response_model=list[WorkspaceResponse])
def list_workspaces(
    q: str | None = Query(default=None),
    sort_by: WorkspaceSortBy = Query(default="recent", alias="sortBy"),
    sort_order: SortOrder | None = Query(default=None, alias="sortOrder"),
    service: WorkspaceService = Depends(get_workspace_service),
) -> list[Workspace]:
    return service.list_workspaces(q=q, sort_by=sort_by, sort_order=sort_order)


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    service: WorkspaceService = Depends(get_workspace_service),
) -> Workspace:
    return service.create_workspace(payload)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(
    workspace_id: str,
    service: WorkspaceService = Depends(get_workspace_service),
) -> Workspace:
    return service.get_workspace(workspace_id)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: str,
    payload: WorkspaceUpdate,
    service: WorkspaceService = Depends(get_workspace_service),
) -> Workspace:
    return service.update_workspace(workspace_id, payload)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: str,
    service: WorkspaceService = Depends(get_workspace_service),
) -> Response:
    service.delete_workspace(workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
