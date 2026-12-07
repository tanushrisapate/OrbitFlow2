def test_health_endpoints(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/health").json() == {"status": "ok"}


def test_members_crud_uniqueness_and_task_reassignment(client, auth_headers_factory):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    kabir_h = auth_headers_factory("kabir@orbitflow.com", "Kabir Mehta")
    kabir_me = client.get("/api/v1/auth/me", headers=kabir_h).json()
    kabir_id = kabir_me["memberId"]

    # Unregistered email cannot create a fake member or incomplete membership
    fake_res = client.post(
        "/api/v1/members",
        json={
            "name": "Fake Person",
            "email": "unregistered.fake@orbitflow.com",
            "workspaceIds": ["ws-product"],
        },
        headers=owner_h,
    )
    assert fake_res.status_code == 400

    # Add registered user Kabir to ws-product by email (case-insensitive) -> Member role by default
    added_res = client.post(
        "/api/v1/workspaces/ws-product/members",
        json={"email": "KABIR@orbitflow.com"},
        headers=owner_h,
    )
    assert added_res.status_code == 201
    added = added_res.json()
    assert added["memberId"] == kabir_id
    assert added["initials"] == "KM"
    assert added["role"] == "Member"

    # Duplicate workspace membership prevented (409)
    dup = client.post(
        "/api/v1/workspaces/ws-product/members",
        json={"email": "kabir@orbitflow.com"},
        headers=owner_h,
    )
    assert dup.status_code == 409

    # Search visible directory
    search = client.get("/api/v1/members", params={"q": "Kabir"}, headers=owner_h).json()
    assert [m["id"] for m in search] == [kabir_id]

    # Assign task -> remove Kabir from ws-product -> task reassigned to project Admin m-ts, account stays intact
    task = client.post(
        "/api/v1/tasks",
        json={"projectId": "proj-orbitflow", "title": "Member Owned Task", "assigneeId": kabir_id},
        headers=owner_h,
    ).json()
    assert (
        client.delete(f"/api/v1/workspaces/ws-product/members/{kabir_id}", headers=owner_h).status_code
        == 204
    )
    reassigned = client.get(f"/api/v1/tasks/{task['id']}", headers=owner_h).json()
    assert reassigned["assigneeId"] == "m-ts"
    assert client.get("/api/v1/auth/me", headers=kabir_h).status_code == 200

    # Owner cannot be deleted
    assert client.delete("/api/v1/members/m-ts", headers=owner_h).status_code == 400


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


def test_user_settings_isolation_and_profile_sync(client, auth_headers_factory):
    owner_headers = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    other_headers = auth_headers_factory("isolated.user@orbitflow.com", "Isolated User")

    owner_settings = client.get("/api/v1/settings", headers=owner_headers).json()
    other_settings = client.get("/api/v1/settings", headers=other_headers).json()

    assert owner_settings["userEmail"] == "tanushri@orbitflow.com"
    assert owner_settings["userName"] == "Tanushri Sapate"
    assert other_settings["userEmail"] == "isolated.user@orbitflow.com"
    assert other_settings["userName"] == "Isolated User"
    assert other_settings["userRole"] == "Member"
    assert other_settings["defaultView"] == "kanban"

    # Updating other user's email to an existing member's email is rejected cleanly
    dup_res = client.patch(
        "/api/v1/settings",
        json={"userEmail": "tanushri@orbitflow.com"},
        headers=other_headers,
    )
    assert dup_res.status_code == 400

    # Updating other user's settings mutates only their own record, member, and user profile
    updated_other = client.patch(
        "/api/v1/settings",
        json={
            "userName": "Isolated Updated",
            "userEmail": "isolated.updated@orbitflow.com",
            "defaultView": "list",
            "showToasts": False,
            "compactCards": True,
        },
        headers=other_headers,
    )
    assert updated_other.status_code == 200
    assert updated_other.json()["userName"] == "Isolated Updated"
    assert updated_other.json()["userEmail"] == "isolated.updated@orbitflow.com"
    assert updated_other.json()["defaultView"] == "list"
    assert updated_other.json()["showToasts"] is False
    assert updated_other.json()["compactCards"] is True

    # Verify owner's settings and member profile remain completely untouched
    owner_after = client.get("/api/v1/settings", headers=owner_headers).json()
    assert owner_after["userName"] == "Tanushri Sapate"
    assert owner_after["userEmail"] == "tanushri@orbitflow.com"
    assert owner_after["defaultView"] == "kanban"
    assert owner_after["showToasts"] is True

    me_other = client.get("/api/v1/auth/me", headers=other_headers).json()
    assert me_other["fullName"] == "Isolated Updated"
    assert me_other["email"] == "isolated.updated@orbitflow.com"


def test_notifications_are_user_scoped_and_created_dynamically(client, auth_headers_factory):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    aarav_h = auth_headers_factory("aarav@orbitflow.com", "Aarav Anand")
    outsider_h = auth_headers_factory("fresh.noti@orbitflow.com", "Fresh Noti User")

    # Brand-new user has zero notifications (does not see Tanushri's seeded n-1 / n-2)
    assert client.get("/api/v1/notifications", headers=outsider_h).json() == []

    # Tanushri's notifications belong only to Tanushri; Aarav cannot mark Tanushri's read
    owner_notis = client.get("/api/v1/notifications", headers=owner_h).json()
    assert {n["id"] for n in owner_notis} >= {"n-1", "n-2"}
    assert (
        client.patch("/api/v1/notifications/n-1/read", headers=aarav_h).status_code == 403
    )
    assert (
        client.patch("/api/v1/notifications/n-1/read", headers=outsider_h).status_code == 403
    )

    # Aarav marking all read does not affect Tanushri's unread notifications
    client.post("/api/v1/notifications/read-all", headers=aarav_h)
    owner_after_aarav = client.get("/api/v1/notifications", headers=owner_h).json()
    assert any(not n["read"] for n in owner_after_aarav)

    # 1) Task assignment generates notification for assignee (Aarav)
    created = client.post(
        "/api/v1/tasks",
        json={
            "projectId": "proj-orbitflow",
            "title": "Dynamic Noti Task",
            "assigneeId": "m-aa",
        },
        headers=owner_h,
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    aarav_notis = client.get("/api/v1/notifications", headers=aarav_h).json()
    assert any(
        'assigned you to "Dynamic Noti Task"' in n["title"] and not n["read"]
        for n in aarav_notis
    )

    # 2) Task reassignment generates notification for new assignee (Riya)
    riya_h = auth_headers_factory("riya@orbitflow.com", "Riya Singh")
    assert (
        client.patch(
            f"/api/v1/tasks/{task_id}",
            json={"assigneeId": "m-rs"},
            headers=owner_h,
        ).status_code
        == 200
    )
    riya_notis = client.get("/api/v1/notifications", headers=riya_h).json()
    assert any('assigned you to "Dynamic Noti Task"' in n["title"] for n in riya_notis)

    # 3) Status change by Riya notifies project participants & workspace owner (Tanushri)
    assert (
        client.patch(
            f"/api/v1/tasks/{task_id}",
            json={"status": "in_progress"},
            headers=riya_h,
        ).status_code
        == 200
    )
    owner_notis_after_status = client.get("/api/v1/notifications", headers=owner_h).json()
    assert any(
        'moved "Dynamic Noti Task" to In Progress' in n["title"]
        for n in owner_notis_after_status
    )

    # 4) Comment by Aarav notifies assignee (Riya) and owner (Tanushri)
    assert (
        client.post(
            f"/api/v1/tasks/{task_id}/comments",
            json={"text": "Looks ready!"},
            headers=aarav_h,
        ).status_code
        == 201
    )
    owner_notis_after_comment = client.get("/api/v1/notifications", headers=owner_h).json()
    riya_notis_after_comment = client.get("/api/v1/notifications", headers=riya_h).json()
    assert any(
        'commented on "Dynamic Noti Task"' in n["title"]
        for n in owner_notis_after_comment
    )
    assert any(
        'commented on "Dynamic Noti Task"' in n["title"]
        for n in riya_notis_after_comment
    )
