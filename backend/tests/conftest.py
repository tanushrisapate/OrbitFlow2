from collections.abc import Generator
import os
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.seed import reset_demo_data, seed_demo_data
from app.services import InMemoryEmailProvider


@pytest.fixture(scope="session")
def _pg_schema_ready() -> None:
    """Recreate schema once per session when running against PostgreSQL TEST_DATABASE_URL."""
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if not test_db_url:
        return
    test_engine = build_engine(test_db_url)
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    test_engine.dispose()


@pytest.fixture()
def db_session_factory(
    tmp_path, _pg_schema_ready
) -> Generator[sessionmaker[Session], None, None]:
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if test_db_url:
        test_engine = build_engine(test_db_url)
        TestingSessionLocal = sessionmaker(
            bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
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


def extract_latest_email_token(test_client: TestClient, recipient_email: str) -> str:
    """Extract the opaque token from the newest email sent to recipient_email."""
    provider: InMemoryEmailProvider = test_client.app.state.email_provider
    matches = [m for m in provider.outbox if m.to.lower() == recipient_email.lower()]
    assert matches, f"No email captured for {recipient_email}"
    latest = matches[-1]
    match = re.search(r"token=([A-Za-z0-9_\-]+)", latest.text_body)
    assert match is not None, f"No token found in email body: {latest.text_body}"
    return match.group(1)


@pytest.fixture()
def client(db_session_factory) -> Generator[TestClient, None, None]:
    app = create_app(init_db_on_startup=False)
    app.state.email_provider = InMemoryEmailProvider()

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


@pytest.fixture()
def auth_headers_factory(client: TestClient):
    """Return a helper that registers/verifies/logs in a user and returns Bearer headers."""

    def _auth_headers(
        email: str,
        full_name: str = "Test User",
        password: str = "StrongPass123!",
    ) -> dict[str, str]:
        reg = client.post(
            "/api/v1/auth/register",
            json={"fullName": full_name, "email": email, "password": password},
        )
        if reg.status_code == 201:
            token = extract_latest_email_token(client, email)
            verify = client.post("/api/v1/auth/verify-email", json={"token": token})
            assert verify.status_code == 200, verify.text
        else:
            assert reg.status_code == 409, reg.text

        res = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert res.status_code == 200, res.text
        access_token = res.json()["accessToken"]
        return {"Authorization": f"Bearer {access_token}"}

    return _auth_headers


@pytest.fixture()
def authed_client(client: TestClient, auth_headers_factory) -> TestClient:
    """TestClient pre-authenticated as seeded Owner m-ts (tanushri@orbitflow.com)."""
    headers = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    client.headers.update(headers)
    return client
