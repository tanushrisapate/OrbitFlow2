from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_project_service
from app.models import Project
from app.schemas import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services import ProjectService, ProjectSortBy, ProjectStatusFilter

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    workspace_id: str | None = Query(default=None, alias="workspaceId"),
    project_status: ProjectStatusFilter | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    sort_by: ProjectSortBy = Query(default="recent", alias="sortBy"),
    service: ProjectService = Depends(get_project_service),
) -> list[Project]:
    return service.list_projects(
        workspace_id=workspace_id,
        status_filter=project_status,
        q=q,
        sort_by=sort_by,
    )


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    service: ProjectService = Depends(get_project_service),
) -> Project:
    return service.create_project(payload)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: str,
    service: ProjectService = Depends(get_project_service),
) -> Project:
    return service.get_project(project_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    service: ProjectService = Depends(get_project_service),
) -> Project:
    return service.update_project(project_id, payload)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    service: ProjectService = Depends(get_project_service),
) -> Response:
    service.delete_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
