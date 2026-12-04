from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_current_member_id, get_member_service
from app.models import Member
from app.schemas import MemberCreate, MemberOut, MemberRole, MemberUpdate
from app.services import MemberService

router = APIRouter(prefix="/members", tags=["Members"])


@router.get("", response_model=list[MemberOut])
def list_members(
    role: MemberRole | None = Query(default=None),
    q: str | None = Query(default=None),
    actor_member_id: str = Depends(get_current_member_id),
    service: MemberService = Depends(get_member_service),
) -> list[Member]:
    return service.list_members(role=role, q=q, actor_member_id=actor_member_id)


@router.post("", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def create_member(
    payload: MemberCreate,
    actor_member_id: str = Depends(get_current_member_id),
    service: MemberService = Depends(get_member_service),
) -> Member:
    return service.create_member(payload, actor_member_id=actor_member_id)


@router.get("/{member_id}", response_model=MemberOut)
def get_member(
    member_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: MemberService = Depends(get_member_service),
) -> Member:
    return service.get_member(member_id, actor_member_id=actor_member_id)


@router.patch("/{member_id}", response_model=MemberOut)
def update_member(
    member_id: str,
    payload: MemberUpdate,
    actor_member_id: str = Depends(get_current_member_id),
    service: MemberService = Depends(get_member_service),
) -> Member:
    return service.update_member(member_id, payload, actor_member_id=actor_member_id)


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(
    member_id: str,
    actor_member_id: str = Depends(get_current_member_id),
    service: MemberService = Depends(get_member_service),
) -> Response:
    service.delete_member(member_id, actor_member_id=actor_member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
