def _add_ws_member_by_email(client, owner_headers, ws_id: str, email: str, role: str = "Member") -> dict:
    lookup = client.post(
        f"/api/v1/workspaces/{ws_id}/members/lookup",
        json={"email": email},
        headers=owner_headers,
    )
    assert lookup.status_code == 200, lookup.text
    assert lookup.json()["found"] is True
    added = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        json={"email": email, "role": role},
        headers=owner_headers,
    )
    assert added.status_code == 201, added.text
    return added.json()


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

    # Admin can remove non-owner; unknown email cannot be added; registered account can be re-added as Member
    assert (
        client.delete(
            "/api/v1/workspaces/ws-product/members/m-ap",
            headers=admin_h,
        ).status_code
        == 204
    )
    unknown_lookup = client.post(
        "/api/v1/workspaces/ws-product/members/lookup",
        json={"email": "nobody.registered@example.com"},
        headers=owner_h,
    )
    assert unknown_lookup.status_code == 200
    assert unknown_lookup.json()["found"] is False
    unknown_add = client.post(
        "/api/v1/workspaces/ws-product/members",
        json={"email": "nobody.registered@example.com"},
        headers=owner_h,
    )
    assert unknown_add.status_code == 404

    auth_headers_factory("aditya@orbitflow.com", "Aditya Patil")
    rejoined = _add_ws_member_by_email(client, owner_h, "ws-product", "aditya@orbitflow.com")
    assert rejoined["role"] == "Member"

    # Duplicate workspace membership prevented
    assert (
        client.post(
            "/api/v1/workspaces/ws-product/members",
            json={"email": "aditya@orbitflow.com"},
            headers=owner_h,
        ).status_code
        == 409
    )

    # Delete workspace: Owner ONLY (Admin and Member get 403)
    temp_ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Role Delete Test WS"},
        headers=owner_h,
    )
    assert temp_ws.status_code == 201
    temp_ws_id = temp_ws.json()["id"]
    assert temp_ws.json()["ownerId"] == "m-ts"

    for invitee_email in ("neha@orbitflow.com", "aarav@orbitflow.com"):
        _add_ws_member_by_email(client, owner_h, temp_ws_id, invitee_email)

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

    # Normal Workspace Member CAN view projects and CAN create a project inside their workspace,
    # becoming Project Admin of that project while their workspace role remains Member.
    assert (
        client.get(
            "/api/v1/projects", params={"workspaceId": "ws-product"}, headers=member_h
        ).status_code
        == 200
    )
    member_proj_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": "ws-product", "name": "Member Created Project"},
        headers=member_h,
    )
    assert member_proj_res.status_code == 201
    member_proj_id = member_proj_res.json()["id"]
    member_proj_roster = client.get(
        f"/api/v1/projects/{member_proj_id}/members", headers=member_h
    ).json()
    assert [(m["memberId"], m["role"]) for m in member_proj_roster] == [("m-aa", "Admin")]
    assert client.get(f"/api/v1/projects/{member_proj_id}", headers=owner_h).status_code == 403
    assert client.get(f"/api/v1/projects/{member_proj_id}", headers=admin_h).status_code == 403
    ws_product_roles = {
        m["memberId"]: m["role"]
        for m in client.get("/api/v1/workspaces/ws-product/members", headers=owner_h).json()
    }
    assert ws_product_roles["m-aa"] == "Member"

    # Workspace Member STILL cannot edit/delete other projects where they are not Project Admin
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


def test_project_level_rbac_independent_roles_and_private_isolation(
    client, auth_headers_factory
):
    owner_h = auth_headers_factory("owner.pm@orbitflow.com", "User A Owner")
    admin_ws_h = auth_headers_factory("admin.pm@orbitflow.com", "User B WS Admin")
    member_c_h = auth_headers_factory("memberc.pm@orbitflow.com", "User C WS Member")
    member_d_h = auth_headers_factory("memberd.pm@orbitflow.com", "User D WS Member")
    outsider_h = auth_headers_factory("outsider.pm@orbitflow.com", "Outsider")

    owner_id = client.get("/api/v1/auth/me", headers=owner_h).json()["memberId"]
    admin_ws_id = client.get("/api/v1/auth/me", headers=admin_ws_h).json()["memberId"]
    member_c_id = client.get("/api/v1/auth/me", headers=member_c_h).json()["memberId"]
    member_d_id = client.get("/api/v1/auth/me", headers=member_d_h).json()["memberId"]
    outsider_id = client.get("/api/v1/auth/me", headers=outsider_h).json()["memberId"]

    # 1. Workspace creator becomes Owner; added accounts default to Member
    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "TechNova"},
        headers=owner_h,
    ).json()
    ws_id = ws["id"]
    assert ws["ownerId"] == owner_id

    added_b = _add_ws_member_by_email(client, owner_h, ws_id, "admin.pm@orbitflow.com")
    assert added_b["role"] == "Member"
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_id}/members/{admin_ws_id}",
            json={"role": "Admin"},
            headers=owner_h,
        ).status_code
        == 200
    )
    _add_ws_member_by_email(client, owner_h, ws_id, "memberc.pm@orbitflow.com")
    _add_ws_member_by_email(client, owner_h, ws_id, "memberd.pm@orbitflow.com")

    # 2. Owner creates Project A -> Project Admin; Admin B creates Project B -> Project Admin
    proj_a = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project A"},
        headers=owner_h,
    ).json()
    proj_b = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project B"},
        headers=admin_ws_h,
    ).json()
    proj_c = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Project C (Secret)"},
        headers=owner_h,
    ).json()

    proj_a_roster = client.get(f"/api/v1/projects/{proj_a['id']}/members", headers=owner_h).json()
    assert len(proj_a_roster) == 1
    assert proj_a_roster[0]["memberId"] == owner_id
    assert proj_a_roster[0]["role"] == "Admin"

    # Workspace Owner does NOT automatically get access to Project B created by WS Admin B
    assert client.get(f"/api/v1/projects/{proj_b['id']}", headers=owner_h).status_code == 403
    assert [p["id"] for p in client.get("/api/v1/projects", headers=owner_h).json()] == [
        proj_c["id"],
        proj_a["id"],
    ]

    # Add User A (Workspace Owner) as normal Member in Project B, and User C as Member in Project A, etc.
    # Default role when omitted is Member
    assert (
        client.post(
            f"/api/v1/projects/{proj_b['id']}/members",
            json={"memberId": owner_id},
            headers=admin_ws_h,
        ).json()["role"]
        == "Member"
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_a['id']}/members",
            json={"memberId": admin_ws_id, "role": "Member"},
            headers=owner_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_a['id']}/members",
            json={"memberId": member_c_id, "role": "Member"},
            headers=owner_h,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_b['id']}/members",
            json={"memberId": member_d_id, "role": "Member"},
            headers=admin_ws_h,
        ).status_code
        == 201
    )

    # Reject deprecated/duplicate project roles (Owner, Viewer)
    for bad_role in ("Owner", "Viewer"):
        assert (
            client.post(
                f"/api/v1/projects/{proj_a['id']}/members",
                json={"memberId": member_d_id, "role": bad_role},
                headers=owner_h,
            ).status_code
            == 422
        )

    # Non-workspace outsider cannot be added to a project
    assert (
        client.post(
            f"/api/v1/projects/{proj_a['id']}/members",
            json={"memberId": outsider_id, "role": "Member"},
            headers=owner_h,
        ).status_code
        == 400
    )

    # Project listing returns ONLY authorized projects
    assert {p["id"] for p in client.get("/api/v1/projects", headers=owner_h).json()} == {
        proj_a["id"],
        proj_b["id"],
        proj_c["id"],
    }
    assert {p["id"] for p in client.get("/api/v1/projects", headers=member_c_h).json()} == {
        proj_a["id"]
    }
    assert {p["id"] for p in client.get("/api/v1/projects", headers=member_d_h).json()} == {
        proj_b["id"]
    }

    # Seed task & comment in Project C (where only Owner A is a member) and Project B (where Owner A is Member)
    task_c = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_c["id"], "title": "Secret Task C"},
        headers=owner_h,
    ).json()
    task_b = client.post(
        "/api/v1/tasks",
        json={"projectId": proj_b["id"], "title": "Project B Task", "assigneeId": member_d_id},
        headers=admin_ws_h,
    ).json()
    client.post(
        f"/api/v1/tasks/{task_b['id']}/comments",
        json={"text": "Member D historical comment"},
        headers=member_d_h,
    )

    # Non-members (even WS Admin B or WS Member C) cannot access Project C via direct API
    for caller_h in (admin_ws_h, member_c_h):
        for method, path, body in [
            ("GET", f"/api/v1/projects/{proj_c['id']}", None),
            ("PATCH", f"/api/v1/projects/{proj_c['id']}", {"name": "Hacked"}),
            ("DELETE", f"/api/v1/projects/{proj_c['id']}", None),
            ("GET", f"/api/v1/projects/{proj_c['id']}/members", None),
            ("POST", f"/api/v1/projects/{proj_c['id']}/members", {"memberId": member_d_id}),
            ("GET", f"/api/v1/tasks/{task_c['id']}", None),
            ("POST", "/api/v1/tasks", {"projectId": proj_c["id"], "title": "Hack"}),
            ("GET", f"/api/v1/tasks/{task_c['id']}/comments", None),
            ("GET", f"/api/v1/analytics/summary?projectId={proj_c['id']}", None),
            ("GET", f"/api/v1/activities?projectId={proj_c['id']}", None),
        ]:
            assert client.request(method, path, json=body, headers=caller_h).status_code == 403

    # Workspace Owner (who is only Project Member in B) CANNOT edit/delete Project B, delete tasks, or manage Project B members
    assert (
        client.patch(
            f"/api/v1/projects/{proj_b['id']}",
            json={"name": "Blocked Owner"},
            headers=owner_h,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/projects/{proj_b['id']}", headers=owner_h).status_code == 403
    assert client.delete(f"/api/v1/tasks/{task_b['id']}", headers=owner_h).status_code == 403
    assert (
        client.post(
            f"/api/v1/projects/{proj_b['id']}/members",
            json={"memberId": member_c_id, "role": "Member"},
            headers=owner_h,
        ).status_code
        == 403
    )
    # Yet Owner A CAN work on tasks in Project B as a Project Member
    assert (
        client.patch(
            f"/api/v1/tasks/{task_b['id']}",
            json={"status": "in_progress"},
            headers=owner_h,
        ).status_code
        == 200
    )
    # And Workspace Owner does NOT receive notifications for private Project B events unless a member;
    # let's verify Admin C cannot see Project C tasks/analytics
    # Promote User C to Admin in Project A -> can manage Project A; cannot demote/remove last Admin if only 1
    assert (
        client.patch(
            f"/api/v1/projects/{proj_a['id']}/members/{member_c_id}",
            json={"role": "Admin"},
            headers=owner_h,
        ).status_code
        == 200
    )
    # With 2 Admins (Owner A & C), demoting Owner A is valid; then C is sole Admin and cannot demote/remove self
    assert (
        client.patch(
            f"/api/v1/projects/{proj_a['id']}/members/{owner_id}",
            json={"role": "Member"},
            headers=member_c_h,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/projects/{proj_a['id']}/members/{member_c_id}",
            json={"role": "Member"},
            headers=member_c_h,
        ).status_code
        == 400
    )
    assert (
        client.delete(
            f"/api/v1/projects/{proj_a['id']}/members/{member_c_id}",
            headers=member_c_h,
        ).status_code
        == 400
    )

    # Removing Member D from Project B does NOT remove Member D from TechNova workspace, and preserves tasks/activities
    assert (
        client.delete(
            f"/api/v1/projects/{proj_b['id']}/members/{member_d_id}",
            headers=admin_ws_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/workspaces/{ws_id}", headers=member_d_h).status_code == 200
    assert client.get(f"/api/v1/projects/{proj_b['id']}", headers=member_d_h).status_code == 403
    assert client.get(f"/api/v1/tasks/{task_b['id']}", headers=admin_ws_h).status_code == 200
    assert (
        len(client.get(f"/api/v1/tasks/{task_b['id']}/comments", headers=admin_ws_h).json()) == 1
    )

    # Removing User C from workspace revokes ALL project access in TechNova while preserving historical tasks/activities
    assert (
        client.delete(
            f"/api/v1/workspaces/{ws_id}/members/{member_c_id}",
            headers=owner_h,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/workspaces/{ws_id}", headers=member_c_h).status_code == 403
    assert client.get(f"/api/v1/projects/{proj_a['id']}", headers=member_c_h).status_code == 403
    assert client.get("/api/v1/projects", headers=member_c_h).json() == []
    # Project A Admin (Owner A or remaining) / Project A still retains historical activities
    assert (
        len(client.get(f"/api/v1/activities?projectId={proj_a['id']}", headers=owner_h).json()) >= 1
    )

    # Project creator / Project Admin C (or B for Project B) CAN delete their project
    assert client.delete(f"/api/v1/projects/{proj_b['id']}", headers=admin_ws_h).status_code == 204


def test_workspace_member_can_create_project_and_stays_workspace_member(
    client, auth_headers_factory
):
    owner_h = auth_headers_factory("ws_owner_proj@example.com", "WS Owner Proj")
    admin_h = auth_headers_factory("ws_admin_proj@example.com", "WS Admin Proj")
    member_h = auth_headers_factory("ws_member_proj@example.com", "WS Member Proj")
    outsider_h = auth_headers_factory("ws_outsider_proj@example.com", "WS Outsider Proj")

    owner_id = client.get("/api/v1/auth/me", headers=owner_h).json()["memberId"]
    admin_id = client.get("/api/v1/auth/me", headers=admin_h).json()["memberId"]
    member_id = client.get("/api/v1/auth/me", headers=member_h).json()["memberId"]

    ws = client.post(
        "/api/v1/workspaces",
        json={"name": "Member Creation WS"},
        headers=owner_h,
    ).json()
    ws_id = ws["id"]

    _add_ws_member_by_email(client, owner_h, ws_id, "ws_admin_proj@example.com", role="Admin")
    _add_ws_member_by_email(client, owner_h, ws_id, "ws_member_proj@example.com", role="Member")

    # Normal Workspace Member CAN create a project inside their workspace
    proj_res = client.post(
        "/api/v1/projects",
        json={"workspaceId": ws_id, "name": "Member Owned Project"},
        headers=member_h,
    )
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]

    # Creator automatically becomes Project Admin; no other workspace member gets automatic access
    roster = client.get(f"/api/v1/projects/{proj_id}/members", headers=member_h).json()
    assert len(roster) == 1
    assert roster[0]["memberId"] == member_id
    assert roster[0]["role"] == "Admin"

    assert client.get(f"/api/v1/projects/{proj_id}", headers=owner_h).status_code == 403
    assert client.get(f"/api/v1/projects/{proj_id}", headers=admin_h).status_code == 403
    assert (
        client.post(
            "/api/v1/tasks",
            json={"projectId": proj_id, "title": "Owner blocked task"},
            headers=owner_h,
        ).status_code
        == 403
    )

    # Creator's Workspace role remains unchanged ("Member"), and workspace management remains blocked (403)
    ws_members = {
        m["memberId"]: m["role"]
        for m in client.get(f"/api/v1/workspaces/{ws_id}/members", headers=owner_h).json()
    }
    assert ws_members == {
        owner_id: "Owner",
        admin_id: "Admin",
        member_id: "Member",
    }
    assert (
        client.patch(
            f"/api/v1/workspaces/{ws_id}",
            json={"name": "Member Rename Blocked"},
            headers=member_h,
        ).status_code
        == 403
    )

    # Creator (as Project Admin) can add Workspace Owner and Workspace Admin as normal Project Members
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/members",
            json={"memberId": owner_id},
            headers=member_h,
        ).json()["role"]
        == "Member"
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/members",
            json={"memberId": admin_id},
            headers=member_h,
        ).json()["role"]
        == "Member"
    )
    for project_member_h in (owner_h, admin_h):
        assert (
            client.patch(
                f"/api/v1/projects/{proj_id}",
                json={"name": "Normal Project Member Rename Blocked"},
                headers=project_member_h,
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/projects/{proj_id}",
                headers=project_member_h,
            ).status_code
            == 403
        )

    # Non-workspace outsider still cannot create a project in that workspace
    assert (
        client.post(
            "/api/v1/projects",
            json={"workspaceId": ws_id, "name": "Outsider Blocked Project"},
            headers=outsider_h,
        ).status_code
        == 403
    )
