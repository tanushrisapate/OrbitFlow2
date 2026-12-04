from collections.abc import Generator
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.seed import reset_demo_data, seed_demo_data


@pytest.fixture()
def db_session_factory(tmp_path) -> Generator[sessionmaker[Session], None, None]:
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if test_db_url:
        test_engine = build_engine(test_db_url)
        TestingSessionLocal = sessionmaker(
            bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        Base.metadata.create_all(bind=test_engine)
        with TestingSessionLocal() as db:
            reset_demo_data(db)
        yield TestingSessionLocal
        test_engine.dispose()
    else:
        db_file = tmp_path / "test_orbitflow.db"
        test_engine = build_engine(f"sqlite:///{db_file.as_posix()}")
        TestingSessionLocal = sessionmaker(
            bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
        Base.metadata.create_all(bind=test_engine)
        with TestingSessionLocal() as db:
            seed_demo_data(db)
        yield TestingSessionLocal
        test_engine.dispose()


@pytest.fixture()
def client(db_session_factory) -> Generator[TestClient, None, None]:
    app = create_app(init_db_on_startup=False)

    def override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
