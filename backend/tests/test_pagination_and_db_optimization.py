from sqlalchemy import inspect

from app.core.config import get_settings
from app.core.database import Base, build_engine
from tests.conftest import extract_latest_email_token


def _signup_and_login(client, full_name: str, email: str, password: str = "StrongPass123!") -> dict:
    reg = client.post(
        "/api/v1/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    token = extract_latest_email_token(client, email)
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return login.json()


def test_tasks_activities_notifications_pagination_headers_and_slicing(
    client, auth_headers_factory
):
    owner_login = _signup_and_login(client, "Pagination Owner", "pagination_owner@example.com")
    headers = {"Authorization": f"Bearer {owner_login['accessToken']}"}

    assignee_login = _signup_and_login(
        client, "Pagination Assignee", "pagination_assignee@example.com"
    )
    assignee_id = assignee_login["user"]["memberId"]
    assignee_headers = {"Authorization": f"Bearer {assignee_login['accessToken']}"}

    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Paginated WS", "description": "Testing pagination"},
        headers=headers,
    ).json()
    from tests.conftest import extract_latest_email_token

    assert (
        client.post(
            f"/api/v1/workspaces/{ws['id']}/invitations",
            json={"email": "pagination_assignee@example.com", "role": "Member"},
            headers=headers,
        ).status_code
        == 202
    )
    inv_token = extract_latest_email_token(client, "pagination_assignee@example.com")
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": inv_token},
            headers=assignee_headers,
        ).status_code
        == 200
    )
    proj = client.post(
        "/api/v1/projects",
        json={
            "workspaceId": ws["id"],
            "name": "Paginated Project",
            "memberIds": [assignee_id],
        },
        headers=headers,
    ).json()

    created_titles = ["Alpha Task", "Beta Task", "Gamma Task", "Delta Task", "Epsilon Task"]
    for title in created_titles:
        res = client.post(
            "/api/v1/tasks",
            json={
                "projectId": proj["id"],
                "title": title,
                "priority": "medium",
                "assigneeId": assignee_id,
            },
            headers=headers,
        )
        assert res.status_code == 201

    # Tasks pagination + sorting + X-Total-Count
    page1 = client.get(
        f"/api/v1/tasks?projectId={proj['id']}&sortBy=title&sortOrder=asc&limit=2&offset=0",
        headers=headers,
    )
    assert page1.status_code == 200
    assert page1.headers.get("X-Total-Count") == "5"
    assert [t["title"] for t in page1.json()] == ["Alpha Task", "Beta Task"]

    page2 = client.get(
        f"/api/v1/tasks?projectId={proj['id']}&sortBy=title&sortOrder=asc&limit=2&offset=2",
        headers=headers,
    )
    assert page2.status_code == 200
    assert page2.headers.get("X-Total-Count") == "5"
    assert [t["title"] for t in page2.json()] == ["Delta Task", "Epsilon Task"]

    # Activities pagination (at least 1 workspace + 1 project + 5 tasks = 7 activities)
    act_page1 = client.get("/api/v1/activities?limit=3&offset=0", headers=headers)
    assert act_page1.status_code == 200
    total_activities = int(act_page1.headers["X-Total-Count"])
    assert total_activities >= 7
    assert len(act_page1.json()) == 3

    act_page2 = client.get("/api/v1/activities?limit=3&offset=3", headers=headers)
    assert act_page2.status_code == 200
    assert int(act_page2.headers["X-Total-Count"]) == total_activities
    assert len(act_page2.json()) == 3
    assert {a["id"] for a in act_page1.json()}.isdisjoint({a["id"] for a in act_page2.json()})

    # Notifications pagination + unreadOnly filter (5 task assignment notifications for assignee)
    notif_page1 = client.get(
        "/api/v1/notifications?unreadOnly=true&limit=2&offset=0", headers=assignee_headers
    )
    assert notif_page1.status_code == 200
    assert int(notif_page1.headers["X-Total-Count"]) >= 5
    assert len(notif_page1.json()) == 2

    # Invalid pagination bounds -> 422 validation error
    assert client.get("/api/v1/tasks?limit=0", headers=headers).status_code == 422
    assert client.get("/api/v1/activities?offset=-1", headers=headers).status_code == 422


def test_database_indexes_constraints_and_pool_configuration(tmp_path):
    db_file = tmp_path / "inspect_schema.db"
    sqlite_engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=sqlite_engine)
    inspector = inspect(sqlite_engine)

    expected_indexes = {
        "tasks": {"ix_tasks_assignee_id", "ix_tasks_created_at", "ix_tasks_project_id"},
        "comments": {"ix_comments_task_id", "ix_comments_author_id"},
        "activities": {
            "ix_activities_actor_id",
            "ix_activities_created_at",
            "ix_activities_project_id",
            "ix_activities_workspace_id",
            "ix_activities_task_id",
        },
        "notifications": {"ix_notifications_recipient_id", "ix_notifications_project_id", "ix_notifications_created_at"},
        "workspace_invitations": {
            "ix_workspace_invitations_workspace_id",
            "ix_workspace_invitations_inviter_member_id",
            "ix_workspace_invitations_invited_email",
            "ix_workspace_invitations_token_hash",
            "ix_workspace_invitations_expires_at",
        },
    }
    for table, required_names in expected_indexes.items():
        actual_names = {idx["name"] for idx in inspector.get_indexes(table)}
        assert required_names.issubset(actual_names), f"{table} missing indexes: {required_names - actual_names}"

    # Verify uniqueness constraints on association tables
    pm_uniques = {tuple(u["column_names"]) for u in inspector.get_unique_constraints("project_members")}
    wm_pk = tuple(inspector.get_pk_constraint("workspace_members")["constrained_columns"])
    assert ("project_id", "member_id") in pm_uniques
    assert wm_pk == ("workspace_id", "member_id")
    sqlite_engine.dispose()

    # Verify PostgreSQL connection pool configuration parameters
    cfg = get_settings()
    pg_engine = build_engine("postgresql://user:pass@localhost:5432/unused_pool_test")
    try:
        assert pg_engine.pool.size() == cfg.db_pool_size
        assert pg_engine.pool._max_overflow == cfg.db_max_overflow
        assert pg_engine.pool._timeout == cfg.db_pool_timeout
        assert pg_engine.pool._recycle == cfg.db_pool_recycle
        assert pg_engine.pool._pre_ping is True
    finally:
        pg_engine.dispose()
