from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import create_app
from app.models import User
from app.services import InMemoryEmailProvider
from tests.conftest import extract_latest_email_token


def _register(client: TestClient, full_name: str, email: str, password: str = "StrongPass123!") -> tuple[dict[str, str], dict]:
    res = client.post(
        "/api/v1/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    token = extract_latest_email_token(client, email)
    ver = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ver.status_code == 200, ver.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    payload = login.json()
    return {"Authorization": f"Bearer {payload['accessToken']}"}, payload


def _invite_and_accept_workspace(
    client: TestClient,
    owner_headers: dict[str, str],
    workspace_id: str,
    invitee_email: str,
    invitee_headers: dict[str, str],
    role: str = "Member",
) -> dict:
    inv_res = client.post(
        f"/api/v1/workspaces/{workspace_id}/invitations",
        json={"email": invitee_email, "role": role},
        headers=owner_headers,
    )
    assert inv_res.status_code == 202, inv_res.text
    inv_token = extract_latest_email_token(client, invitee_email)
    acc_res = client.post(
        "/api/v1/workspaces/invitations/accept",
        json={"token": inv_token},
        headers=invitee_headers,
    )
    assert acc_res.status_code == 200, acc_res.text
    return acc_res.json()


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

    _invite_and_accept_workspace(
        client, owner_h, ws_id, "rahul.verma@example.com", rahul_h, role="Member"
    )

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


def test_security_production_mode_hardening_and_headers(db_session_factory, monkeypatch):
    import pytest
    from app.core.config import Settings, get_settings

    # Production config rejects insecure defaults including unconfigured email delivery & URLs
    with pytest.raises(ValueError, match="AUTO_SEED_DEMO"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=True,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
        )
    with pytest.raises(ValueError, match="REFRESH_COOKIE_SECURE"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            refresh_cookie_secure=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
        )
    with pytest.raises(ValueError, match="EMAIL_PROVIDER"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="local",
        )
    with pytest.raises(ValueError, match="RESEND_API_KEY"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="",
        )
    with pytest.raises(ValueError, match="RESEND_API_KEY"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_your_api_key",
            email_from="no-reply@orbitflow.example.com",
        )
    with pytest.raises(ValueError, match="EMAIL_FROM"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="",
        )
    with pytest.raises(ValueError, match="FRONTEND_BASE_URL"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="http://localhost:5173",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
        )
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://evil.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
        )
    with pytest.raises(ValueError, match="SQLite"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
            database_url="sqlite:///./prod.db",
        )
    with pytest.raises(ValueError, match="SSL"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
            database_url="postgresql://user:pass@db.example.com:5432/orbitflow",
        )
    with pytest.raises(ValueError, match="DB_SSL_MODE"):
        Settings(
            app_env="production",
            secret_key="production-grade-secret-key-at-least-32-bytes",
            cors_origins="https://orbitflow.example.com",
            frontend_base_url="https://orbitflow.example.com",
            auto_seed_demo=False,
            email_provider="resend",
            resend_api_key="re_test_prod_key_123456",
            email_from="no-reply@orbitflow.example.com",
            database_url="postgresql://user:pass@db.example.com:5432/orbitflow?sslmode=require",
            db_ssl_mode="disable",
        )
    # Accepts valid SSL via DATABASE_URL sslmode=require or DB_SSL_MODE=require
    valid_url_ssl = Settings(
        app_env="production",
        secret_key="production-grade-secret-key-at-least-32-bytes",
        cors_origins="https://orbitflow.example.com",
        frontend_base_url="https://orbitflow.example.com",
        auto_seed_demo=False,
        email_provider="resend",
        resend_api_key="re_test_prod_key_123456",
        email_from="no-reply@orbitflow.example.com",
        database_url="postgresql://user:pass@db.example.com:5432/orbitflow?sslmode=require",
    )
    assert valid_url_ssl.app_env == "production"

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "production-grade-secret-key-at-least-32-bytes")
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
        prod_app.state.email_provider = InMemoryEmailProvider()

        def override_get_db():
            db = db_session_factory()
            try:
                yield db
            finally:
                db.close()

        prod_app.dependency_overrides[get_db] = override_get_db
        with TestClient(prod_app, base_url="https://testserver") as prod_client:
            # OpenAPI/Swagger endpoints are disabled in production
            assert prod_client.get("/docs").status_code == 404
            assert prod_client.get("/redoc").status_code == 404
            assert prod_client.get("/openapi.json").status_code == 404

            # Health endpoint exposes no secrets and sets security headers
            health = prod_client.get("/health")
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}
            assert health.headers.get("X-Content-Type-Options") == "nosniff"
            assert health.headers.get("X-Frame-Options") == "DENY"
            assert "max-age=" in (health.headers.get("Strict-Transport-Security") or "")

            headers, _ = _register(prod_client, "Prod User", "prod_user@example.com")
            login_res = prod_client.post(
                "/api/v1/auth/login",
                json={"email": "prod_user@example.com", "password": "StrongPass123!"},
            )
            assert login_res.status_code == 200
            assert login_res.headers.get("Cache-Control") == "no-store"
            assert "Secure" in login_res.headers.get("set-cookie", "")

            # Demo reset endpoint does not exist in production
            assert prod_client.post("/api/v1/settings/reset-demo", headers=headers).status_code == 404

            # Registering with an invited member's email does NOT link/grant workspace access without verification
            ws = prod_client.post(
                "/api/v1/workspaces",
                json={"name": "Prod WS"},
                headers=headers,
            ).json()
            invite_res = prod_client.post(
                "/api/v1/members",
                json={
                    "name": "Invited Teammate",
                    "email": "invited_prod@example.com",
                    "role": "Member",
                    "workspaceIds": [ws["id"]],
                },
                headers=headers,
            )
            assert invite_res.status_code == 201
            stranger_reg = prod_client.post(
                "/api/v1/auth/register",
                json={
                    "fullName": "Public Stranger",
                    "email": "invited_prod@example.com",
                    "password": "StrongPass123!",
                },
            )
            assert stranger_reg.status_code == 201
            assert stranger_reg.json()["user"]["isVerified"] is False
            assert stranger_reg.json()["user"]["memberId"] is None
            assert (
                prod_client.post(
                    "/api/v1/auth/login",
                    json={"email": "invited_prod@example.com", "password": "StrongPass123!"},
                ).status_code
                == 403
            )

            # Cross-origin Vercel + Render deployment mode emits SameSite=none + Secure + HttpOnly
            monkeypatch.setenv("REFRESH_COOKIE_SAMESITE", "none")
            get_settings.cache_clear()
            cross_origin_login = prod_client.post(
                "/api/v1/auth/login",
                json={"email": "prod_user@example.com", "password": "StrongPass123!"},
            )
            assert cross_origin_login.status_code == 200
            cookie_header = cross_origin_login.headers.get("set-cookie", "")
            assert "HttpOnly" in cookie_header
            assert "Secure" in cookie_header
            assert "samesite=none" in cookie_header.lower()
            assert "Path=/api/v1/auth" in cookie_header

            # Production CSRF check: trusted origin + X-Requested-With succeeds; untrusted/missing fails with 403
            assert (
                prod_client.post(
                    "/api/v1/auth/refresh",
                    headers={
                        "Origin": "http://localhost:5173",
                        "X-Requested-With": "XMLHttpRequest",
                    },
                ).status_code
                == 403
            )
            assert (
                prod_client.post(
                    "/api/v1/auth/refresh",
                    headers={
                        "Origin": "https://orbitflow.example.com",
                        "X-Requested-With": "XMLHttpRequest",
                    },
                ).status_code
                == 200
            )
    finally:
        get_settings.cache_clear()


def test_security_member_removal_escalation_cross_tenant_idor_and_rate_limits(client):
    alice_h, alice_payload = _register(client, "Alice Tenant", "alice_tenant@example.com")
    bob_h, bob_payload = _register(client, "Bob Tenant", "bob_tenant@example.com")
    carol_h, carol_payload = _register(client, "Carol Outsider", "carol_outsider@example.com")
    bob_id = bob_payload["user"]["memberId"]
    carol_id = carol_payload["user"]["memberId"]

    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Security WS"},
        headers=alice_h,
    ).json()

    # Cross-tenant member management IDOR: Alice cannot edit or delete Carol (zero-workspace public user)
    assert (
        client.patch(
            f"/api/v1/members/{carol_id}",
            json={"name": "Hijacked Carol"},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/members/{carol_id}", headers=alice_h).status_code == 403

    # Invite Bob as workspace Member via consent-based invitation and create a project with Bob as Member
    _invite_and_accept_workspace(
        client, alice_h, ws["id"], "bob_tenant@example.com", bob_h, role="Member"
    )
    proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Protected Project", "memberIds": [bob_id]},
        headers=alice_h,
    ).json()
    task = client.post(
        "/api/v1/tasks",
        json={"projectId": proj["id"], "title": "Tenant Task"},
        headers=alice_h,
    ).json()

    # Cross-tenant assignee & comment author IDOR blocked
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj["id"], "title": "Bad Cross Assignee", "assigneeId": carol_id},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/tasks/{task['id']}",
            json={"assigneeId": carol_id},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/tasks/{task['id']}/comments",
            json={"text": "Spoofed comment", "authorId": carol_id},
            headers=alice_h,
        ).status_code
        == 403
    )

    # Project role escalation blocked: Member cannot promote self; Admin cannot assign "Owner"
    assert (
        client.patch(
            f"/api/v1/projects/{proj['id']}/members/{bob_id}",
            json={"role": "Admin"},
            headers=bob_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/projects/{proj['id']}/members/{bob_id}",
            json={"role": "Owner"},
            headers=alice_h,
        ).status_code
        == 422
    )

    # Removed project member immediately loses project & task access
    assert (
        client.delete(
            f"/api/v1/projects/{proj['id']}/members/{bob_id}",
            headers=alice_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/projects/{proj['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=bob_h).status_code == 403

    # Re-add Bob to project, then remove Bob from workspace -> immediately loses workspace, project, and task access
    assert (
        client.post(
            f"/api/v1/projects/{proj['id']}/members",
            json={"memberId": bob_id, "role": "Member"},
            headers=alice_h,
        ).status_code
        == 201
    )
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws['id']}/members/{bob_id}",
            headers=alice_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/projects/{proj['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/tasks/{task['id']}", headers=bob_h).status_code == 403

    # Registration abuse rate limiting + untrusted X-Forwarded-For cannot bypass limit
    client.app.state.auth_rate_limiter._hits.clear()
    for idx in range(10):
        resp = client.post(
            "/api/v1/auth/register",
            json={
                "fullName": f"Rate User {idx}",
                "email": f"rate_user_{idx}@example.com",
                "password": "StrongPassword123!",
            },
            headers={"X-Forwarded-For": f"10.0.0.{idx + 1}"},
        )
        assert resp.status_code == 201

    limited = client.post(
        "/api/v1/auth/register",
        json={
            "fullName": "Rate Limited",
            "email": "rate_limited_11@example.com",
            "password": "StrongPassword123!",
        },
        headers={"X-Forwarded-For": "198.51.100.99"},
    )
    assert limited.status_code == 429
    assert "retry-after" in {k.lower() for k in limited.headers.keys()}


def test_security_schema_input_length_limits(client):
    owner_h, _ = _register(client, "Schema Owner", "schema_owner@example.com")

    # Workspace description > 2000 rejected
    assert (
        client.post(
            "/api/v1/workspaces",
            json={"name": "Valid WS", "description": "x" * 2001},
            headers=owner_h,
        ).status_code
        == 422
    )
    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Valid WS", "description": "Valid description"},
        headers=owner_h,
    ).json()
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws['id']}",
            json={"description": "x" * 2001},
            headers=owner_h,
        ).status_code
        == 422
    )

    # Project description > 2000 and symbol > 80 rejected
    assert (
        client.post(
            "/api/v1/projects",
            json={"workspaceId": ws["id"], "name": "Valid Proj", "description": "x" * 2001},
            headers=owner_h,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/projects",
            json={"workspaceId": ws["id"], "name": "Valid Proj", "symbol": "s" * 81},
            headers=owner_h,
        ).status_code
        == 422
    )
    proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Valid Proj", "description": "Ok"},
        headers=owner_h,
    ).json()

    # Task description > 4000 rejected
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj["id"], "title": "Valid Task", "description": "x" * 4001},
            headers=owner_h,
        ).status_code
        == 422
    )

    # Blank settings userRole rejected
    assert (
        client.patch(
            "/api/v1/settings",
            json={"userRole": "   "},
            headers=owner_h,
        ).status_code
        == 422
    )


def test_activity_isolation_cross_workspace_project_deletion_and_pii_protection(
    client, db_session_factory
):
    import pytest

    from app.core.exceptions import ForbiddenError
    from app.models import Activity
    from app.repositories import (
        ActivityRepository,
        MemberRepository,
        NotificationRepository,
        ProjectRepository,
        TaskRepository,
        UserRepository,
        WorkspaceRepository,
    )
    from app.services import ActivityService, AuthorizationService

    # 8. Unauthenticated requests receive 401
    assert client.get("/api/v1/activities").status_code == 401

    alice_h, alice_payload = _register(client, "Alice Activity", "alice_act@example.com")
    bob_h, bob_payload = _register(client, "Bob Activity", "bob_act@example.com")
    carol_h, carol_payload = _register(client, "Carol Activity", "carol_act@example.com")
    alice_id = alice_payload["user"]["memberId"]
    bob_id = bob_payload["user"]["memberId"]
    carol_id = carol_payload["user"]["memberId"]

    # Create Workspace 1 shared by Alice and Bob
    ws1 = client.post(
        "/api/v1/workspaces",
        json={"name": "Shared WS One"},
        headers=alice_h,
    ).json()
    _invite_and_accept_workspace(
        client, alice_h, ws1["id"], "bob_act@example.com", bob_h, role="Member"
    )
    shared_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "Shared Project A", "memberIds": [bob_id]},
        headers=alice_h,
    ).json()
    hidden_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "Hidden Project D"},
        headers=alice_h,
    ).json()
    shared_task = client.post(
        "/api/v1/tasks",
        json={"projectId": shared_proj["id"], "title": "Shared Visible Task"},
        headers=alice_h,
    ).json()
    hidden_task = client.post(
        "/api/v1/tasks",
        json={"projectId": hidden_proj["id"], "title": "Secret Project D Task"},
        headers=alice_h,
    ).json()
    client.post(
        f"/api/v1/tasks/{hidden_task['id']}/comments",
        json={"text": "Secret Project D Comment"},
        headers=alice_h,
    )

    # Create private Workspace 2 (Alice + Carol only; Bob is NOT a member)
    ws2 = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Secret WS Two"},
        headers=alice_h,
    ).json()
    _invite_and_accept_workspace(
        client, alice_h, ws2["id"], "carol_act@example.com", carol_h, role="Member"
    )
    client.post(
        "/api/v1/members",
        json={
            "name": "Private Hire",
            "email": "private.hire@example.com",
            "role": "Member",
            "workspaceIds": [ws2["id"]],
        },
        headers=alice_h,
    )
    ws2_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws2["id"], "name": "Private WS2 Project"},
        headers=alice_h,
    ).json()
    ws2_task = client.post(
        "/api/v1/tasks",
        json={"projectId": ws2_proj["id"], "title": "Private WS2 Task"},
        headers=alice_h,
    ).json()
    assert client.delete(f"/api/v1/tasks/{ws2_task['id']}", headers=alice_h).status_code == 204
    assert client.delete(f"/api/v1/projects/{ws2_proj['id']}", headers=alice_h).status_code == 204
    assert client.delete(f"/api/v1/workspaces/{ws2['id']}", headers=alice_h).status_code == 204

    # 1. Completely unrelated user (David) sees zero activities from Alice/Bob/Carol
    david_h, david_payload = _register(client, "David Unrelated", "david_act@example.com")
    david_acts = client.get("/api/v1/activities", headers=david_h).json()
    assert all(a["actorId"] == david_payload["user"]["memberId"] for a in david_acts)
    assert client.get(f"/api/v1/activities?workspaceId={ws1['id']}", headers=david_h).status_code == 403
    assert client.get(f"/api/v1/activities?projectId={shared_proj['id']}", headers=david_h).status_code == 403

    # 2, 3, 4, 7. Bob shares WS1 with Alice, so Bob sees ONLY WS1 + Shared Project A activities;
    # Bob NEVER sees WS2 activities, Hidden Project D activities, or any user/member email PII.
    bob_acts = client.get("/api/v1/activities", headers=bob_h).json()
    bob_blob = " ".join(
        f"{a.get('message', '')} {a.get('detail', '')} {a.get('commentText', '')}"
        for a in bob_acts
    )
    assert "Shared WS One" in bob_blob
    assert "Shared Visible Task" in bob_blob
    for forbidden_text in (
        "Alice Secret WS Two",
        "Private WS2 Project",
        "Private WS2 Task",
        "Private Hire",
        "private.hire@example.com",
        "alice_act@example.com",
        "bob_act@example.com",
        "carol_act@example.com",
        "Hidden Project D",
        "Secret Project D Task",
        "Secret Project D Comment",
    ):
        assert forbidden_text not in bob_blob
    assert all(a.get("workspaceId") in {ws1["id"], None} for a in bob_acts)
    assert all(a.get("projectId") != hidden_proj["id"] for a in bob_acts)
    assert client.get(f"/api/v1/activities?workspaceId={ws2['id']}", headers=bob_h).status_code in {403, 404}
    assert client.get(f"/api/v1/activities?projectId={hidden_proj['id']}", headers=bob_h).status_code == 403

    # Also verify Carol (no WS1 access) cannot see WS1 or Alice's registration/private events
    carol_acts = client.get("/api/v1/activities", headers=carol_h).json()
    carol_blob = " ".join(
        f"{a.get('message', '')} {a.get('detail', '')} {a.get('commentText', '')}"
        for a in carol_acts
    )
    assert "Shared WS One" not in carol_blob
    assert "Shared Visible Task" not in carol_blob
    assert "alice_act@example.com" not in carol_blob
    assert "private.hire@example.com" not in carol_blob

    # 5. Deleting Hidden Project D removes its historical activities and NEVER leaks project name to Bob
    assert client.delete(f"/api/v1/projects/{hidden_proj['id']}", headers=alice_h).status_code == 204
    with db_session_factory() as db:
        remaining_hidden = db.scalars(
            select(Activity).where(Activity.project_id == hidden_proj["id"])
        ).all()
        assert remaining_hidden == []

    bob_after_hidden_delete = client.get("/api/v1/activities", headers=bob_h).json()
    assert not any(
        "Hidden Project D" in (a.get("detail") or "") or a.get("message") == "deleted project"
        for a in bob_after_hidden_delete
    )
    # Alice (who deleted it) still retains her own private deletion audit item
    alice_after_hidden_delete = client.get("/api/v1/activities", headers=alice_h).json()
    assert any(
        a.get("message") == "deleted project" and a.get("detail") == "Hidden Project D"
        for a in alice_after_hidden_delete
    )

    # Normal authorized task delete & workspaceId filter continue working
    assert client.delete(f"/api/v1/tasks/{shared_task['id']}", headers=alice_h).status_code == 204
    ws1_filtered = client.get(
        "/api/v1/activities",
        params={"workspaceId": ws1["id"], "type": "update", "q": "Shared Visible Task"},
        headers=bob_h,
    )
    assert ws1_filtered.status_code == 200
    assert len(ws1_filtered.json()) == 1
    assert ws1_filtered.json()[0]["workspaceId"] == ws1["id"]

    # 6. Removing Bob from Shared Project A immediately revokes project activity access
    assert (
        client.delete(
            f"/api/v1/projects/{shared_proj['id']}/members/{bob_id}",
            headers=alice_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/activities?projectId={shared_proj['id']}", headers=bob_h).status_code == 403
    bob_after_proj_removal = client.get("/api/v1/activities", headers=bob_h).json()
    assert all(a.get("projectId") != shared_proj["id"] for a in bob_after_proj_removal)
    assert any(a.get("workspaceId") == ws1["id"] for a in bob_after_proj_removal)

    # Removing Bob from Workspace 1 immediately revokes all WS1 activity access
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws1['id']}/members/{bob_id}",
            headers=alice_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/activities?workspaceId={ws1['id']}", headers=bob_h).status_code == 403
    bob_after_ws_removal = client.get("/api/v1/activities", headers=bob_h).json()
    assert all(a.get("workspaceId") != ws1["id"] for a in bob_after_ws_removal)
    assert all(a["actorId"] == bob_id for a in bob_after_ws_removal)

    # 9. Missing authorization context fails closed in both Service and Repository
    with db_session_factory() as db:
        act_repo = ActivityRepository(db)
        mem_repo = MemberRepository(db)
        noti_repo = NotificationRepository(db)
        authz = AuthorizationService(
            WorkspaceRepository(db),
            ProjectRepository(db),
            TaskRepository(db),
            mem_repo,
            UserRepository(db),
        )
        no_authz_svc = ActivityService(act_repo, mem_repo, noti_repo, authz=None)
        with pytest.raises(ForbiddenError):
            no_authz_svc.list_activities_paginated(actor_member_id=alice_id)

        svc = ActivityService(act_repo, mem_repo, noti_repo, authz=authz)
        with pytest.raises(ForbiddenError):
            svc.list_activities_paginated(actor_member_id=None)

        with pytest.raises(ValueError):
            act_repo.list_all_with_total()


def test_alembic_migration_activity_workspace_scope_preserves_historical_rows(
    tmp_path, monkeypatch
):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text

    from app.core.config import get_settings

    mig_db = tmp_path / "activity_migration.db"
    db_url = f"sqlite:///{mig_db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    try:
        eng = create_engine(db_url, future=True)
        with eng.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE members ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "name VARCHAR(120) NOT NULL, "
                    "initials VARCHAR(8) NOT NULL, "
                    "email VARCHAR(255) NOT NULL UNIQUE, "
                    "role VARCHAR(80) NOT NULL, "
                    "palette_index INTEGER NOT NULL DEFAULT 0)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE workspaces ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "owner_id VARCHAR(64) REFERENCES members(id) ON DELETE SET NULL, "
                    "name VARCHAR(160) NOT NULL, "
                    "description TEXT NOT NULL DEFAULT '', "
                    "theme_id VARCHAR(32) NOT NULL DEFAULT 'product', "
                    "created_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE projects ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "workspace_id VARCHAR(64) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE, "
                    "name VARCHAR(160) NOT NULL, "
                    "description TEXT NOT NULL DEFAULT '', "
                    "due_date VARCHAR(10) NOT NULL DEFAULT '', "
                    "symbol VARCHAR(80) NOT NULL DEFAULT 'fa-solid fa-folder-open', "
                    "variant VARCHAR(20) NOT NULL DEFAULT 'green', "
                    "created_at DATETIME NOT NULL)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE tasks ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "project_id VARCHAR(64) NOT NULL REFERENCES projects(id) ON DELETE CASCADE, "
                    "title VARCHAR(240) NOT NULL, "
                    "description TEXT NOT NULL DEFAULT '', "
                    "status VARCHAR(32) NOT NULL DEFAULT 'todo', "
                    "priority VARCHAR(20) NOT NULL DEFAULT 'medium', "
                    "due_date VARCHAR(10) NOT NULL DEFAULT '', "
                    "assignee_id VARCHAR(64) REFERENCES members(id) ON DELETE SET NULL, "
                    "created_at DATETIME NOT NULL, "
                    "completed_at DATETIME)"
                )
            )
            conn.execute(
                text(
                    "CREATE TABLE activities ("
                    "id VARCHAR(64) PRIMARY KEY, "
                    "type VARCHAR(32) NOT NULL, "
                    "actor_id VARCHAR(64), "
                    "project_id VARCHAR(64), "
                    "task_id VARCHAR(64), "
                    "message VARCHAR(255) NOT NULL, "
                    "comment_text TEXT, "
                    "detail VARCHAR(255), "
                    "created_at DATETIME NOT NULL)"
                )
            )
            conn.execute(text("CREATE INDEX ix_activities_type ON activities (type)"))
            conn.execute(text("CREATE INDEX ix_activities_actor_id ON activities (actor_id)"))
            conn.execute(text("CREATE INDEX ix_activities_project_id ON activities (project_id)"))
            conn.execute(text("CREATE INDEX ix_activities_created_at ON activities (created_at)"))

            conn.execute(
                text(
                    "INSERT INTO members (id, name, initials, email, role, palette_index) "
                    "VALUES ('m-hist', 'Hist User', 'HU', 'hist@example.com', 'Owner', 0)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO workspaces (id, owner_id, name, description, theme_id, created_at) "
                    "VALUES ('ws-hist', 'm-hist', 'Hist WS', '', 'product', CURRENT_TIMESTAMP)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO projects (id, workspace_id, name, created_at) "
                    "VALUES ('proj-hist', 'ws-hist', 'Hist Proj', CURRENT_TIMESTAMP)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO activities (id, type, actor_id, project_id, task_id, message, detail, created_at) "
                    "VALUES "
                    "('act-proj', 'create', 'm-hist', 'proj-hist', NULL, 'created a new project', 'Hist Proj', CURRENT_TIMESTAMP), "
                    "('act-ws-legacy', 'create', 'm-hist', NULL, NULL, 'created a new workspace', 'Legacy WS', CURRENT_TIMESTAMP), "
                    "('act-orphan', 'update', 'm-hist', 'proj-gone', 'task-gone', 'deleted a task', 'Old Task', CURRENT_TIMESTAMP)"
                )
            )
        eng.dispose()

        alembic_cfg = Config("alembic.ini")
        command.stamp(alembic_cfg, "33ad0be21921")
        command.upgrade(alembic_cfg, "head")

        check_eng = create_engine(db_url, future=True)
        with check_eng.connect() as conn:
            rows = {
                row[0]: (row[1], row[2], row[3], row[4])
                for row in conn.execute(
                    text("SELECT id, actor_id, workspace_id, project_id, task_id FROM activities")
                ).all()
            }
            assert len(rows) == 3
            assert rows["act-proj"] == ("m-hist", "ws-hist", "proj-hist", None)
            assert rows["act-ws-legacy"] == ("m-hist", None, None, None)
            assert rows["act-orphan"] == ("m-hist", None, None, None)
        insp = inspect(check_eng)
        activity_indexes = {idx["name"] for idx in insp.get_indexes("activities")}
        assert "ix_activities_workspace_id" in activity_indexes
        assert "ix_activities_task_id" in activity_indexes
        fk_cols = {tuple(fk["constrained_columns"]) for fk in insp.get_foreign_keys("activities")}
        assert {("actor_id",), ("workspace_id",), ("project_id",), ("task_id",)}.issubset(fk_cols)
        check_eng.dispose()

        # Verify clean downgrade and re-upgrade roundtrip
        command.downgrade(alembic_cfg, "33ad0be21921")
        command.upgrade(alembic_cfg, "head")
    finally:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        get_settings.cache_clear()


def test_p1_scoped_member_protection_and_workspace_scoped_task_reassignment(
    client, db_session_factory
):
    from app.models import Task
    alice_h, alice_payload = _register(client, "Alice P1", "alice_p1@example.com")
    bob_h, bob_payload = _register(client, "Bob P1", "bob_p1@example.com")
    eve_h, eve_payload = _register(client, "Eve P1", "eve_p1@example.com")
    dave_h, dave_payload = _register(client, "Dave P1", "dave_p1@example.com")
    alice_id = alice_payload["user"]["memberId"]
    bob_id = bob_payload["user"]["memberId"]
    eve_id = eve_payload["user"]["memberId"]
    dave_id = dave_payload["user"]["memberId"]

    # Alice owns WS1; Bob owns private WS2 (with Eve as Member)
    ws1 = client.post("/api/v1/workspaces", json={"name": "Alice WS1"}, headers=alice_h).json()
    ws2 = client.post("/api/v1/workspaces", json={"name": "Bob Private WS2"}, headers=bob_h).json()

    # Bob, Eve, and Dave join WS1; Eve also joins Bob's private WS2.
    # Dave belongs ONLY to WS1, yet Alice must still not globally edit/delete Dave's User-linked Member.
    _invite_and_accept_workspace(client, alice_h, ws1["id"], "bob_p1@example.com", bob_h, role="Member")
    _invite_and_accept_workspace(client, alice_h, ws1["id"], "eve_p1@example.com", eve_h, role="Member")
    _invite_and_accept_workspace(client, alice_h, ws1["id"], "dave_p1@example.com", dave_h, role="Member")
    _invite_and_accept_workspace(client, bob_h, ws2["id"], "eve_p1@example.com", eve_h, role="Member")

    # Promote Bob to WS1 Admin so Bob can create projects in WS1 where Alice is NOT a ProjectMember
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws1['id']}/members/{bob_id}",
            json={"role": "Admin"},
            headers=alice_h,
        ).status_code
        == 200
    )

    # Create projects and tasks in both workspaces
    ws1_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "WS1 Proj", "memberIds": [bob_id, eve_id]},
        headers=alice_h,
    ).json()
    bob_ws1_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "Bob Owned WS1 Proj", "memberIds": [bob_id, dave_id]},
        headers=bob_h,
    ).json()
    dave_solo_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "Bob Solo WS1 Proj", "memberIds": [bob_id]},
        headers=bob_h,
    ).json()
    ws2_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws2["id"], "name": "WS2 Secret Proj", "memberIds": [eve_id]},
        headers=bob_h,
    ).json()

    ws1_bob_task = client.post(
        "/api/v1/tasks",
        json={"projectId": ws1_proj["id"], "title": "Bob WS1 Task", "assigneeId": bob_id},
        headers=alice_h,
    ).json()
    ws1_eve_task = client.post(
        "/api/v1/tasks",
        json={"projectId": ws1_proj["id"], "title": "Eve WS1 Task", "assigneeId": eve_id},
        headers=alice_h,
    ).json()
    bob_ws1_dave_task = client.post(
        "/api/v1/tasks",
        json={"projectId": bob_ws1_proj["id"], "title": "Dave BobProj Task", "assigneeId": dave_id},
        headers=bob_h,
    ).json()
    bob_solo_task = client.post(
        "/api/v1/tasks",
        json={"projectId": dave_solo_proj["id"], "title": "Bob SoloProj Task", "assigneeId": bob_id},
        headers=bob_h,
    ).json()
    ws2_bob_task = client.post(
        "/api/v1/tasks",
        json={"projectId": ws2_proj["id"], "title": "Bob WS2 Private Task", "assigneeId": bob_id},
        headers=bob_h,
    ).json()
    ws2_eve_task = client.post(
        "/api/v1/tasks",
        json={"projectId": ws2_proj["id"], "title": "Eve WS2 Private Task", "assigneeId": eve_id},
        headers=bob_h,
    ).json()

    # 1 & 2. Alice cannot globally edit or delete ANY User-linked Member (neither multi-workspace Bob/Eve nor single-workspace Dave)
    assert client.delete(f"/api/v1/members/{dave_id}", headers=alice_h).status_code == 403
    assert (
        client.patch(
            f"/api/v1/members/{dave_id}",
            json={"name": "Hijacked Dave", "role": "Admin"},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/members/{bob_id}", headers=alice_h).status_code == 403
    assert (
        client.patch(
            f"/api/v1/members/{bob_id}",
            json={"name": "Hijacked Bob", "email": "hijacked_bob@example.com"},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/members/{eve_id}", headers=alice_h).status_code == 403
    assert (
        client.patch(
            f"/api/v1/members/{eve_id}",
            json={"name": "Hijacked Eve", "role": "Admin"},
            headers=alice_h,
        ).status_code
        == 403
    )

    # Bob and Eve profiles & WS2 remain completely untouched
    bob_me = client.get("/api/v1/auth/me", headers=bob_h).json()
    assert bob_me["fullName"] == "Bob P1"
    assert bob_me["memberId"] == bob_id

    # Removing Dave first: bob_ws1_proj is owned by Bob (Alice is NOT a ProjectMember of bob_ws1_proj),
    # so Dave's task in bob_ws1_proj must reassign to Bob (validated ProjectMember), NOT Alice.
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws1['id']}/members/{dave_id}", headers=alice_h
        ).status_code
        == 204
    )
    assert (
        client.get(f"/api/v1/tasks/{bob_ws1_dave_task['id']}", headers=bob_h).json()["assigneeId"]
        == bob_id
    )

    # 3 & 4. Removing Bob (DELETE /workspaces/.../members) and Eve (PATCH /workspaces/... memberIds)
    # from WS1 leaves their global Member/User accounts and WS2 intact.
    # For projects where a valid ProjectMember remains (ws1_proj -> Alice), tasks reassign to Alice.
    # For projects with NO remaining ProjectMember (dave_solo_proj where only Bob was a member),
    # tasks become unassigned (None) instead of being assigned outside the project to ws1.owner_id or m-ts.
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws1['id']}/members/{bob_id}", headers=alice_h
        ).status_code
        == 204
    )
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws1['id']}",
            json={"memberIds": [alice_id]},
            headers=alice_h,
        ).status_code
        == 200
    )

    assert client.get(f"/api/v1/workspaces/{ws1['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/workspaces/{ws1['id']}", headers=eve_h).status_code == 403
    assert client.get(f"/api/v1/workspaces/{ws2['id']}", headers=bob_h).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws2['id']}", headers=eve_h).status_code == 200
    assert client.get("/api/v1/auth/me", headers=bob_h).json()["memberId"] == bob_id
    assert client.get("/api/v1/auth/me", headers=eve_h).json()["memberId"] == eve_id

    # WS1 project tasks where Alice IS ProjectMember reassign to Alice;
    # Bob's solo project (where Alice is NOT a ProjectMember) keeps Alice blocked (403) and unassigns the task (None)
    ws1_bob_task_after = client.get(f"/api/v1/tasks/{ws1_bob_task['id']}", headers=alice_h).json()
    ws1_eve_task_after = client.get(f"/api/v1/tasks/{ws1_eve_task['id']}", headers=alice_h).json()
    assert ws1_bob_task_after["assigneeId"] == alice_id
    assert ws1_eve_task_after["assigneeId"] == alice_id
    assert ws1_bob_task_after["assigneeId"] != "m-ts"
    assert client.get(f"/api/v1/tasks/{bob_solo_task['id']}", headers=alice_h).status_code == 403
    with db_session_factory() as db:
        solo_task_row = db.get(Task, bob_solo_task["id"])
        assert solo_task_row is not None
        assert solo_task_row.assignee_id is None

    # WS2 tasks remain assigned to Bob and Eve
    assert client.get(f"/api/v1/tasks/{ws2_bob_task['id']}", headers=bob_h).json()["assigneeId"] == bob_id
    assert client.get(f"/api/v1/tasks/{ws2_eve_task['id']}", headers=bob_h).json()["assigneeId"] == eve_id

    # Single-workspace member deletion reassigns tasks to WS1 owner (Alice), never m-ts
    frank = client.post(
        "/api/v1/members",
        json={"name": "Frank Local", "email": "frank_p1@example.com", "workspaceIds": [ws1["id"]]},
        headers=alice_h,
    ).json()
    frank_task = client.post(
        "/api/v1/tasks",
        json={"projectId": ws1_proj["id"], "title": "Frank WS1 Task", "assigneeId": frank["id"]},
        headers=alice_h,
    ).json()
    assert client.delete(f"/api/v1/members/{frank['id']}", headers=alice_h).status_code == 204
    assert client.get(f"/api/v1/tasks/{frank_task['id']}", headers=alice_h).json()["assigneeId"] == alice_id


def test_p2_prevent_workspace_member_injection_and_consent_invitations(
    client, db_session_factory
):
    from datetime import datetime, timedelta, timezone
    from app.core.security import hash_token
    from app.models import WorkspaceInvitation

    alice_h, alice_payload = _register(client, "Alice P2", "alice_p2@example.com")
    victim_h, victim_payload = _register(client, "Victim P2", "victim_p2@example.com")
    stranger_h, _ = _register(client, "Stranger P2", "stranger_p2@example.com")
    alice_id = alice_payload["user"]["memberId"]
    victim_id = victim_payload["user"]["memberId"]

    # 5. External memberIds cannot be injected during workspace creation
    create_inject = client.post(
        "/api/v1/workspaces",
        json={"name": "Injected Create WS", "memberIds": [victim_id]},
        headers=alice_h,
    )
    assert create_inject.status_code == 403
    assert client.get("/api/v1/workspaces", headers=victim_h).json() == []

    # 6. External memberIds cannot be injected during workspace update
    ws1 = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Legit WS"},
        headers=alice_h,
    ).json()
    update_inject = client.patch(
        f"/api/v1/workspaces/{ws1['id']}",
        json={"memberIds": [alice_id, victim_id]},
        headers=alice_h,
    )
    assert update_inject.status_code == 403
    assert client.get(f"/api/v1/workspaces/{ws1['id']}", headers=victim_h).status_code == 403

    # 7. External memberId cannot be added directly via workspace member invite endpoint
    direct_inject = client.post(
        f"/api/v1/workspaces/{ws1['id']}/members",
        json={"memberId": victim_id, "role": "Member"},
        headers=alice_h,
    )
    assert direct_inject.status_code == 403

    # Email enumeration prevented on POST /members for external accounts
    enum_attempt = client.post(
        "/api/v1/members",
        json={"name": "Probe", "email": "victim_p2@example.com", "workspaceIds": [ws1["id"]]},
        headers=alice_h,
    )
    assert enum_attempt.status_code == 400
    assert "already exists" not in enum_attempt.json()["detail"].lower()

    # 8. Inviting with elevated role (Admin) is rejected (Member role only on initial invite)
    elevated_inv = client.post(
        f"/api/v1/workspaces/{ws1['id']}/invitations",
        json={"email": "victim_p2@example.com", "role": "Admin"},
        headers=alice_h,
    )
    assert elevated_inv.status_code == 422

    # Consent-based email invitation prevents email enumeration & enforces token binding
    nonexistent_inv = client.post(
        f"/api/v1/workspaces/{ws1['id']}/invitations",
        json={"email": "does_not_exist@example.com", "role": "Member"},
        headers=alice_h,
    )
    mixed_case_inv = client.post(
        f"/api/v1/workspaces/{ws1['id']}/invitations",
        json={"email": "Victim_P2@Example.COM", "role": "Member"},
        headers=alice_h,
    )
    assert mixed_case_inv.status_code == 202
    superseded_token = extract_latest_email_token(client, "Victim_P2@Example.COM")

    victim_inv = client.post(
        f"/api/v1/workspaces/{ws1['id']}/invitations",
        json={"email": "victim_p2@example.com", "role": "Member"},
        headers=alice_h,
    )
    assert nonexistent_inv.status_code == 202
    assert victim_inv.status_code == 202
    assert nonexistent_inv.json() == victim_inv.json()

    victim_token = extract_latest_email_token(client, "victim_p2@example.com")
    with db_session_factory() as db:
        inv_latest = db.scalar(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.token_hash == hash_token(victim_token)
            )
        )
        assert inv_latest is not None
        assert inv_latest.invited_email == "victim_p2@example.com"

    # Prior mixed-case pending invitation was invalidated case-insensitively
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": superseded_token},
            headers=victim_h,
        ).status_code
        == 400
    )

    # Stranger cannot steal and accept Victim's invitation
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": victim_token},
            headers=stranger_h,
        ).status_code
        == 403
    )

    # Victim consents & accepts -> joins WS1 as Member
    accepted = client.post(
        "/api/v1/workspaces/invitations/accept",
        json={"token": victim_token},
        headers=victim_h,
    )
    assert accepted.status_code == 200
    assert accepted.json()["memberId"] == victim_id
    assert accepted.json()["role"] == "Member"

    # Workspace membership alone does NOT grant access to every project inside that workspace
    ws1_private_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "WS1 Private Project"},
        headers=alice_h,
    ).json()
    assert client.get(f"/api/v1/projects/{ws1_private_proj['id']}", headers=victim_h).status_code == 403

    # Replaying accepted token fails
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": victim_token},
            headers=victim_h,
        ).status_code
        == 400
    )

    # Inviting already-member email still returns identical 202 generic message (no enumeration)
    already_inv = client.post(
        f"/api/v1/workspaces/{ws1['id']}/invitations",
        json={"email": "victim_p2@example.com", "role": "Member"},
        headers=alice_h,
    )
    assert already_inv.status_code == 202
    assert already_inv.json() == nonexistent_inv.json()

    # Expired invitation rejected cleanly
    assert (
        client.post(
            f"/api/v1/workspaces/{ws1['id']}/invitations",
            json={"email": "stranger_p2@example.com", "role": "Member"},
            headers=alice_h,
        ).status_code
        == 202
    )
    stranger_token = extract_latest_email_token(client, "stranger_p2@example.com")
    with db_session_factory() as db:
        inv_row = db.scalar(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.token_hash == hash_token(stranger_token)
            )
        )
        inv_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": stranger_token},
            headers=stranger_h,
        ).status_code
        == 400
    )

    # Already-known co-member (Victim shares WS1 with Alice) CANNOT be silently added
    # to another workspace via create, update memberIds, or direct /members without consent -> 403
    ws_other = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Second WS"},
        headers=alice_h,
    )
    assert ws_other.status_code == 201
    ws_other_id = ws_other.json()["id"]

    assert (
        client.post(
            "/api/v1/workspaces",
            json={"name": "Alice CoMember Inject WS", "memberIds": [victim_id]},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_other_id}",
            json={"memberIds": [alice_id, victim_id]},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_other_id}/members",
            json={"memberId": victim_id, "role": "Admin"},
            headers=alice_h,
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/workspaces/{ws_other_id}", headers=victim_h).status_code == 403

    # Co-member joins second workspace ONLY via email invitation + acceptance, always with Member role;
    # attempting to escalate role on /invitations/accept is rejected (422)
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_other_id}/invitations",
            json={"email": "victim_p2@example.com", "role": "Admin"},
            headers=alice_h,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_other_id}/invitations",
            json={"email": "victim_p2@example.com", "role": "Member"},
            headers=alice_h,
        ).status_code
        == 202
    )
    ws_other_token = extract_latest_email_token(client, "victim_p2@example.com")
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": ws_other_token, "role": "Admin"},
            headers=victim_h,
        ).status_code
        == 422
    )
    accepted_other = client.post(
        "/api/v1/workspaces/invitations/accept",
        json={"token": ws_other_token},
        headers=victim_h,
    )
    assert accepted_other.status_code == 200
    assert accepted_other.json()["role"] == "Member"

    # Consented co-member role promotion and removal in WS1 work cleanly
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws1['id']}/members/{victim_id}",
            json={"role": "Admin"},
            headers=alice_h,
        ).status_code
        == 200
    )
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws1['id']}/members/{victim_id}",
            headers=alice_h,
        ).status_code
        == 204
    )


def test_p3_comment_author_spoofing_and_membership_enforcement(client):
    alice_h, alice_payload = _register(client, "Alice P3", "alice_p3@example.com")
    bob_h, bob_payload = _register(client, "Bob P3", "bob_p3@example.com")
    eve_h, eve_payload = _register(client, "Eve P3", "eve_p3@example.com")
    outsider_h, outsider_payload = _register(client, "Outsider P3", "outsider_p3@example.com")

    alice_id = alice_payload["user"]["memberId"]
    bob_id = bob_payload["user"]["memberId"]
    eve_id = eve_payload["user"]["memberId"]
    outsider_id = outsider_payload["user"]["memberId"]

    ws = client.post("/api/v1/workspaces", json={"name": "P3 Workspace"}, headers=alice_h).json()
    _invite_and_accept_workspace(client, alice_h, ws["id"], "bob_p3@example.com", bob_h)
    _invite_and_accept_workspace(client, alice_h, ws["id"], "eve_p3@example.com", eve_h)

    proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "P3 Project", "memberIds": [bob_id]},
        headers=alice_h,
    ).json()
    client.post(
        f"/api/v1/projects/{proj['id']}/members",
        json={"memberId": eve_id, "role": "Viewer"},
        headers=alice_h,
    )
    task = client.post(
        "/api/v1/tasks",
        json={"projectId": proj["id"], "title": "Comment Guard Task"},
        headers=alice_h,
    ).json()

    orphan = client.post(
        "/api/v1/members",
        json={"name": "Orphan Member", "email": "orphan_p3@example.com", "workspaceIds": [ws["id"]]},
        headers=alice_h,
    ).json()

    # Impersonation attempts -> 403 (same project, outsider, unknown, and orphan member)
    for spoof_id in (alice_id, eve_id, outsider_id, orphan["id"], "m-nonexistent"):
        res = client.post(
            f"/api/v1/tasks/{task['id']}/comments",
            json={"text": "Impersonated comment", "authorId": spoof_id},
            headers=bob_h,
        )
        assert res.status_code == 403

    # Non-project-member outsider and Viewer cannot comment at all -> 403
    assert (
        client.post(
            f"/api/v1/tasks/{task['id']}/comments",
            json={"text": "Outsider comment"},
            headers=outsider_h,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/tasks/{task['id']}/comments",
            json={"text": "Viewer comment"},
            headers=eve_h,
        ).status_code
        == 403
    )

    # Legitimate comment derives authorId exclusively from authenticated actor (bob_id)
    valid = client.post(
        f"/api/v1/tasks/{task['id']}/comments",
        json={"text": "Legit Bob comment"},
        headers=bob_h,
    )
    assert valid.status_code == 201
    assert valid.json()["authorId"] == bob_id

    acts = client.get(
        "/api/v1/activities",
        params={"projectId": proj["id"], "type": "comment"},
        headers=alice_h,
    ).json()
    assert acts[-1]["actorId"] == bob_id

