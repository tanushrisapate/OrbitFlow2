from tests.conftest import extract_latest_email_token


def test_unauthenticated_requests_return_401(client):
    # Health endpoints remain public
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/health").status_code == 200

    protected = [
        ("GET", "/api/v1/workspaces"),
        ("POST", "/api/v1/workspaces"),
        ("GET", "/api/v1/workspaces/ws-product"),
        ("PATCH", "/api/v1/workspaces/ws-product"),
        ("DELETE", "/api/v1/workspaces/ws-product"),
        ("GET", "/api/v1/workspaces/ws-product/members"),
        ("POST", "/api/v1/workspaces/ws-product/members"),
        ("GET", "/api/v1/projects"),
        ("POST", "/api/v1/projects"),
        ("GET", "/api/v1/projects/proj-orbitflow"),
        ("PATCH", "/api/v1/projects/proj-orbitflow"),
        ("DELETE", "/api/v1/projects/proj-orbitflow"),
        ("GET", "/api/v1/tasks"),
        ("POST", "/api/v1/tasks"),
        ("GET", "/api/v1/tasks/task-1"),
        ("PATCH", "/api/v1/tasks/task-1"),
        ("DELETE", "/api/v1/tasks/task-1"),
        ("GET", "/api/v1/tasks/task-1/comments"),
        ("POST", "/api/v1/tasks/task-1/comments"),
        ("GET", "/api/v1/members"),
        ("POST", "/api/v1/members"),
        ("GET", "/api/v1/members/m-ts"),
        ("PATCH", "/api/v1/members/m-ts"),
        ("DELETE", "/api/v1/members/m-nk"),
        ("GET", "/api/v1/activities"),
        ("GET", "/api/v1/analytics/summary"),
        ("GET", "/api/v1/notifications"),
        ("PATCH", "/api/v1/notifications/n-1/read"),
        ("POST", "/api/v1/notifications/read-all"),
        ("GET", "/api/v1/settings"),
        ("PATCH", "/api/v1/settings"),
        ("POST", "/api/v1/settings/reset-demo"),
    ]
    for method, path in protected:
        res = client.request(method, path)
        assert res.status_code == 401, f"{method} {path} returned {res.status_code}"


def test_workspace_ownership_and_role_matrix(client, auth_headers_factory):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    admin_h = auth_headers_factory("neha@orbitflow.com", "Neha Kulkarni")
    member_h = auth_headers_factory("aarav@orbitflow.com", "Aarav Agarwal")

    # All workspace roles can view workspace & workspace member roster
    for headers in (owner_h, admin_h, member_h):
        assert client.get("/api/v1/workspaces/ws-product", headers=headers).status_code == 200
        roster = client.get("/api/v1/workspaces/ws-product/members", headers=headers)
        assert roster.status_code == 200
        roles_by_id = {m["memberId"]: m["role"] for m in roster.json()}
        assert roles_by_id["m-ts"] == "Owner"
        assert roles_by_id["m-nk"] == "Admin"
        assert roles_by_id["m-aa"] == "Member"

    # Member cannot edit workspace or manage workspace members
    assert (
        client.patch(
            "/api/v1/workspaces/ws-product",
            json={"name": "Member Attempt"},
            headers=member_h,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/workspaces/ws-product/members",
            json={"memberId": "m-rs", "role": "Member"},
            headers=member_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/workspaces/ws-product/members/m-aa",
            json={"role": "Admin"},
            headers=member_h,
        ).status_code
        == 403
    )
    assert (
        client.delete(
            "/api/v1/workspaces/ws-product/members/m-ap",
            headers=member_h,
        ).status_code
        == 403
    )

    # Admin can edit workspace, promote/demote non-owners, invite & remove non-owners
    assert (
        client.patch(
            "/api/v1/workspaces/ws-product",
            json={"description": "Admin updated description"},
            headers=admin_h,
        ).status_code
        == 200
    )
    promoted = client.patch(
        "/api/v1/workspaces/ws-product/members/m-aa",
        json={"role": "Admin"},
        headers=admin_h,
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "Admin"

    # Owner cannot be demoted, removed, or stripped via PATCH memberIds
    assert (
        client.patch(
            "/api/v1/workspaces/ws-product/members/m-ts",
            json={"role": "Member"},
            headers=admin_h,
        ).status_code
        == 400
    )
    assert (
        client.delete(
            "/api/v1/workspaces/ws-product/members/m-ts",
            headers=owner_h,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            "/api/v1/workspaces/ws-product",
            json={"memberIds": ["m-nk"]},
            headers=owner_h,
        ).status_code
        == 400
    )

    # Admin can remove non-owner; direct re-addition without consent is rejected (403);
    # re-joining requires email invitation + user consent and grants Member role only
    assert (
        client.delete(
            "/api/v1/workspaces/ws-product/members/m-ap",
            headers=admin_h,
        ).status_code
        == 204
    )
    direct_readd = client.post(
        "/api/v1/workspaces/ws-product/members",
        json={"memberId": "m-ap", "role": "Member"},
        headers=owner_h,
    )
    assert direct_readd.status_code == 403

    ap_h = auth_headers_factory("aditya@orbitflow.com", "Aditya Patil")
    inv_ap = client.post(
        "/api/v1/workspaces/ws-product/invitations",
        json={"email": "aditya@orbitflow.com", "role": "Member"},
        headers=owner_h,
    )
    assert inv_ap.status_code == 202
    ap_token = extract_latest_email_token(client, "aditya@orbitflow.com")
    rejoined = client.post(
        "/api/v1/workspaces/invitations/accept",
        json={"token": ap_token},
        headers=ap_h,
    )
    assert rejoined.status_code == 200
    assert rejoined.json()["role"] == "Member"

    # Delete workspace: Owner ONLY (Admin and Member get 403)
    temp_ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Role Delete Test WS"},
        headers=owner_h,
    )
    assert temp_ws.status_code == 201
    temp_ws_id = temp_ws.json()["id"]
    assert temp_ws.json()["ownerId"] == "m-ts"

    for invitee_email, invitee_headers in (
        ("neha@orbitflow.com", admin_h),
        ("aarav@orbitflow.com", member_h),
    ):
        assert (
            client.post(
                f"/api/v1/workspaces/{temp_ws_id}/invitations",
                json={"email": invitee_email, "role": "Member"},
                headers=owner_h,
            ).status_code
            == 202
        )
        tok = extract_latest_email_token(client, invitee_email)
        assert (
            client.post(
                "/api/v1/workspaces/invitations/accept",
                json={"token": tok},
                headers=invitee_headers,
            ).status_code
            == 200
        )

    # Assign m-nk Admin inside temp_ws
    assert (
        client.patch(
            f"/api/v1/workspaces/{temp_ws_id}/members/m-nk",
            json={"role": "Admin"},
            headers=owner_h,
        ).status_code
        == 200
    )
    assert (
        client.delete(f"/api/v1/workspaces/{temp_ws_id}", headers=member_h).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/workspaces/{temp_ws_id}", headers=admin_h).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/workspaces/{temp_ws_id}", headers=owner_h).status_code
        == 204
    )


def test_project_and_task_permissions_across_roles(client, auth_headers_factory):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    admin_h = auth_headers_factory("neha@orbitflow.com", "Neha Kulkarni")
    member_h = auth_headers_factory("aarav@orbitflow.com", "Aarav Agarwal")

    # Member can view projects, CANNOT create/edit/delete projects
    assert (
        client.get(
            "/api/v1/projects", params={"workspaceId": "ws-product"}, headers=member_h
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/projects",
            json={"workspaceId": "ws-product", "name": "Blocked Project"},
            headers=member_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/projects/proj-orbitflow",
            json={"name": "Blocked Rename"},
            headers=member_h,
        ).status_code
        == 403
    )
    assert (
        client.delete("/api/v1/projects/proj-orbitflow", headers=member_h).status_code
        == 403
    )

    # Workspace Admin can create and edit projects they own
    proj_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": "ws-product", "name": "Admin Created Project"},
        headers=admin_h,
    )
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]
    assert (
        client.patch(
            f"/api/v1/projects/{proj_id}",
            json={"name": "Admin Renamed Project"},
            headers=admin_h,
        ).status_code
        == 200
    )

    # Non-member cannot access or create tasks in proj_id until invited
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj_id, "title": "Blocked Until Invited"},
            headers=member_h,
        ).status_code
        == 403
    )

    # Project Owner invites m-aa as Member
    invite_res = client.post(
        f"/api/v1/projects/{proj_id}/members",
        json={"memberId": "m-aa", "role": "Member"},
        headers=admin_h,
    )
    assert invite_res.status_code == 201
    assert invite_res.json()["role"] == "Member"

    # Member CAN create/edit/move tasks and add comments, CANNOT delete tasks
    task_res = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_id, "title": "Member Task"},
        headers=member_h,
    )
    assert task_res.status_code == 201
    task_id = task_res.json()["id"]
    assert (
        client.patch(
            f"/api/v1/tasks/{task_id}",
            json={"status": "in_progress"},
            headers=member_h,
        ).status_code
        == 200
    )
    comment_res = client.post(
        f"/api/v1/tasks/{task_id}/comments",
        json={"text": "Member feedback"},
        headers=member_h,
    )
    assert comment_res.status_code == 201
    assert comment_res.json()["authorId"] == "m-aa"

    assert (
        client.delete(f"/api/v1/tasks/{task_id}", headers=member_h).status_code == 403
    )

    # Project Owner CAN delete tasks & project
    assert client.delete(f"/api/v1/tasks/{task_id}", headers=admin_h).status_code == 204
    assert (
        client.delete(f"/api/v1/projects/{proj_id}", headers=admin_h).status_code == 204
    )


def test_cross_workspace_data_isolation_and_seeded_access(client, auth_headers_factory):
    owner_h = auth_headers_factory("tanushri@orbitflow.com", "Tanushri Sapate")
    riya_h = auth_headers_factory("riya@orbitflow.com", "Riya Sharma")
    alice_h = auth_headers_factory("alice@external.com", "Alice External")

    # Seeded access check: m-ts does NOT belong to ws-research, while m-rs owns it
    assert (
        client.get("/api/v1/workspaces/ws-research", headers=owner_h).status_code == 403
    )
    assert (
        client.get("/api/v1/workspaces/ws-research", headers=riya_h).status_code == 200
    )
    assert (
        client.get(
            "/api/v1/projects", params={"workspaceId": "ws-research"}, headers=owner_h
        ).status_code
        == 403
    )

    # New isolated user creates her own workspace, project, task
    assert client.get("/api/v1/workspaces", headers=alice_h).json() == []
    assert client.get("/api/v1/projects", headers=alice_h).json() == []
    assert client.get("/api/v1/tasks", headers=alice_h).json() == []

    alice_ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Alice Private Space"},
        headers=alice_h,
    ).json()
    alice_proj = client.post(
        "/api/v1/projects",
        json={"workspaceId": alice_ws["id"], "name": "Alice Secret Project"},
        headers=alice_h,
    ).json()
    alice_task = client.post(
        "/api/v1/tasks",
        json={"projectId": alice_proj["id"], "title": "Alice Secret Task"},
        headers=alice_h,
    ).json()

    # Alice sees only her own workspace/project/task/member
    assert [w["id"] for w in client.get("/api/v1/workspaces", headers=alice_h).json()] == [
        alice_ws["id"]
    ]
    assert [p["id"] for p in client.get("/api/v1/projects", headers=alice_h).json()] == [
        alice_proj["id"]
    ]
    assert [t["id"] for t in client.get("/api/v1/tasks", headers=alice_h).json()] == [
        alice_task["id"]
    ]
    alice_members = client.get("/api/v1/members", headers=alice_h).json()
    assert len(alice_members) == 1
    assert alice_members[0]["email"] == "alice@external.com"

    # Alice cannot access any resource in ws-product
    for method, path, body in [
        ("GET", "/api/v1/workspaces/ws-product", None),
        ("PATCH", "/api/v1/workspaces/ws-product", {"name": "Hack"}),
        ("GET", "/api/v1/projects/proj-orbitflow", None),
        ("POST", "/api/v1/projects", {"workspaceId": "ws-product", "name": "Hack"}),
        ("GET", "/api/v1/tasks/task-1", None),
        ("POST", "/api/v1/tasks", {"projectId": "proj-orbitflow", "title": "Hack"}),
        ("PATCH", "/api/v1/tasks/task-1", {"title": "Hack"}),
        ("DELETE", "/api/v1/tasks/task-1", None),
        ("POST", "/api/v1/tasks/task-1/comments", {"text": "Hack"}),
        ("GET", "/api/v1/activities?projectId=proj-orbitflow", None),
        ("GET", "/api/v1/analytics/summary?projectId=proj-orbitflow", None),
        ("GET", "/api/v1/members/m-ts", None),
        ("PATCH", "/api/v1/members/m-nk", {"name": "Hack"}),
        ("DELETE", "/api/v1/members/m-nk", None),
    ]:
        res = client.request(method, path, json=body, headers=alice_h)
        assert res.status_code == 403, f"Expected 403 for {method} {path}, got {res.status_code}"

    # Existing Owner m-ts cannot access Alice's private workspace/project/task either
    assert (
        client.get(f"/api/v1/workspaces/{alice_ws['id']}", headers=owner_h).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/projects/{alice_proj['id']}", headers=owner_h).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/tasks/{alice_task['id']}", headers=owner_h).status_code
        == 403
    )


def test_project_level_rbac_independent_roles_and_viewer_isolation(
    client, auth_headers_factory
):
    owner_h = auth_headers_factory("owner.pm@orbitflow.com", "Workspace Owner")
    rahul_h = auth_headers_factory("rahul@orbitflow.com", "Rahul")
    outsider_h = auth_headers_factory("outsider.pm@orbitflow.com", "Outsider")

    # Resolve Rahul's and Outsider's member IDs
    rahul_me = client.get("/api/v1/auth/me", headers=rahul_h).json()
    rahul_id = rahul_me["memberId"]
    outsider_me = client.get("/api/v1/auth/me", headers=outsider_h).json()
    outsider_id = outsider_me["memberId"]

    # Owner creates a workspace and invites Rahul via consent-based invitation
    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Multi-Project Workspace"},
        headers=owner_h,
    ).json()
    ws_id = ws["id"]
    from tests.conftest import extract_latest_email_token
    assert (
        client.post(
            f"/api/v1/workspaces/{ws_id}/invitations",
            json={"email": "rahul@orbitflow.com", "role": "Member"},
            headers=owner_h,
        ).status_code
        == 202
    )
    rahul_inv_token = extract_latest_email_token(client, "rahul@orbitflow.com")
    assert (
        client.post(
            "/api/v1/workspaces/invitations/accept",
            json={"token": rahul_inv_token},
            headers=rahul_h,
        ).status_code
        == 200
    )

    # Owner creates 4 projects in the same workspace
    proj_a = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project A"},
        headers=owner_h,
    ).json()
    proj_b = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project B"},
        headers=owner_h,
    ).json()
    proj_c = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project C"},
        headers=owner_h,
    ).json()
    proj_d = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project D (No Access)"},
        headers=owner_h,
    ).json()

    # Assign Rahul different roles in A (Admin), B (Member), C (Viewer), and none in D
    assert (
        client.post(
            f"/api/v1/projects/{proj_a['id']}/members",
            json={"memberId": rahul_id, "role": "Admin"},
            headers=owner_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_b['id']}/members",
            json={"memberId": rahul_id, "role": "Member"},
            headers=owner_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_c['id']}/members",
            json={"memberId": rahul_id, "role": "Viewer"},
            headers=owner_h,
        ).status_code
        == 201
    )

    # List projects returns only A, B, C (excludes Project D)
    listed_ids = {
        p["id"] for p in client.get("/api/v1/projects", headers=rahul_h).json()
    }
    assert listed_ids == {proj_a["id"], proj_b["id"], proj_c["id"]}

    # Cannot access Project D without project membership even though Rahul is in workspace
    for method, path, body in [
        ("GET", f"/api/v1/projects/{proj_d['id']}", None),
        ("PATCH", f"/api/v1/projects/{proj_d['id']}", {"name": "Hacked"}),
        ("DELETE", f"/api/v1/projects/{proj_d['id']}", None),
        ("GET", f"/api/v1/projects/{proj_d['id']}/members", None),
        ("POST", "/api/v1/tasks", {"projectId": proj_d["id"], "title": "Hack"}),
        ("GET", f"/api/v1/analytics/summary?projectId={proj_d['id']}", None),
        ("GET", f"/api/v1/activities?projectId={proj_d['id']}", None),
    ]:
        res = client.request(method, path, json=body, headers=rahul_h)
        assert res.status_code == 403, f"Expected 403 for {method} {path}, got {res.status_code}"

    # Verify workspace membership before granting project access
    non_ws_invite = client.post(
        f"/api/v1/projects/{proj_a['id']}/members",
        json={"memberId": outsider_id, "role": "Member"},
        headers=owner_h,
    )
    assert non_ws_invite.status_code == 400

    # --- Project A (Rahul = Admin) ---
    assert (
        client.patch(
            f"/api/v1/projects/{proj_a['id']}",
            json={"name": "Project A Admin Edited"},
            headers=rahul_h,
        ).status_code
        == 200
    )
    task_a = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_a["id"], "title": "Task A"},
        headers=rahul_h,
    )
    assert task_a.status_code == 201
    task_a_id = task_a.json()["id"]
    assert (
        client.delete(f"/api/v1/tasks/{task_a_id}", headers=rahul_h).status_code == 204
    )
    # Admin CANNOT delete Project A (Owner only) or escalate to Owner / modify Owner
    assert (
        client.delete(f"/api/v1/projects/{proj_a['id']}", headers=rahul_h).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/projects/{proj_a['id']}/members/{rahul_id}",
            json={"role": "Owner"},
            headers=rahul_h,
        ).status_code
        == 422
    )
    owner_pm = [
        m for m in client.get(f"/api/v1/projects/{proj_a['id']}/members", headers=rahul_h).json()
        if m["role"] == "Owner"
    ][0]
    assert (
        client.patch(
            f"/api/v1/projects/{proj_a['id']}/members/{owner_pm['memberId']}",
            json={"role": "Viewer"},
            headers=rahul_h,
        ).status_code
        == 400
    )
    assert (
        client.delete(
            f"/api/v1/projects/{proj_a['id']}/members/{owner_pm['memberId']}",
            headers=rahul_h,
        ).status_code
        == 400
    )

    # --- Project B (Rahul = Member) ---
    task_b = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_b["id"], "title": "Task B"},
        headers=rahul_h,
    )
    assert task_b.status_code == 201
    task_b_id = task_b.json()["id"]
    assert (
        client.patch(
            f"/api/v1/tasks/{task_b_id}",
            json={"status": "in_progress"},
            headers=rahul_h,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/tasks/{task_b_id}/comments",
            json={"text": "Member comment"},
            headers=rahul_h,
        ).status_code
        == 201
    )
    # Member CANNOT edit/delete project, delete task, or manage project members
    assert (
        client.patch(
            f"/api/v1/projects/{proj_b['id']}",
            json={"name": "Blocked"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/tasks/{task_b_id}", headers=rahul_h).status_code == 403
    )
    assert (
        client.patch(
            f"/api/v1/projects/{proj_b['id']}/members/{rahul_id}",
            json={"role": "Admin"},
            headers=rahul_h,
        ).status_code
        == 403
    )

    # --- Project C (Rahul = Viewer) ---
    task_c = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_c["id"], "title": "Owner Task C"},
        headers=owner_h,
    ).json()
    task_c_id = task_c["id"]
    # Viewer CAN read project, members, tasks, comments, analytics
    assert (
        client.get(f"/api/v1/projects/{proj_c['id']}", headers=rahul_h).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/projects/{proj_c['id']}/members", headers=rahul_h
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/tasks/{task_c_id}", headers=rahul_h).status_code == 200
    assert (
        client.get(
            f"/api/v1/analytics/summary",
            params={"projectId": proj_c["id"]},
            headers=rahul_h,
        ).status_code
        == 200
    )
    # Viewer CANNOT create/edit/delete tasks, post comments, edit project, or manage members
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj_c["id"], "title": "Viewer Blocked"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/tasks/{task_c_id}",
            json={"status": "done"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/api/v1/tasks/{task_c_id}", headers=rahul_h).status_code == 403
    )
    assert (
        client.post(
            f"/api/v1/tasks/{task_c_id}/comments",
            json={"text": "Viewer comment blocked"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/projects/{proj_c['id']}/members/{rahul_id}",
            json={"role": "Admin"},
            headers=rahul_h,
        ).status_code
        == 403
    )

    # Role isolation: changing Rahul's role in Project B to Viewer does NOT change Project A (Admin)
    assert (
        client.patch(
            f"/api/v1/projects/{proj_b['id']}/members/{rahul_id}",
            json={"role": "Viewer"},
            headers=owner_h,
        ).status_code
        == 200
    )
    roles_a = {
        m["memberId"]: m["role"]
        for m in client.get(f"/api/v1/projects/{proj_a['id']}/members", headers=owner_h).json()
    }
    roles_b = {
        m["memberId"]: m["role"]
        for m in client.get(f"/api/v1/projects/{proj_b['id']}/members", headers=owner_h).json()
    }
    roles_c = {
        m["memberId"]: m["role"]
        for m in client.get(f"/api/v1/projects/{proj_c['id']}/members", headers=owner_h).json()
    }
    assert roles_a[rahul_id] == "Admin"
    assert roles_b[rahul_id] == "Viewer"
    assert roles_c[rahul_id] == "Viewer"
    # Project B now blocks Rahul from creating tasks
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj_b["id"], "title": "Now Viewer Blocked"},
            headers=rahul_h,
        ).status_code
        == 403
    )
    # Project A still allows Rahul (Admin) to create/delete tasks
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj_a["id"], "title": "Still Admin"},
            headers=rahul_h,
        ).status_code
        == 201
    )

    # Removing Rahul from the parent workspace revokes access to ALL projects in that workspace
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws_id}/members/{rahul_id}", headers=owner_h
        ).status_code
        == 204
    )
    assert (
        client.get(f"/api/v1/projects/{proj_a['id']}", headers=rahul_h).status_code
        == 403
    )
    assert client.get("/api/v1/projects", headers=rahul_h).json() == []

    # Owner can delete project
    assert (
        client.delete(f"/api/v1/projects/{proj_a['id']}", headers=owner_h).status_code
        == 204
    )
