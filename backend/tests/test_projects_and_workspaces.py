from datetime import date, timedelta


def test_project_crud_filtering_sorting_and_cascade(authed_client):
    client = authed_client
    # Create project in nonexistent workspace -> 404
    bad_ws = client.post(
        "/api/v1/projects", json={"workspaceId": "ws-missing", "name": "Invalid Proj"}
    )
    assert bad_ws.status_code == 404
    assert bad_ws.json() == {"detail": "Workspace not found."}

    # Create project
    proj_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": "ws-product", "name": "Alpha Release", "variant": "yellow"},
    )
    assert proj_res.status_code == 201
    proj = proj_res.json()
    assert proj["dueDate"] == (date.today() + timedelta(days=14)).isoformat()
    assert proj["variant"] == "yellow"

    # Single GET & PATCH
    assert client.get(f"/api/v1/projects/{proj['id']}").status_code == 200
    patched = client.patch(
        f"/api/v1/projects/{proj['id']}",
        json={"name": "Alpha Release v2", "workspaceId": "ws-ai"},
    )
    assert patched.status_code == 200
    assert patched.json()["workspaceId"] == "ws-ai"

    # Filter & sort projects
    ai_projects = client.get(
        "/api/v1/projects", params={"workspaceId": "ws-ai", "sortBy": "name"}
    ).json()
    names = [p["name"] for p in ai_projects]
    assert "Alpha Release v2" in names
    assert names == sorted(names, key=str.lower)

    # Create child task and delete project -> cascades to task
    task = client.post(
        "/api/v1/tasks", json={"projectId": proj["id"], "title": "Project child task"}
    ).json()
    assert client.delete(f"/api/v1/projects/{proj['id']}").status_code == 204
    assert client.get(f"/api/v1/projects/{proj['id']}").status_code == 404
    assert client.get(f"/api/v1/tasks/{task['id']}").status_code == 404


def test_workspace_crud_search_sort_and_cascade_delete(authed_client):
    client = authed_client
    # Validation: blank name -> 422
    assert client.post("/api/v1/workspaces", json={"name": "   "}).status_code == 422

    # Create workspace
    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Design Guild", "description": "UI standards", "themeId": "research"},
    ).json()
    assert ws["themeId"] == "research"

    # Single GET & PATCH
    assert client.get(f"/api/v1/workspaces/{ws['id']}").status_code == 200
    updated = client.patch(
        f"/api/v1/workspaces/{ws['id']}", json={"name": "Design Guild Core"}
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Design Guild Core"

    # Search & sort
    searched = client.get(
        "/api/v1/workspaces", params={"q": "Guild", "sortBy": "name", "sortOrder": "asc"}
    ).json()
    assert [w["id"] for w in searched] == [ws["id"]]

    # Create project + task + comment inside workspace -> delete workspace cascades all
    proj = client.post(
        "/api/v1/projects", json={"workspaceId": ws["id"], "name": "Design System"}
    ).json()
    task = client.post(
        "/api/v1/tasks", json={"projectId": proj["id"], "title": "Token palette"}
    ).json()
    client.post(f"/api/v1/tasks/{task['id']}/comments", json={"text": "Nice tokens"})

    assert client.delete(f"/api/v1/workspaces/{ws['id']}").status_code == 204
    assert client.get(f"/api/v1/workspaces/{ws['id']}").status_code == 404
    assert client.get(f"/api/v1/projects/{proj['id']}").status_code == 404
    assert client.get(f"/api/v1/tasks/{task['id']}").status_code == 404
