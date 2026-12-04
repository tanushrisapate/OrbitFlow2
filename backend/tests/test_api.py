def test_health_endpoints(client):
    res_v1 = client.get("/api/v1/health")
    assert res_v1.status_code == 200
    assert res_v1.json() == {"status": "ok"}

    res_root = client.get("/health")
    assert res_root.status_code == 200
    assert res_root.json() == {"status": "ok"}


def test_workspace_crud_and_cascade_delete(client):
    # Create workspace
    ws_res = client.post(
        "/api/v1/workspaces",
        json={"name": "QA Backend WS", "description": "Temp workspace", "themeId": "ai"},
    )
    assert ws_res.status_code == 201
    ws = ws_res.json()
    assert ws["name"] == "QA Backend WS"
    assert ws["themeId"] == "ai"
    assert len(ws["memberIds"]) >= 1

    # Update workspace
    patch_res = client.patch(
        f"/api/v1/workspaces/{ws['id']}",
        json={"name": "QA Backend WS Updated"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "QA Backend WS Updated"

    # Create project & task under workspace
    proj_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Cascade Project"},
    )
    assert proj_res.status_code == 201
    proj = proj_res.json()
    assert proj["dueDate"]  # dynamic default YYYY-MM-DD

    task_res = client.post(
        "/api/v1/tasks",
        json={"projectId": proj["id"], "title": "Cascade Task", "priority": "high"},
    )
    assert task_res.status_code == 201
    task = task_res.json()

    # Delete workspace -> cascades to project and task
    del_res = client.delete(f"/api/v1/workspaces/{ws['id']}")
    assert del_res.status_code == 204

    projects = client.get("/api/v1/projects", params={"workspaceId": ws["id"]}).json()
    assert projects == []

    tasks = client.get("/api/v1/tasks", params={"projectId": proj["id"]}).json()
    assert tasks == []

    all_task_ids = {t["id"] for t in client.get("/api/v1/tasks").json()}
    assert task["id"] not in all_task_ids


def test_project_crud_and_cascade_delete(client):
    proj_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": "ws-product", "name": "Temp Proj", "variant": "yellow"},
    )
    assert proj_res.status_code == 201
    proj = proj_res.json()

    task_res = client.post(
        "/api/v1/tasks",
        json={"projectId": proj["id"], "title": "Child Task"},
    )
    assert task_res.status_code == 201

    patch_res = client.patch(f"/api/v1/projects/{proj['id']}", json={"name": "Renamed Proj"})
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Renamed Proj"

    del_res = client.delete(f"/api/v1/projects/{proj['id']}")
    assert del_res.status_code == 204

    tasks = client.get("/api/v1/tasks", params={"projectId": proj["id"]}).json()
    assert tasks == []


def test_tasks_status_comments_filters_and_validation(client):
    # Blank title fails validation
    bad_res = client.post("/api/v1/tasks", json={"projectId": "proj-orbitflow", "title": "   "})
    assert bad_res.status_code == 422

    # Create task
    create_res = client.post(
        "/api/v1/tasks",
        json={
            "projectId": "proj-orbitflow",
            "title": "Verify FastAPI routes",
            "priority": "high",
            "status": "todo",
        },
    )
    assert create_res.status_code == 201
    task = create_res.json()
    assert task["completedAt"] is None

    # Move task to done -> completedAt set + activity recorded
    done_res = client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "done"})
    assert done_res.status_code == 200
    assert done_res.json()["completedAt"] is not None

    # Add comment
    comment_res = client.post(
        f"/api/v1/tasks/{task['id']}/comments",
        json={"text": "Looks solid!"},
    )
    assert comment_res.status_code == 201
    assert comment_res.json()["text"] == "Looks solid!"

    # Filter tasks by query & priority
    filtered = client.get(
        "/api/v1/tasks",
        params={"projectId": "proj-orbitflow", "priority": "high", "q": "FastAPI"},
    ).json()
    assert len(filtered) == 1
    assert len(filtered[0]["comments"]) == 1

    # Delete task
    assert client.delete(f"/api/v1/tasks/{task['id']}").status_code == 204


def test_members_analytics_notifications_and_settings(client):
    # Create member
    m_res = client.post(
        "/api/v1/members",
        json={
            "name": "Kabir Mehta",
            "email": "kabir@orbitflow.com",
            "role": "Member",
            "workspaceIds": ["ws-product"],
        },
    )
    assert m_res.status_code == 201
    member = m_res.json()
    assert member["initials"] == "KM"

    # Duplicate email rejected
    dup_res = client.post(
        "/api/v1/members",
        json={"name": "Another Kabir", "email": "KABIR@orbitflow.com"},
    )
    assert dup_res.status_code == 400

    # Assign task to member then remove member -> task reassigned to owner m-ts
    t_res = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Member Task", "assigneeId": member["id"]},
    ).json()
    assert client.delete(f"/api/v1/members/{member['id']}").status_code == 204

    tasks = client.get("/api/v1/tasks", params={"q": "Member Task"}).json()
    assert tasks[0]["assigneeId"] == "m-ts"

    # Cannot delete owner
    assert client.delete("/api/v1/members/m-ts").status_code == 400

    # Analytics summary
    analytics = client.get("/api/v1/analytics/summary", params={"period": "month"}).json()
    assert analytics["total"] >= 1
    assert len(analytics["trend"]) == 4

    # Notifications
    notis = client.get("/api/v1/notifications").json()
    assert len(notis) >= 1
    assert client.post("/api/v1/notifications/read-all").status_code == 200
    assert all(n["read"] for n in client.get("/api/v1/notifications").json())

    # Settings
    s_res = client.patch(
        "/api/v1/settings",
        json={"defaultView": "list", "showToasts": False},
    )
    assert s_res.status_code == 200
    assert s_res.json()["defaultView"] == "list"
    assert s_res.json()["showToasts"] is False
