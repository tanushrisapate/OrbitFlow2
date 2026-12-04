from typing import Any

from sqlalchemy.orm import Session


class BaseRepository:
    """Shared SQLAlchemy session helpers for domain repositories."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, instance: Any) -> Any:
        self.db.add(instance)
        return instance

    def delete(self, instance: Any) -> None:
        self.db.delete(instance)

    def commit(self) -> None:
        self.db.commit()

    def refresh(self, instance: Any) -> None:
        self.db.refresh(instance)
