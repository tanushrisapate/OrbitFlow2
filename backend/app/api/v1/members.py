from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.api.v1.helpers import record_activity
from app.core.database import get_db
from app.models import Member, Task, Workspace
from app.schemas import MemberCreate, MemberOut, MemberRole, MemberUpdate
from app.seed import DEFAULT_OWNER_ID, get_initials, make_id

router = APIRouter(prefix="/members", tags=["Members"])


@router.get("", response_model=list[MemberOut])
def list_members(
    role: MemberRole | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Member]:
    stmt = select(Member)
    if role:
        stmt = stmt.where(Member.role == role)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Member.name.ilike(pattern), Member.email.ilike(pattern)))
    return list(db.scalars(stmt))


@router.post("", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def create_member(payload: MemberCreate, db: Session = Depends(get_db)) -> Member:
    clean_email = str(payload.email).strip().lower()
    existing = db.scalar(select(Member).where(func.lower(Member.email) == clean_email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A team member with this email already exists.",
        )

    count = db.scalar(select(func.count(Member.id))) or 0
    member = Member(
        id=make_id("m"),
        name=payload.name,
        initials=get_initials(payload.name),
        email=clean_email,
        role=payload.role,
        palette_index=count % 6,
    )
    db.add(member)

    if payload.workspace_ids:
        workspaces = list(
            db.scalars(
                select(Workspace)
                .options(selectinload(Workspace.members))
                .where(Workspace.id.in_(payload.workspace_ids))
            )
        )
        for ws in workspaces:
            if member not in ws.members:
                ws.members.append(member)

    record_activity(
        db,
        activity_type="member",
        message=f"added {member.name} as {member.role}",
        detail=member.email,
    )
    db.commit()
    db.refresh(member)
    return member


@router.patch("/{member_id}", response_model=MemberOut)
def update_member(
    member_id: str,
    payload: MemberUpdate,
    db: Session = Depends(get_db),
) -> Member:
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    if payload.email is not None:
        clean_email = str(payload.email).strip().lower()
        duplicate = db.scalar(
            select(Member).where(func.lower(Member.email) == clean_email, Member.id != member_id)
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A team member with this email already exists.",
            )
        member.email = clean_email

    if payload.name is not None:
        member.name = payload.name
        member.initials = get_initials(payload.name)

    if payload.role is not None:
        member.role = payload.role

    db.commit()
    db.refresh(member)
    return member


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(member_id: str, db: Session = Depends(get_db)) -> Response:
    if member_id == DEFAULT_OWNER_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the workspace owner.",
        )

    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    owner = db.get(Member, DEFAULT_OWNER_ID)
    fallback_id = owner.id if owner else None
    db.execute(update(Task).where(Task.assignee_id == member_id).values(assignee_id=fallback_id))

    member_name = member.name
    db.delete(member)
    record_activity(
        db,
        activity_type="member",
        message="removed team member",
        detail=member_name,
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
