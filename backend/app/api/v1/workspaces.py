from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import (
    get_current_member_id,
    get_current_user,
    get_workspace_service,
    rate_limit_auth,
)
from app.models import User, Workspace
from app.schemas import (
    MessageResponse,
    WorkspaceCreate,
    WorkspaceEmailInviteRequest,
    WorkspaceInvitationAcceptRequest,
    WorkspaceMemberInviteRequest,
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
    "/{workspace_id}/members",
    response_model=WorkspaceMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_workspace_member(
    workspace_id: str,
    payload: WorkspaceMemberInviteRequest,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> WorkspaceMemberResponse:
    return service.invite_workspace_member(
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


@router.post(
    "/{workspace_id}/invitations",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_auth("workspace_invite"))],
)
def send_workspace_invitation(
    workspace_id: str,
    payload: WorkspaceEmailInviteRequest,
    actor_member_id: str = Depends(get_current_member_id),
    service: WorkspaceService = Depends(get_workspace_service),
) -> MessageResponse:
    return service.send_workspace_email_invitation(
        workspace_id, payload, actor_member_id=actor_member_id
    )


@router.post(
    "/invitations/accept",
    response_model=WorkspaceMemberResponse,
    dependencies=[Depends(rate_limit_auth("workspace_invite_accept"))],
)
def accept_workspace_invitation(
    payload: WorkspaceInvitationAcceptRequest,
    current_user: User = Depends(get_current_user),
    service: WorkspaceService = Depends(get_workspace_service),
) -> WorkspaceMemberResponse:
    return service.accept_workspace_invitation(payload, actor_user=current_user)
