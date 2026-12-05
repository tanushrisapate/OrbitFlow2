from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import create_app
from app.models import User


def _register(client: TestClient, full_name: str, email: str, password: str = "StrongPass123!") -> tuple[dict[str, str], dict]:
    res = client.post(
        "/api/v1/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    payload = res.json()
    return {"Authorization": f"Bearer {payload['accessToken']}"}, payload


def test_security_password_hashed_and_token_validation(client, db_session_factory):
    headers, payload = _register(client, "Security Tester", "sec_hash@example.com", "MySecretPass99!")
    user_id = payload["user"]["id"]
    member_id = payload["user"]["memberId"]

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.id == user_id))
        assert user is not None
        assert user.password_hash != "MySecretPass99!"
        assert user.password_hash.startswith("$argon2id$")

    # Wrong password returns 401
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "sec_hash@example.com", "password": "WrongPassword1!"},
    )
    assert wrong_pw.status_code == 401

    # Expired JWT returns 401
    expired_token, _ = create_access_token(
        subject=user_id,
        email="sec_hash@example.com",
        member_id=member_id,
        expires_delta=timedelta(seconds=-10),
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        ).status_code
        == 401
    )

    # Tampered JWT returns 401
    valid_token = headers["Authorization"].split(" ", 1)[1]
    tampered_token = valid_token[:-4] + ("AAAA" if not valid_token.endswith("AAAA") else "BBBB")
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tampered_token}"},
        ).status_code
        == 401
    )


def test_security_rahul_admin_project_a_viewer_project_b_cannot_create_task(client):
    """Explicit Phase 2 audit test: Rahul is Admin in Project A and Viewer in Project B."""
    owner_h, _ = _register(client, "Workspace Owner", "owner_rahul_test@example.com")
    rahul_h, rahul_payload = _register(client, "Rahul Verma", "rahul.verma@example.com")
    rahul_id = rahul_payload["user"]["memberId"]

    # Owner creates workspace and invites Rahul as Member
    ws_res = client.post(
        "/api/v1/workspaces",
        json={"name": "Audit Workspace", "description": "RBAC Audit", "color": "#28783a"},
        headers=owner_h,
    )
    assert ws_res.status_code == 201, ws_res.text
    ws_id = ws_res.json()["id"]

    add_ws_mem = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"memberId": rahul_id, "role": "Member"},
        headers=owner_h,
    )
    assert add_ws_mem.status_code == 201, add_ws_mem.text

    # Owner creates Project A and Project B in the same workspace
    proj_a_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project A", "description": "Admin project"},
        headers=owner_h,
    )
    proj_b_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project B", "description": "Viewer project"},
        headers=owner_h,
    )
    assert proj_a_res.status_code == 201
    assert proj_b_res.status_code == 201
    proj_a_id = proj_a_res.json()["id"]
    proj_b_id = proj_b_res.json()["id"]

    # Assign Rahul: Admin in Project A, Viewer in Project B
    assert (
        client.post(
            f"/api/v1/projects/{proj_a_id}/members",
            json={"memberId": rahul_id, "role": "Admin"},
            headers=owner_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_b_id}/members",
            json={"memberId": rahul_id, "role": "Viewer"},
            headers=owner_h,
        ).status_code
        == 201
    )

    # Owner creates a task in Project B to test edit/delete/comment denial as Viewer
    owner_task_b = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_b_id, "title": "Project B Protected Task", "priority": "high"},
        headers=owner_h,
    )
    assert owner_task_b.status_code == 201
    task_b_id = owner_task_b.json()["id"]

    # Rahul CAN create a task in Project A (Admin)
    rahul_task_a = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_a_id, "title": "Rahul Admin Task A", "priority": "medium"},
        headers=rahul_h,
    )
    assert rahul_task_a.status_code == 201

    # Rahul sends direct POST /api/v1/tasks for Project B (Viewer) -> MUST be 403 Forbidden
    rahul_task_b = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_b_id, "title": "Unauthorized Task B", "priority": "high"},
        headers=rahul_h,
    )
    assert rahul_task_b.status_code == 403

    # Viewer cannot edit, delete, or comment on Project B tasks, but CAN read Project B
    assert (
        client.patch(
            f"/api/v1/tasks/{task_b_id}",
            json={"status": "done"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/tasks/{task_b_id}", headers=rahul_h).status_code == 403
    assert (
        client.post(
            f"/api/v1/tasks/{task_b_id}/comments",
            json={"text": "Viewer comment attempt"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/projects/{proj_b_id}", headers=rahul_h).status_code == 200
    assert (
        client.get(f"/api/v1/tasks?projectId={proj_b_id}", headers=rahul_h).status_code == 200
    )


def test_security_idor_settings_and_notification_isolation(client):
    alice_h, alice_payload = _register(client, "Alice Secure", "alice_idor@example.com")
    bob_h, bob_payload = _register(client, "Bob Secure", "bob_idor@example.com")

    # Alice creates workspace, project, task, and assigns notification-triggering task
    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Private WS", "description": "Private"},
        headers=alice_h,
    ).json()
    proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Alice Private Proj"},
        headers=alice_h,
    ).json()
    task = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj["id"],
            "title": "Alice Secret Task",
            "assigneeId": alice_payload["user"]["memberId"],
        },
        headers=alice_h,
    ).json()

    # Bob IDOR attempts on Alice's workspace/project/task fail with 403
    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/projects/{proj['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=bob_h).status_code == 403
    assert (
        client.patch(f"/api/v1/tasks/{task['id']}", json={"title": "Hacked"}, headers=bob_h).status_code
        == 403
    )

    # Alice updates her settings; Bob's settings remain completely isolated
    client.patch(
        "/api/v1/settings",
        json={"userName": "Alice Private Display", "defaultView": "list"},
        headers=alice_h,
    )
    bob_settings = client.get("/api/v1/settings", headers=bob_h).json()
    assert bob_settings["userName"] == "Bob Secure"
    assert bob_settings["userEmail"] == "bob_idor@example.com"
    assert bob_settings["defaultView"] == "kanban"

    # Notifications are per-user; Bob cannot read/mutate Alice's notifications
    alice_notifs = client.get("/api/v1/notifications", headers=alice_h).json()
    bob_notifs = client.get("/api/v1/notifications", headers=bob_h).json()
    assert alice_payload["user"]["memberId"] != bob_payload["user"]["memberId"]
    alice_titles = {n["id"] for n in alice_notifs}
    bob_titles = {n["id"] for n in bob_notifs}
    assert alice_titles.isdisjoint(bob_titles)

    if alice_notifs:
        notif_id = alice_notifs[0]["id"]
        assert client.patch(f"/api/v1/notifications/{notif_id}/read", headers=bob_h).status_code == 403


def test_security_production_mode_disables_reset_demo(db_session_factory, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "production-grade-secret-key-at-least-32-bytes")
    monkeypatch.setenv("CORS_ORIGINS", "https://orbitflow.example.com")
    monkeypatch.setenv("AUTO_SEED_DEMO", "false")
    get_settings.cache_clear()
    try:
        prod_app = create_app(init_db_on_startup=False)

        def override_get_db():
            db = db_session_factory()
            try:
                yield db
            finally:
                db.close()

        prod_app.dependency_overrides[get_db] = override_get_db
        with TestClient(prod_app) as prod_client:
            headers, _ = _register(prod_client, "Prod User", "prod_user@example.com")
            res = prod_client.post("/api/v1/settings/reset-demo", headers=headers)
            assert res.status_code == 404
    finally:
        get_settings.cache_clear()
