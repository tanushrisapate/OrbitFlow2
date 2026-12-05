from datetime import datetime
from typing import Generic, TypeVar

from sqlalchemy import select, update

from app.models import EmailVerificationToken, PasswordResetToken
from app.repositories.base import BaseRepository

TokenModelT = TypeVar("TokenModelT", EmailVerificationToken, PasswordResetToken)


class _SingleUseTokenRepository(BaseRepository, Generic[TokenModelT]):
    """Shared data-access operations for hashed single-use auth tokens."""

    model: type[TokenModelT]

    def get_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> TokenModelT | None:
        stmt = select(self.model).where(self.model.token_hash == token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def invalidate_unused_for_user(self, user_id: str, used_at: datetime) -> None:
        stmt = (
            update(self.model)
            .where(self.model.user_id == user_id, self.model.used_at.is_(None))
            .values(used_at=used_at)
        )
        self.db.execute(stmt)


class EmailVerificationTokenRepository(
    _SingleUseTokenRepository[EmailVerificationToken]
):
    model = EmailVerificationToken


class PasswordResetTokenRepository(_SingleUseTokenRepository[PasswordResetToken]):
    model = PasswordResetToken
