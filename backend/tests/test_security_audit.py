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

    # Invite Bob as workspace Member and create a project with Bob as Member
    assert (
        client.post(
            f"/api/v1/workspaces/{ws['id']}/members",
            json={"memberId": bob_id, "role": "Member"},
            headers=alice_h,
        ).status_code
        == 201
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

