from sqlalchemy import select

from app.models import Comment
from app.repositories.base import BaseRepository


class CommentRepository(BaseRepository):
    """Data-access operations for Task Comment records."""

    def list_by_task(self, task_id: str) -> list[Comment]:
        stmt = (
            select(Comment)
            .where(Comment.task_id == task_id)
            .order_by(Comment.created_at.asc())
        )
        return list(self.db.scalars(stmt))

    def get_by_id(self, comment_id: str) -> Comment | None:
        return self.db.get(Comment, comment_id)
