from datetime import date, datetime, timedelta, timezone

from app.models import Task


def _register_and_auth(client, full_name: str, email: str, password: str = "StrongPass123!"):
    from tests.conftest import extract_latest_email_token

    reg = client.post(
        "/api/v1/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    token = extract_latest_email_token(client, email)
    ver = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ver.status_code == 200
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    data = login.json()
    return {"Authorization": f"Bearer {data['accessToken']}"}, data["user"]["memberId"]


def _add_ws_member(client, owner_headers, ws_id: str, email: str, role: str = "Member") -> None:
    res = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": email, "role": role},
        headers=owner_headers,
    )
    assert res.status_code == 201, res.text


def test_dashboard_metrics_filters_projects_and_recent_activity_authorization(
    client, db_session_factory
):
    owner_h, owner_id = _register_and_auth(client, "Dash Owner", "dash_owner@example.com")
    alex_h, alex_id = _register_and_auth(client, "Alex Dash", "dash_alex@example.com")
    teammate_h, teammate_id = _register_and_auth(
        client, "Hidden Teammate", "dash_hidden@example.com"
    )

    ws1 = client.post("/api/v1/workspaces", json={"name": "WS One"}, headers=owner_h).json()
    ws2 = client.post("/api/v1/workspaces", json={"name": "WS Two"}, headers=owner_h).json()
    ws_private = client.post(
        "/api/v1/workspaces", json={"name": "Owner Only WS"}, headers=owner_h
    ).json()

    _add_ws_member(client, owner_h, ws1["id"], "dash_alex@example.com", role="Member")
    _add_ws_member(client, owner_h, ws2["id"], "dash_alex@example.com", role="Member")
    _add_ws_member(client, owner_h, ws1["id"], "dash_hidden@example.com", role="Member")

    # Proj1 in WS1 (Alex IS member), ProjHidden in WS1 (Alex NOT member), Proj2 in WS2 (Alex IS member)
    proj1 = client.post(
        "/api/v1/projects",
        json={
            "workspaceId": ws1["id"],
            "name": "Alpha Shared",
            "description": "Shared sprint work",
            "memberIds": [owner_id, alex_id, teammate_id],
        },
        headers=owner_h,
    ).json()
    proj_hidden = client.post(
        "/api/v1/projects",
        json={
            "workspaceId": ws1["id"],
            "name": "Secret Private Proj",
            "memberIds": [owner_id, teammate_id],
        },
        headers=owner_h,
    ).json()
    proj2 = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws2["id"], "name": "Beta Shared", "memberIds": [owner_id, alex_id]},
        headers=owner_h,
    ).json()

    today = date.today()
    today_iso = today.isoformat()
    yesterday_iso = (today - timedelta(days=2)).isoformat()
    upcoming_iso = (today + timedelta(days=4)).isoformat()
    far_future_iso = (today + timedelta(days=15)).isoformat()

    # Create tasks assigned to Alex across proj1 and proj2
    t_today = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj1["id"],
            "title": "Finish Today",
            "status": "in_progress",
            "priority": "high",
            "dueDate": today_iso,
            "assigneeId": alex_id,
        },
        headers=owner_h,
    ).json()
    t_overdue = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj1["id"],
            "title": "Overdue Fix",
            "status": "todo",
            "priority": "high",
            "dueDate": yesterday_iso,
            "assigneeId": alex_id,
        },
        headers=owner_h,
    ).json()
    t_upcoming = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj2["id"],
            "title": "Upcoming Prep",
            "status": "review",
            "priority": "medium",
            "dueDate": upcoming_iso,
            "assigneeId": alex_id,
        },
        headers=owner_h,
    ).json()
    t_far = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj1["id"],
            "title": "Later Quarter Task",
            "status": "todo",
            "priority": "low",
            "dueDate": far_future_iso,
            "assigneeId": alex_id,
        },
        headers=owner_h,
    ).json()
    t_done_today = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj1["id"],
            "title": "Already Finished Today",
            "status": "done",
            "priority": "low",
            "dueDate": today_iso,
            "assigneeId": alex_id,
        },
        headers=owner_h,
    ).json()

    # Noise: task assigned to teammate in proj1, and task in hidden project
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj1["id"],
            "title": "Teammate Task",
            "dueDate": today_iso,
            "assigneeId": teammate_id,
        },
        headers=owner_h,
    )
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_hidden["id"],
            "title": "Secret Unseen Task",
            "dueDate": yesterday_iso,
            "assigneeId": teammate_id,
        },
        headers=owner_h,
    )

    # 1. Summary counts across All My Workspaces (exact & no double-counting)
    summary_all = client.get(
        "/api/v1/dashboard/summary",
        params={"referenceDate": today_iso},
        headers=alex_h,
    )
    assert summary_all.status_code == 200
    assert summary_all.json() == {
        "myTasks": 5,
        "dueToday": 1,  # t_today (excludes t_done_today and t_overdue)
        "overdue": 1,  # t_overdue
        "upcoming": 1,  # t_upcoming (excludes t_today and t_far)
        "accessibleProjectsCount": 2,
        "accessibleWorkspacesCount": 2,
        "referenceDate": today_iso,
    }

    # 2. Workspace-scoped summary (WS1 only excludes t_upcoming in WS2)
    summary_ws1 = client.get(
        "/api/v1/dashboard/summary",
        params={"workspaceId": ws1["id"], "referenceDate": today_iso},
        headers=alex_h,
    ).json()
    assert summary_ws1["myTasks"] == 4
    assert summary_ws1["dueToday"] == 1
    assert summary_ws1["overdue"] == 1
    assert summary_ws1["upcoming"] == 0
    assert summary_ws1["accessibleProjectsCount"] == 1

    # 3. My Tasks filters + X-Total-Count header
    for f_name, expected_ids in [
        ("all", {t_today["id"], t_overdue["id"], t_upcoming["id"], t_far["id"], t_done_today["id"]}),
        ("today", {t_today["id"]}),
        ("overdue", {t_overdue["id"]}),
        ("upcoming", {t_upcoming["id"]}),
    ]:
        res = client.get(
            "/api/v1/dashboard/my-tasks",
            params={"filter": f_name, "referenceDate": today_iso},
            headers=alex_h,
        )
        assert res.status_code == 200
        assert res.headers.get("X-Total-Count") == str(len(expected_ids))
        assert {item["id"] for item in res.json()} == expected_ids

    # 4. My Projects never shows private projects (and Workspace Owner DOES NOT see projects created by others unless a member!)
    alex_proj_created = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws1["id"], "name": "Alex Member Created Proj"},
        headers=alex_h,
    ).json()
    alex_projs = client.get("/api/v1/dashboard/my-projects", headers=alex_h).json()
    alex_proj_map = {p["id"]: p for p in alex_projs}
    assert set(alex_proj_map.keys()) == {proj1["id"], proj2["id"], alex_proj_created["id"]}
    assert proj_hidden["id"] not in alex_proj_map
    assert alex_proj_map[proj1["id"]]["totalTasks"] == 5
    assert alex_proj_map[proj1["id"]]["completedTasks"] == 1
    assert alex_proj_map[proj1["id"]]["myTasksCount"] == 4
    assert alex_proj_map[proj1["id"]]["completionPercentage"] == 20
    assert alex_proj_map[proj1["id"]]["nextDeadline"] == today_iso

    owner_projs = client.get("/api/v1/dashboard/my-projects", headers=owner_h).json()
    assert alex_proj_created["id"] not in {p["id"] for p in owner_projs}

    # 5. Recent Activity excludes private project/workspace events
    alex_act = client.get("/api/v1/dashboard/recent-activity", headers=alex_h).json()
    act_blob = " ".join(f"{a.get('detail', '')} {a.get('projectName', '')}" for a in alex_act)
    assert "Secret Private Proj" not in act_blob
    assert "Secret Unseen Task" not in act_blob
    assert "Owner Only WS" not in act_blob
    assert all("@" not in (a.get("detail") or "") for a in alex_act)

    # 6. Unauthorized workspace filter rejected (403) and invalid referenceDate rejected (400)
    assert (
        client.get(
            "/api/v1/dashboard/summary",
            params={"workspaceId": ws_private["id"]},
            headers=alex_h,
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/dashboard/my-tasks",
            params={"referenceDate": "bad-date"},
            headers=alex_h,
        ).status_code
        == 400
    )
    assert client.get("/api/v1/dashboard/summary").status_code == 401


def test_analytics_endpoints_calculations_custom_ranges_and_privacy(
    client, db_session_factory
):
    owner_h, owner_id = _register_and_auth(client, "An Owner", "an_owner@example.com")
    alice_h, alice_id = _register_and_auth(client, "Alice An", "an_alice@example.com")
    bob_h, bob_id = _register_and_auth(client, "Bob An", "an_bob@example.com")
    secret_h, secret_id = _register_and_auth(client, "Secret User", "an_secret@example.com")

    ws = client.post("/api/v1/workspaces", json={"name": "Analytics WS"}, headers=owner_h).json()
    _add_ws_member(client, owner_h, ws["id"], "an_alice@example.com", role="Admin")
    _add_ws_member(client, owner_h, ws["id"], "an_bob@example.com", role="Member")
    _add_ws_member(client, owner_h, ws["id"], "an_secret@example.com", role="Member")

    # Project 1: Alice + Bob (Owner NOT a member; Secret User NOT a member)
    proj_pub = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Team Metrics", "memberIds": [bob_id]},
        headers=alice_h,
    ).json()
    # Project 2: Owner + Secret User (Alice is Workspace Admin, NOT a member of Project 2!)
    proj_priv = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Executive Only", "memberIds": [secret_id]},
        headers=owner_h,
    ).json()
    # Project 3: Empty accessible project for Alice
    proj_empty = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Zero Tasks Proj"},
        headers=alice_h,
    ).json()

    today = date.today()
    now_utc = datetime.now(timezone.utc)
    d2_late = (today - timedelta(days=2)).isoformat()  # 1-3d overdue
    d5_late = (today - timedelta(days=5)).isoformat()  # 4-7d overdue
    d10_late = (today - timedelta(days=10)).isoformat()  # >7d overdue

    t_done1 = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_pub["id"],
            "title": "Done Fast",
            "status": "done",
            "dueDate": today.isoformat(),
            "assigneeId": alice_id,
        },
        headers=alice_h,
    ).json()
    t_done2 = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_pub["id"],
            "title": "Done Slow",
            "status": "done",
            "dueDate": today.isoformat(),
            "assigneeId": bob_id,
        },
        headers=alice_h,
    ).json()
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_pub["id"],
            "title": "Overdue 2d",
            "status": "todo",
            "dueDate": d2_late,
            "assigneeId": alice_id,
        },
        headers=alice_h,
    )
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_pub["id"],
            "title": "Overdue 5d",
            "status": "in_progress",
            "dueDate": d5_late,
            "assigneeId": bob_id,
        },
        headers=alice_h,
    )
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_pub["id"],
            "title": "Overdue 10d",
            "status": "review",
            "dueDate": d10_late,
            "assigneeId": bob_id,
        },
        headers=alice_h,
    )
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj_priv["id"],
            "title": "Secret Exec Task",
            "status": "todo",
            "dueDate": d5_late,
            "assigneeId": secret_id,
        },
        headers=owner_h,
    )

    # Set exact completion timestamps: t_done1 = 4h duration, t_done2 = 20h duration -> avg = 12.0h
    with db_session_factory() as db:
        row1 = db.get(Task, t_done1["id"])
        row2 = db.get(Task, t_done2["id"])
        row1.created_at = now_utc - timedelta(hours=6)
        row1.completed_at = now_utc - timedelta(hours=2)
        row2.created_at = now_utc - timedelta(days=2, hours=20)
        row2.completed_at = now_utc - timedelta(days=2)
        db.commit()

    # 1. Summary metrics for proj_pub
    s_pub = client.get(
        "/api/v1/analytics/summary",
        params={"projectId": proj_pub["id"], "period": "month"},
        headers=alice_h,
    )
    assert s_pub.status_code == 200
    s_data = s_pub.json()
    assert s_data["total"] == 5
    assert s_data["completed"] == 2
    assert s_data["tasksCompleted"] == 2
    assert s_data["completionRate"] == 40
    assert s_data["avgCompletionHours"] == 12.0
    assert s_data["avgCompletionSampleSize"] == 2
    assert s_data["overdue"] == 3
    assert s_data["tasksWithDueDate"] == 5
    assert s_data["overdueRate"] == 60

    # 2. Completion trend groupings (week=daily 7, month=daily 30, year=monthly 12, custom)
    t_week = client.get(
        "/api/v1/analytics/completion-trend",
        params={"projectId": proj_pub["id"], "period": "week"},
        headers=alice_h,
    ).json()
    assert t_week["grouping"] == "daily"
    assert len(t_week["points"]) == 7
    assert t_week["totalCompleted"] == 2

    t_year = client.get(
        "/api/v1/analytics/completion-trend",
        params={"projectId": proj_pub["id"], "period": "year"},
        headers=alice_h,
    ).json()
    assert t_year["grouping"] == "monthly"
    assert len(t_year["points"]) == 12

    custom_empty = client.get(
        "/api/v1/analytics/completion-trend",
        params={
            "projectId": proj_pub["id"],
            "period": "custom",
            "startDate": "2020-01-01",
            "endDate": "2020-01-10",
        },
        headers=alice_h,
    )
    assert custom_empty.status_code == 200
    assert custom_empty.json()["totalCompleted"] == 0

    custom_weekly = client.get(
        "/api/v1/analytics/completion-trend",
        params={
            "projectId": proj_pub["id"],
            "period": "custom",
            "startDate": (today - timedelta(days=45)).isoformat(),
            "endDate": today.isoformat(),
        },
        headers=alice_h,
    ).json()
    assert custom_weekly["grouping"] == "weekly"
    assert custom_weekly["totalCompleted"] == 2

    # Invalid custom range -> 400
    assert (
        client.get(
            "/api/v1/analytics/summary",
            params={"period": "custom", "startDate": "2026-05-10", "endDate": "2026-05-01"},
            headers=alice_h,
        ).status_code
        == 400
    )

    # 3. Task distribution includes all 4 actual statuses only
    dist = client.get(
        "/api/v1/analytics/task-distribution",
        params={"projectId": proj_pub["id"], "period": "month"},
        headers=alice_h,
    ).json()
    assert dist["total"] == 5
    by_status = {s["status"]: s for s in dist["statuses"]}
    assert set(by_status.keys()) == {"todo", "in_progress", "review", "done"}
    assert by_status["todo"]["count"] == 1
    assert by_status["in_progress"]["count"] == 1
    assert by_status["review"]["count"] == 1
    assert by_status["done"]["count"] == 2

    # 4. Project performance & sort orders + private isolation
    perf = client.get(
        "/api/v1/analytics/project-performance",
        params={"period": "month", "sortBy": "most_overdue"},
        headers=alice_h,
    ).json()["items"]
    assert [p["projectId"] for p in perf] == [proj_pub["id"], proj_empty["id"]]
    assert proj_priv["id"] not in {p["projectId"] for p in perf}

    perf_low = client.get(
        "/api/v1/analytics/project-performance",
        params={"period": "month", "sortBy": "lowest_completion"},
        headers=alice_h,
    ).json()["items"]
    assert perf_low[0]["projectId"] == proj_empty["id"]

    # 5. Member workload shows ONLY actual project members (never Secret User or Owner!)
    wl = client.get(
        "/api/v1/analytics/member-workload",
        params={"period": "month"},
        headers=alice_h,
    ).json()["items"]
    wl_ids = {m["memberId"] for m in wl}
    assert wl_ids == {alice_id, bob_id}
    assert secret_id not in wl_ids
    assert owner_id not in wl_ids

    # 6. Overdue analysis buckets & empty project check
    overdue_res = client.get(
        "/api/v1/analytics/overdue-analysis",
        params={"projectId": proj_pub["id"], "period": "month"},
        headers=alice_h,
    ).json()
    assert overdue_res["totalOverdue"] == 3
    buckets = {b["bucket"]: b["count"] for b in overdue_res["byDuration"]}
    assert buckets == {"1_3_days": 1, "4_7_days": 1, "over_7_days": 1}

    empty_overdue = client.get(
        "/api/v1/analytics/overdue-analysis",
        params={"projectId": proj_empty["id"]},
        headers=alice_h,
    ).json()
    assert empty_overdue["totalOverdue"] == 0
    assert empty_overdue["byProject"] == []

    # 7. Empty project metrics handle zeros safely (avgCompletionHours is None)
    empty_sum = client.get(
        "/api/v1/analytics/summary",
        params={"projectId": proj_empty["id"]},
        headers=alice_h,
    ).json()
    assert empty_sum["total"] == 0
    assert empty_sum["completionRate"] == 0
    assert empty_sum["overdueRate"] == 0
    assert empty_sum["avgCompletionHours"] is None

    # 8. Unauthorized project access denied across ALL analytics endpoints (Workspace Admin Alice -> proj_priv -> 403)
    for endpoint in (
        "summary",
        "completion-trend",
        "task-distribution",
        "project-performance",
        "member-workload",
        "overdue-analysis",
    ):
        assert (
            client.get(
                f"/api/v1/analytics/{endpoint}",
                params={"projectId": proj_priv["id"]},
                headers=alice_h,
            ).status_code
            == 403
        )
        assert client.get(f"/api/v1/analytics/{endpoint}").status_code == 401


def test_analytics_excludes_legacy_missing_completed_at_and_keeps_overdue_current_state(
    client, db_session_factory
):
    owner_h, owner_id = _register_and_auth(client, "Audit Owner", "audit_legacy@example.com")
    ws = client.post("/api/v1/workspaces", json={"name": "Audit WS"}, headers=owner_h).json()
    proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Audit Core", "memberIds": [owner_id]},
        headers=owner_h,
    ).json()

    today = date.today()
    now_utc = datetime.now(timezone.utc)

    # Legacy completed task created via API, then stripped of completed_at in DB to simulate legacy row
    legacy_task = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj["id"],
            "title": "Legacy Done Missing Timestamp",
            "status": "done",
            "assigneeId": owner_id,
        },
        headers=owner_h,
    ).json()
    real_done = client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj["id"],
            "title": "Tracked Done Task",
            "status": "done",
            "assigneeId": owner_id,
        },
        headers=owner_h,
    ).json()
    client.post(
        "/api/v1/tasks",
        json={
            "projectId": proj["id"],
            "title": "Long Overdue Task",
            "status": "todo",
            "dueDate": (today - timedelta(days=12)).isoformat(),
            "assigneeId": owner_id,
        },
        headers=owner_h,
    )

    with db_session_factory() as db:
        t_legacy = db.get(Task, legacy_task["id"])
        t_real = db.get(Task, real_done["id"])
        assert t_legacy is not None and t_real is not None
        t_legacy.created_at = now_utc - timedelta(days=2)
        t_legacy.completed_at = None
        t_real.created_at = now_utc - timedelta(hours=6)
        t_real.completed_at = now_utc
        db.commit()

    ref_iso = today.isoformat()

    # Summary with period=week must exclude legacy task from completion-time metrics & expose count,
    # while overdue remains current_state across all open overdue tasks (>7d visible during week view)
    summary = client.get(
        "/api/v1/analytics/summary",
        params={"projectId": proj["id"], "period": "week", "referenceDate": ref_iso},
        headers=owner_h,
    )
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["tasksCompleted"] == 1
    assert s_data["missingCompletedAtCount"] == 1
    assert s_data["avgCompletionHours"] == 6.0
    assert s_data["avgCompletionSampleSize"] == 1
    assert s_data["overdue"] == 1
    assert s_data["overdueScopeMode"] == "current_state"

    # Completion trend must NOT fall back to created_at for legacy_task
    trend = client.get(
        "/api/v1/analytics/completion-trend",
        params={"projectId": proj["id"], "period": "week", "referenceDate": ref_iso},
        headers=owner_h,
    )
    assert trend.status_code == 200
    t_data = trend.json()
    assert t_data["totalCompleted"] == 1
    assert t_data["missingCompletedAtCount"] == 1
    assert t_data["scopeMode"] == "activity_in_period"
    assert sum(point["value"] for point in t_data["points"]) == 1

    # Overdue Analysis in week mode still reports the 12-day overdue task in >7 days bucket (current_state)
    overdue = client.get(
        "/api/v1/analytics/overdue-analysis",
        params={"projectId": proj["id"], "period": "week", "referenceDate": ref_iso},
        headers=owner_h,
    )
    assert overdue.status_code == 200
    o_data = overdue.json()
    assert o_data["totalOverdue"] == 1
    assert o_data["scopeMode"] == "current_state"
    buckets = {item["bucket"]: item["count"] for item in o_data["byDuration"]}
    assert buckets["over_7_days"] == 1

    # Invalid referenceDate rejected cleanly
    bad_ref = client.get(
        "/api/v1/analytics/summary",
        params={"referenceDate": "not-a-date"},
        headers=owner_h,
    )
    assert bad_ref.status_code == 400


def test_dashboard_and_analytics_full_rbac_authorization_matrix(client):
    ws_owner_h, ws_owner_id = _register_and_auth(
        client, "Matrix WS Owner", "matrix_ws_owner@example.com"
    )
    ws_admin_h, ws_admin_id = _register_and_auth(
        client, "Matrix WS Admin", "matrix_ws_admin@example.com"
    )
    ws_member_h, ws_member_id = _register_and_auth(
        client, "Matrix WS Member", "matrix_ws_member@example.com"
    )
    proj_admin_h, proj_admin_id = _register_and_auth(
        client, "Matrix Proj Admin", "matrix_proj_admin@example.com"
    )

    ws = client.post(
        "/api/v1/workspaces", json={"name": "RBAC Matrix WS"}, headers=ws_owner_h
    ).json()
    _add_ws_member(client, ws_owner_h, ws["id"], "matrix_ws_admin@example.com", role="Admin")
    _add_ws_member(client, ws_owner_h, ws["id"], "matrix_ws_member@example.com", role="Member")
    _add_ws_member(client, ws_owner_h, ws["id"], "matrix_proj_admin@example.com", role="Member")

    # Secret project created by proj_admin ONLY (Workspace Owner, Workspace Admin, and Workspace Member excluded!)
    secret_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Confidential Matrix Proj"},
        headers=proj_admin_h,
    ).json()

    # Open project where ws_member is a normal Project Member
    open_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws["id"], "name": "Open Matrix Proj", "memberIds": [ws_member_id]},
        headers=ws_owner_h,
    ).json()
    client.post(
        "/api/v1/tasks",
        json={"projectId": secret_proj["id"], "title": "Confidential Task", "assigneeId": proj_admin_id},
        headers=proj_admin_h,
    )
    client.post(
        "/api/v1/tasks",
        json={"projectId": open_proj["id"], "title": "Open Task", "assigneeId": ws_member_id},
        headers=ws_owner_h,
    )

    # All Dashboard endpoints require authentication and never expose secret_proj to non-members
    for dash_ep in ("summary", "my-tasks", "my-projects", "recent-activity"):
        assert client.get(f"/api/v1/dashboard/{dash_ep}").status_code == 401
        assert (
            client.get(
                f"/api/v1/dashboard/{dash_ep}",
                params={"workspaceId": "00000000-0000-0000-0000-000000000999"},
                headers=ws_owner_h,
            ).status_code
            == 404
        )

    for non_proj_member_h in (ws_owner_h, ws_admin_h, ws_member_h):
        dash_projects = client.get("/api/v1/dashboard/my-projects", headers=non_proj_member_h).json()
        assert all(p["id"] != secret_proj["id"] for p in dash_projects)
        dash_activity = client.get("/api/v1/dashboard/recent-activity", headers=non_proj_member_h).json()
        assert all(item["projectId"] != secret_proj["id"] for item in dash_activity)

        # Workspace Owner, Workspace Admin, and Workspace Member without project membership get 403 on all Analytics endpoints
        for endpoint in (
            "summary",
            "completion-trend",
            "task-distribution",
            "project-performance",
            "member-workload",
            "overdue-analysis",
        ):
            res = client.get(
                f"/api/v1/analytics/{endpoint}",
                params={"projectId": secret_proj["id"]},
                headers=non_proj_member_h,
            )
            assert res.status_code == 403

    # Normal Project Member can view Analytics for their assigned project; non-member Project Admin cannot access open_proj
    assert (
        client.get(
            "/api/v1/analytics/summary",
            params={"projectId": open_proj["id"]},
            headers=ws_member_h,
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/v1/analytics/summary",
            params={"projectId": open_proj["id"]},
            headers=proj_admin_h,
        ).status_code
        == 403
    )
