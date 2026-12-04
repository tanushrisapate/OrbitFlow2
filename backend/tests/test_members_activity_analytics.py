def test_health_endpoints(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/health").json() == {"status": "ok"}


def test_members_crud_uniqueness_and_task_reassignment(authed_client):
    client = authed_client
    # Create member
    res = client.post(
        "/api/v1/members",
        json={
            "name": "Kabir Mehta",
            "email": "kabir@orbitflow.com",
            "role": "Member",
            "workspaceIds": ["ws-product"],
        },
    )
    assert res.status_code == 201
    member = res.json()
    assert member["initials"] == "KM"

    # Duplicate email (case-insensitive) -> 400
    dup = client.post(
        "/api/v1/members",
        json={"name": "Kabir Copy", "email": "KABIR@orbitflow.com"},
    )
    assert dup.status_code == 400

    # Filter & search members
    admins = client.get("/api/v1/members", params={"role": "Admin"}).json()
    assert all(m["role"] == "Admin" for m in admins)
    search = client.get("/api/v1/members", params={"q": "Kabir"}).json()
    assert [m["id"] for m in search] == [member["id"]]

    # Rename updates initials
    renamed = client.patch(
        f"/api/v1/members/{member['id']}", json={"name": "Kabir Rao", "role": "Admin"}
    ).json()
    assert renamed["initials"] == "KR"
    assert renamed["role"] == "Admin"

    # Assign task -> delete member -> task reassigned to owner m-ts
    task = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Member Owned Task", "assigneeId": member["id"]},
    ).json()
    assert client.delete(f"/api/v1/members/{member['id']}").status_code == 204
    assert client.get(f"/api/v1/members/{member['id']}").status_code == 404
    reassigned = client.get(f"/api/v1/tasks/{task['id']}").json()
    assert reassigned["assigneeId"] == "m-ts"

    # Owner cannot be deleted
    assert client.delete("/api/v1/members/m-ts").status_code == 400


def test_activity_feed_records_mutations_and_filters(authed_client):
    client = authed_client
    task = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Activity Tracked Task"},
    ).json()
    client.patch(f"/api/v1/tasks/{task['id']}", json={"status": "done"})
    client.post(
        f"/api/v1/tasks/{task['id']}/comments", json={"text": "Activity comment text"}
    )

    completions = client.get(
        "/api/v1/activities",
        params={"projectId": "proj-orbitflow", "type": "complete", "q": "Activity Tracked"},
    ).json()
    assert len(completions) == 1
    assert completions[0]["taskId"] == task["id"]

    comments = client.get(
        "/api/v1/activities",
        params={"type": "comment", "q": "Activity comment text"},
    ).json()
    assert len(comments) == 1
    assert comments[0]["commentText"] == "Activity comment text"


def test_analytics_summary_calculations(authed_client):
    client = authed_client
    # Empty project -> 0 tasks, 0% completion rate
    empty_proj = client.post(
        "/api/v1/projects", json={"workspaceId": "ws-product", "name": "Empty Analytics Proj"}
    ).json()
    empty_summary = client.get(
        "/api/v1/analytics/summary", params={"projectId": empty_proj["id"]}
    ).json()
    assert empty_summary["total"] == 0
    assert empty_summary["completionRate"] == 0
    assert len(empty_summary["trend"]) == 4

    # Add 1 done + 1 todo -> 50% completion rate
    client.post(
        "/api/v1/tasks",
        json={"projectId": empty_proj["id"], "title": "Done One", "status": "done"},
    )
    client.post(
        "/api/v1/tasks",
        json={"projectId": empty_proj["id"], "title": "Todo One", "status": "todo"},
    )
    summary = client.get(
        "/api/v1/analytics/summary",
        params={"projectId": empty_proj["id"], "period": "year"},
    ).json()
    assert summary["total"] == 2
    assert summary["completed"] == 1
    assert summary["todo"] == 1
    assert summary["pending"] == 1
    assert summary["completionRate"] == 50
    assert [p["label"] for p in summary["trend"]] == ["Q1", "Q2", "Q3", "Q4"]


def test_notifications_and_settings_sync(authed_client):
    client = authed_client
    notis = client.get("/api/v1/notifications").json()
    assert len(notis) >= 2
    first_id = notis[0]["id"]

    single_read = client.patch(f"/api/v1/notifications/{first_id}/read")
    assert single_read.status_code == 200
    assert single_read.json()["read"] is True

    assert client.patch("/api/v1/notifications/missing/read").status_code == 404

    client.post("/api/v1/notifications/read-all")
    assert all(n["read"] for n in client.get("/api/v1/notifications").json())

    # Settings update syncs owner member m-ts
    updated = client.patch(
        "/api/v1/settings",
        json={
            "userName": "Tanushri S",
            "userEmail": "tanushri.s@orbitflow.com",
            "defaultView": "list",
            "showToasts": False,
        },
    ).json()
    assert updated["defaultView"] == "list"
    assert updated["showToasts"] is False

    owner = client.get("/api/v1/members/m-ts").json()
    assert owner["name"] == "Tanushri S"
    assert owner["email"] == "tanushri.s@orbitflow.com"
