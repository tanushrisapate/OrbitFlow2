from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import (
    get_current_member_id,
    get_workspace_service,
)
from app.models import Workspace
from app.schemas import (
    WorkspaceCreate,
    WorkspaceMemberInviteRequest,
    WorkspaceMemberLookupRequest,
    WorkspaceMemberLookupResponse,
    WorkspaceMemberResponse,
    WorkspaceMemberRoleUpdate,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from app.services import SortOrder, WorkspaceService, WorkspaceSortBy

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("", response_model=list[WorkspaceResponse])
def list_workspaces(
    q: str | None = Query(default=None),
    sort_by: WorkspaceSortBy = Query(default="recent", alias="sortBy"),
    sort_order: SortOrder | None = Query(default=None, alias="sortOrder"),
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> list[Workspace]:
    return service.list_workspaces(
        q=q,
        sort_by=sort_by,
        sort_order=sort_order,
        actor_member_id=actor_member_id,
    )


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> Workspace:
    return service.create_workspace(payload, actor_member_id=actor_member_id)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(
    workspace_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> Workspace:
    return service.get_workspace(workspace_id, actor_member_id=actor_member_id)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: str,
    payload: WorkspaceUpdate,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> Workspace:
    return service.update_workspace(
        workspace_id, payload, actor_member_id=actor_member_id
    )


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> Response:
    service.delete_workspace(workspace_id, actor_member_id=actor_member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberResponse])
def list_workspace_members(
    workspace_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> list[WorkspaceMemberResponse]:
    return service.list_workspace_members(
        workspace_id, actor_member_id=actor_member_id
    )


@router.post(
    "/{workspace_id}/members/lookup",
    response_model=WorkspaceMemberLookupResponse,
)
def lookup_workspace_member(
    workspace_id: str,
    payload: WorkspaceMemberLookupRequest,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> WorkspaceMemberLookupResponse:
    return service.lookup_workspace_member(
        workspace_id, payload, actor_member_id=actor_member_id
    )


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_workspace_member(
    workspace_id: str,
    payload: WorkspaceMemberInviteRequest,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> WorkspaceMemberResponse:
    return service.add_workspace_member(
        workspace_id, payload, actor_member_id=actor_member_id
    )


@router.patch(
    "/{workspace_id}/members/{member_id}",
    response_model=WorkspaceMemberResponse,
)
def update_workspace_member_role(
    workspace_id: str,
    member_id: str,
    payload: WorkspaceMemberRoleUpdate,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> WorkspaceMemberResponse:
    return service.update_workspace_member_role(
        workspace_id, member_id, payload, actor_member_id=actor_member_id
    )


@router.delete(
    "/{workspace_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_workspace_member(
    workspace_id: str,
    member_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> Response:
    service.remove_workspace_member(
        workspace_id, member_id, actor_member_id=actor_member_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
