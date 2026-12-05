from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_current_member_id, get_project_service
from app.models import Project
from app.schemas import (
    ProjectCreate,
    ProjectMemberInviteRequest,
    ProjectMemberResponse,
    ProjectMemberRoleUpdate,
    ProjectResponse,
    ProjectUpdate,
)
from app.services import ProjectService, ProjectSortBy, ProjectStatusFilter

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    project_status: ProjectStatusFilter | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    sort_by: ProjectSortBy = Query(default="recent", alias="sortBy"),
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> list[Project]:
    return service.list_projects(
        workspace_id=workspace_id,
        status_filter=project_status,
        q=q,
        sort_by=sort_by,
        actor_member_id=actor_member_id,
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> Project:
    return service.create_project(payload, actor_member_id=actor_member_id)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> Project:
    return service.get_project(project_id, actor_member_id=actor_member_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> Project:
    return service.update_project(
        project_id, payload, actor_member_id=actor_member_id
    )


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> Response:
    service.delete_project(project_id, actor_member_id=actor_member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
def list_project_members(
    project_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> list[ProjectMemberResponse]:
    return service.list_project_members(project_id, actor_member_id=actor_member_id)


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_project_member(
    project_id: str,
    payload: ProjectMemberInviteRequest,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> ProjectMemberResponse:
    return service.invite_project_member(
        project_id, payload, actor_member_id=actor_member_id
    )


@router.patch(
    "/{project_id}/members/{member_id}",
    response_model=ProjectMemberResponse,
)
def update_project_member_role(
    project_id: str,
    member_id: str,
    payload: ProjectMemberRoleUpdate,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> ProjectMemberResponse:
    return service.update_project_member_role(
        project_id, member_id, payload, actor_member_id=actor_member_id
    )


@router.delete(
    "/{project_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_project_member(
    project_id: str,
    member_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: ProjectService = Depends(get_project_service),
) -> Response:
    service.remove_project_member(
        project_id, member_id, actor_member_id=actor_member_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
