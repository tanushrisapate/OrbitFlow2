from datetime import date, timedelta


def test_task_crud_and_single_get(authed_client):
    client = authed_client
    create_res = client.post(
        "/api/v1/tasks",
        json={
            "projectId": "proj-orbitflow",
            "title": "Build REST task API",
            "description": "Implement endpoints and tests",
            "priority": "high",
            "status": "todo",
        },
    )
    assert create_res.status_code == 201
    task = create_res.json()
    assert task["title"] == "Build REST task API"
    assert task["dueDate"] == (date.today() + timedelta(days=7)).isoformat()
    assert task["completedAt"] is None

    get_res = client.get(f"/api/v1/tasks/{task['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == task["id"]

    patch_res = client.patch(
        f"/api/v1/tasks/{task['id']}",
        json={"title": "Build REST task API v2", "priority": "low"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "Build REST task API v2"
    assert patch_res.json()["priority"] == "low"

    del_res = client.delete(f"/api/v1/tasks/{task['id']}")
    assert del_res.status_code == 204
    assert client.get(f"/api/v1/tasks/{task['id']}").status_code == 404


def test_task_status_transitions_and_completed_at(authed_client):
    client = authed_client
    task = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Track completion timestamp"},
    ).json()
    assert task["completedAt"] is None

    in_prog = client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "in_progress"}
    ).json()
    assert in_prog["status"] == "in_progress"
    assert in_prog["completedAt"] is None

    done = client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "done"}).json()
    assert done["status"] == "done"
    assert done["completedAt"] is not None

    reopened = client.patch(
        f"/api/v1/tasks/{task['id']}", json={"status": "review"}
    ).json()
    assert reopened["status"] == "review"
    assert reopened["completedAt"] is None


def test_task_validation_and_error_handling(authed_client):
    client = authed_client
    # Blank title -> 422 with structured errors
    blank_res = client.post(
        "/api/v1/tasks", json={"projectId": "proj-orbitflow", "title": "   "}
    )
    assert blank_res.status_code == 422
    assert "errors" in blank_res.json()

    # Invalid priority -> 422
    prio_res = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Bad Prio", "priority": "critical"},
    )
    assert prio_res.status_code == 422

    # Invalid calendar deadline -> 422
    date_res = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Bad Date", "dueDate": "2026-02-30"},
    )
    assert date_res.status_code == 422

    # Nonexistent project -> 404
    missing_proj = client.post(
        "/api/v1/tasks", json={"projectId": "proj-does-not-exist", "title": "Orphan"}
    )
    assert missing_proj.status_code == 404
    assert missing_proj.json() == {"detail": "Project not found."}

    # Nonexistent assignee -> 404
    missing_assignee = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Bad Assignee", "assigneeId": "m-none"},
    )
    assert missing_assignee.status_code == 404
    assert missing_assignee.json() == {"detail": "Assignee not found."}

    # Nonexistent task -> 404
    assert client.patch("/api/v1/tasks/task-missing", json={"title": "X"}).status_code == 404
    assert client.delete("/api/v1/tasks/task-missing").status_code == 404


def test_task_search_filtering_and_sorting(authed_client):
    client = authed_client
    overdue = client.get("/api/v1/tasks", params={"overdue": True}).json()
    assert len(overdue) >= 1
    assert all(t["status"] != "done" for t in overdue)

    filtered = client.get(
        "/api/v1/tasks",
        params={"projectId": "proj-orbitflow", "status": "done", "q": "Kanban"},
    ).json()
    assert len(filtered) == 1
    assert filtered[0]["id"] == "task-10"

    prio_desc = client.get(
        "/api/v1/tasks", params={"sortBy": "priority", "sortOrder": "desc"}
    ).json()
    weights = {"high": 3, "medium": 2, "low": 1}
    assert [weights[t["priority"]] for t in prio_desc] == sorted(
        [weights[t["priority"]] for t in prio_desc], reverse=True
    )

    title_asc = client.get(
        "/api/v1/tasks", params={"sortBy": "title", "sortOrder": "asc"}
    ).json()
    assert [t["title"].lower() for t in title_asc] == sorted(
        t["title"].lower() for t in title_asc
    )


def test_task_comments_crud_and_validation(authed_client):
    client = authed_client
    # Existing task comments
    initial = client.get("/api/v1/tasks/task-1/comments")
    assert initial.status_code == 200
    assert len(initial.json()) == 1

    # Blank comment rejected
    bad_comment = client.post("/api/v1/tasks/task-1/comments", json={"text": "   "})
    assert bad_comment.status_code == 422

    # Missing task -> 404
    assert (
        client.post("/api/v1/tasks/task-missing/comments", json={"text": "Hi"}).status_code == 404
    )

    # Spoofing another member's authorId is rejected -> 403
    spoofed = client.post(
        "/api/v1/tasks/task-1/comments",
        json={"text": "Spoofed comment attempt", "authorId": "m-rs"},
    )
    assert spoofed.status_code == 403

    # Create comment derives authorId exclusively from the authenticated actor (m-ts)
    created = client.post(
        "/api/v1/tasks/task-1/comments",
        json={"text": "Verified comment endpoint"},
    )
    assert created.status_code == 201
    assert created.json()["authorId"] == "m-ts"

    updated_list = client.get("/api/v1/tasks/task-1/comments").json()
    assert len(updated_list) == 2
    assert updated_list[-1]["text"] == "Verified comment endpoint"
