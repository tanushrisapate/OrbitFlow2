from sqlalchemy import func, or_, select

from app.models import Member
from app.repositories.base import BaseRepository


class MemberRepository(BaseRepository):
    """Data-access operations for Member records."""

    def list_all(
        self,
        *,
        role: str | None = None,
        q: str | None = None,
        member_ids: set[str] | None = None,
    ) -> list[Member]:
        if member_ids is not None and not member_ids:
            return []
        stmt = select(Member)
        if member_ids is not None:
            stmt = stmt.where(Member.id.in_(member_ids))
        if role:
            stmt = stmt.where(Member.role == role)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(or_(Member.name.ilike(pattern), Member.email.ilike(pattern)))
        return list(self.db.scalars(stmt))

    def get_by_id(self, member_id: str) -> Member | None:
        return self.db.get(Member, member_id)

    def get_by_email(self, email: str, *, exclude_member_id: str | None = None) -> Member | None:
        stmt = select(Member).where(func.lower(Member.email) == email.lower())
        if exclude_member_id is not None:
            stmt = stmt.where(Member.id != exclude_member_id)
        return self.db.scalar(stmt)

    def list_by_ids(self, member_ids: list[str]) -> list[Member]:
        if not member_ids:
            return []
        return list(self.db.scalars(select(Member).where(Member.id.in_(member_ids))))

    def get_first(self) -> Member | None:
        return self.db.scalar(select(Member).limit(1))

    def count(self) -> int:
        return self.db.scalar(select(func.count(Member.id))) or 0
