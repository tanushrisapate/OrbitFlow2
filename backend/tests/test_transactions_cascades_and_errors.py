from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_db
from app.main import create_app
from app.models import Comment, Member, Notification, Task, Workspace
from app.seed import seed_demo_data


def test_relationship_fk_validation_errors(authed_client):
    client = authed_client
    # Unknown memberIds when creating or updating a workspace -> 404
    ws_bad = client.post(
        "/api/v1/workspaces",
        json={"name": "Bad WS", "memberIds": ["m-ts", "m-does-not-exist"]},
    )
    assert ws_bad.status_code == 404
    assert ws_bad.json() == {"detail": "One or more members not found."}

    # Unknown memberIds when creating a project -> 404
    proj_bad = client.post(
        "/api/v1/projects",
        json={
            "workspaceId": "ws-product",
            "name": "Bad Proj",
            "memberIds": ["m-does-not-exist"],
        },
    )
    assert proj_bad.status_code == 404
    assert proj_bad.json() == {"detail": "One or more members not found."}

    # Unknown workspaceIds when creating a member -> 404
    mem_bad = client.post(
        "/api/v1/members",
        json={
            "name": "Bad Member",
            "email": "badmember@orbitflow.com",
            "workspaceIds": ["ws-missing"],
        },
    )
    assert mem_bad.status_code == 404
    assert mem_bad.json() == {"detail": "One or more workspaces not found."}

    # Client-supplied mismatched authorId (unknown or another member) is rejected -> 403
    comment_bad = client.post(
        "/api/v1/tasks/task-1/comments",
        json={"text": "Who wrote this?", "authorId": "m-ghost"},
    )
    assert comment_bad.status_code == 403
    assert comment_bad.json() == {"detail": "Cannot attribute comment to another member."}


def test_cascade_deletes_comments_notifications_and_member_set_null(authed_client, db_session_factory):
    client = authed_client
    # Create workspace -> project -> task -> comment + project notification
    ws = client.post("/api/v1/workspaces", json={"name": "Cascade Deep WS"}).json()
    proj = client.post(
        "/api/v1/projects", json={"workspaceId": ws["id"], "name": "Cascade Deep Proj"}
    ).json()
    task = client.post(
        "/api/v1/tasks", json={"projectId": proj["id"], "title": "Cascade Deep Task"}
    ).json()
    comment = client.post(
        f"/api/v1/tasks/{task['id']}/comments", json={"text": "Will cascade"}
    ).json()

    with db_session_factory() as db:
        db.add(
            Notification(
                id="n-cascade-test",
                recipient_id="m-ts",
                title="Project alert",
                time="Now",
                read=False,
                target_tab="tasks",
                project_id=proj["id"],
            )
        )
        db.commit()

    # Delete workspace -> verifies DB-level cascade removed project, task, comment, and notification
    assert client.delete(f"/api/v1/workspaces/{ws['id']}").status_code == 204
    with db_session_factory() as db:
        assert db.get(Comment, comment["id"]) is None
        assert db.get(Task, task["id"]) is None
        assert db.get(Notification, "n-cascade-test") is None

    # Attempting to attribute a comment to an orphan placeholder member is rejected -> 403;
    # Deleting an unlinked member who authored a comment sets Comment.author_id to NULL safely
    with db_session_factory() as db:
        temp_member = Member(
            id="m-temp-cascade",
            name="Temp Commenter",
            initials="TC",
            email="tempc@orbitflow.com",
            role="Member",
            palette_index=0,
        )
        db.add(temp_member)
        db.commit()
    temp_member_id = "m-temp-cascade"
    spoof_orphan = client.post(
        "/api/v1/tasks/task-1/comments",
        json={"text": "Comment before removal", "authorId": temp_member_id},
    )
    assert spoof_orphan.status_code == 403

    with db_session_factory() as db:
        temp_comment = Comment(
            id="c-temp-cascade",
            task_id="task-1",
            author_id=temp_member_id,
            text="Comment before removal",
        )
        db.add(temp_comment)
        db.commit()
    assert client.delete(f"/api/v1/members/{temp_member_id}").status_code == 204

    with db_session_factory() as db:
        stored_comment = db.get(Comment, "c-temp-cascade")
        assert stored_comment is not None
        assert stored_comment.author_id is None


def test_transaction_rollback_and_seed_idempotency(authed_client, db_session_factory):
    client = authed_client
    # Attempting to create a workspace with valid name + invalid memberIds must not leave a partial workspace
    before_count = len(client.get("/api/v1/workspaces").json())
    res = client.post(
        "/api/v1/workspaces",
        json={"name": "Should Rollback", "memberIds": ["m-invalid"]},
    )
    assert res.status_code == 404
    after_count = len(client.get("/api/v1/workspaces").json())
    assert after_count == before_count

    with db_session_factory() as db:
        assert (
            db.scalar(select(Workspace).where(Workspace.name == "Should Rollback")) is None
        )
        # Re-running seed_demo_data is idempotent
        seed_demo_data(db)
        assert len(list(db.scalars(select(Workspace)))) == 6


def test_unknown_routes_and_demo_reset(authed_client, auth_headers_factory, db_session_factory):
    client = authed_client
    # Unknown route returns standardized 404 JSON
    missing = client.get("/api/v1/nonexistent-endpoint")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Not Found"}

    # Create a separate user with private data that must NOT be affected by demo reset
    other_headers = auth_headers_factory("other.owner@orbitflow.com", "Other Owner")
    other_ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Other Private WS"},
        headers=other_headers,
    ).json()
    other_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": other_ws["id"], "name": "Other Private Project"},
        headers=other_headers,
    ).json()
    other_task = client.post(
        "/api/v1/tasks",
        json={"projectId": other_proj["id"], "title": "Other Private Task"},
        headers=other_headers,
    ).json()
    client.patch(
        "/api/v1/settings",
        json={"defaultView": "list"},
        headers=other_headers,
    )

    # Mutate owner settings & add workspace, then reset demo data
    client.post("/api/v1/workspaces", json={"name": "Temporary Before Reset"})
    client.patch("/api/v1/settings", json={"defaultView": "list"})

    reset_res = client.post("/api/v1/settings/reset-demo")
    assert reset_res.status_code == 200
    assert reset_res.json()["defaultView"] == "kanban"

    # Owner's workspaces and settings are restored
    workspaces = client.get("/api/v1/workspaces").json()
    assert all(w["name"] != "Temporary Before Reset" for w in workspaces)
    assert len(workspaces) == 5

    # Other user's data and non-owner seeded ws-research remain completely intact
    assert (
        client.get(f"/api/v1/workspaces/{other_ws['id']}", headers=other_headers).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/projects/{other_proj['id']}", headers=other_headers).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/tasks/{other_task['id']}", headers=other_headers).status_code
        == 200
    )
    other_settings = client.get("/api/v1/settings", headers=other_headers).json()
    assert other_settings["defaultView"] == "list"

    with db_session_factory() as db:
        assert db.get(Workspace, "ws-research") is not None


def test_demo_reset_requires_owner_and_disabled_in_production(
    client, auth_headers_factory, db_session_factory, monkeypatch
):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    member_h = auth_headers_factory("aarav@orbitflow.com", "Aarav Anand")
    admin_h = auth_headers_factory("neha@orbitflow.com", "Neha Kulkarni")
    outsider_h = auth_headers_factory("no.ws@orbitflow.com", "No Workspace User")

    for headers in (member_h, admin_h, outsider_h):
        res = client.post("/api/v1/settings/reset-demo", headers=headers)
        assert res.status_code == 403

    # In production, the reset-demo endpoint is removed/disabled (404)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "prod-secret-key-at-least-32-chars-long-123456")
    monkeypatch.setenv("CORS_ORIGINS", "https://orbitflow.example.com")
    monkeypatch.setenv("FRONTEND_BASE_URL", "https://orbitflow.example.com")
    monkeypatch.setenv("AUTO_SEED_DEMO", "false")
    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_test_prod_key_123456")
    monkeypatch.setenv("EMAIL_FROM", "no-reply@orbitflow.example.com")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.com:5432/orbitflow")
    monkeypatch.setenv("DB_SSL_MODE", "require")
    get_settings.cache_clear()
    try:
        prod_app = create_app(init_db_on_startup=False)

        def override_db():
            db = db_session_factory()
            try:
                yield db
            finally:
                db.close()

        prod_app.dependency_overrides[get_db] = override_db
        with TestClient(prod_app) as prod_client:
            login_res = prod_client.post(
                "/api/v1/auth/login",
                json={"email": "tanushri@orbitflow.com", "password": "StrongPass123!"},
            )
            assert login_res.status_code == 200
            prod_owner_h = {"Authorization": f"Bearer {login_res.json()['accessToken']}"}
            # /settings still works in production, /settings/reset-demo does not exist
            assert prod_client.get("/api/v1/settings", headers=prod_owner_h).status_code == 200
            prod_reset = prod_client.post(
                "/api/v1/settings/reset-demo", headers=prod_owner_h
            )
            assert prod_reset.status_code == 404
            route_paths = {getattr(r, "path", "") for r in prod_app.routes}
            assert "/api/v1/settings/reset-demo" not in route_paths
    finally:
        get_settings.cache_clear()
