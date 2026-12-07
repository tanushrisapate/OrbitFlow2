from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core.dependencies import get_current_member_id, get_task_service
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.models import Member
from app.schemas import (
    CommentCreate,
    MemberCreate,
    MemberUpdate,
    ProjectCreate,
    ProjectMemberInviteRequest,
    SettingsUpdate,
    TaskCreate,
    TaskUpdate,
    WorkspaceCreate,
    WorkspaceMemberInviteRequest,
    WorkspaceUpdate,
)
from app.services import (
    ActivityService,
    AnalyticsService,
    MemberService,
    NotificationService,
    ProjectService,
    SettingsService,
    TaskService,
    WorkspaceService,
)


class _InMemoryRepo:
    def __init__(self, items=None):
        self.items = dict(items or {})
        self.committed = 0

    def add(self, instance):
        self.items[instance.id] = instance
        return instance

    def delete(self, instance):
        self.items.pop(instance.id, None)

    def commit(self):
        self.committed += 1

    def refresh(self, _instance):
        return None


class _FakeTaskRepo(_InMemoryRepo):
    def list_all(
        self,
        *,
        project_id=None,
        project_ids=None,
        status=None,
        priority=None,
        assignee_id=None,
        q=None,
    ):
        result = list(self.items.values())
        if project_ids is not None:
            result = [t for t in result if t.project_id in project_ids]
        if project_id:
            result = [t for t in result if t.project_id == project_id]
        if status:
            result = [t for t in result if t.status == status]
        if priority:
            result = [t for t in result if t.priority == priority]
        if assignee_id:
            result = [t for t in result if t.assignee_id == assignee_id]
        if q:
            ql = q.lower()
            result = [t for t in result if ql in t.title.lower()]
        return result

    def list_for_analytics(self, *, project_id=None, project_ids=None):
        return self.list_all(project_id=project_id, project_ids=project_ids)

    def get_by_id(self, task_id, *, with_comments=False):
        return self.items.get(task_id)

    def reassign_assignee(self, from_member_id, to_member_id, *, project_ids=None):
        for task in self.items.values():
            if task.assignee_id == from_member_id and (
                project_ids is None or task.project_id in project_ids
            ):
                task.assignee_id = to_member_id


class _FakeProjectRepo(_InMemoryRepo):
    def list_all(self, *, workspace_id=None, workspace_ids=None, project_ids=None, q=None):
        result = list(self.items.values())
        if workspace_ids is not None:
            result = [p for p in result if p.workspace_id in workspace_ids]
        if project_ids is not None:
            result = [p for p in result if p.id in project_ids]
        if workspace_id:
            result = [p for p in result if p.workspace_id == workspace_id]
        return result

    def get_by_id(self, project_id, *, with_members=False):
        return self.items.get(project_id)

    def list_memberships(self, project_id):
        proj = self.items.get(project_id)
        return list(getattr(proj, "memberships", []) or []) if proj is not None else []

    def list_ids_by_workspace(self, workspace_id):
        return {p.id for p in self.items.values() if p.workspace_id == workspace_id}


class _FakeWorkspaceRepo(_InMemoryRepo):
    def list_all(self, *, q=None, sort_by="recent", sort_order="desc", member_id=None):
        return list(self.items.values())

    def get_by_id(self, workspace_id, *, with_members=False):
        return self.items.get(workspace_id)

    def list_by_ids(self, workspace_ids, *, with_members=False):
        return [self.items[wid] for wid in workspace_ids if wid in self.items]

    def delete(self, instance):
        if hasattr(instance, "workspace_id") and hasattr(instance, "member_id") and not hasattr(instance, "id"):
            ws = self.items.get(instance.workspace_id)
            if ws is not None and getattr(ws, "memberships", None) is not None:
                ws.memberships = [
                    wm for wm in ws.memberships if wm.member_id != instance.member_id
                ]
            return
        super().delete(instance)

    def get_membership(self, workspace_id, member_id):
        ws = self.items.get(workspace_id)
        if ws is None:
            return None
        for wm in getattr(ws, "memberships", []) or []:
            if wm.member_id == member_id:
                return wm
        return None

    def list_workspace_ids_for_member(self, member_id):
        return {
            ws.id
            for ws in self.items.values()
            if any(wm.member_id == member_id for wm in (getattr(ws, "memberships", []) or []))
        }

    def is_owner_of_any_workspace(self, member_id):
        return any(ws.owner_id == member_id for ws in self.items.values())


class _FakeUserRepo:
    def __init__(self, users=None):
        self.items = {u.id: u for u in (users or [])}

    def get_by_email(self, email):
        clean = email.strip().lower()
        for u in self.items.values():
            if u.email.lower() == clean:
                return u
        return None

    def get_by_member_id(self, member_id):
        for u in self.items.values():
            if u.member_id == member_id:
                return u
        return None


class _FakeAuthz:
    def __init__(self, ws_repo=None, proj_repo=None, task_repo=None, member_repo=None, user_repo=None):
        self.workspace_repo = ws_repo
        self.project_repo = proj_repo
        self.task_repo = task_repo
        self.member_repo = member_repo
        self.user_repo = user_repo

    def require_workspace_access(self, workspace_id, actor_member_id, **_kwargs):
        ws = self.workspace_repo.get_by_id(workspace_id)
        if ws is None:
            raise NotFoundError("Workspace not found.")
        return ws, SimpleNamespace(member_id=actor_member_id, role="Owner")

    def require_project_access(self, project_id, actor_member_id, **_kwargs):
        proj = self.project_repo.get_by_id(project_id)
        if proj is None:
            raise NotFoundError("Project not found.")
        return proj

    def require_task_access(self, task_id, actor_member_id, **_kwargs):
        task = self.task_repo.get_by_id(task_id)
        if task is None:
            raise NotFoundError("Task not found.")
        proj = self.require_project_access(task.project_id, actor_member_id)
        return task, proj

    def get_accessible_workspace_ids(self, actor_member_id):
        return set(self.workspace_repo.items.keys()) if self.workspace_repo else set()

    def get_accessible_project_ids(self, actor_member_id, *, workspace_id=None):
        return set(self.project_repo.items.keys()) if self.project_repo else set()

    def get_accessible_member_ids(self, actor_member_id):
        return set(self.member_repo.items.keys()) if self.member_repo else set()

    def require_any_admin_workspace(self, actor_member_id):
        return set(self.workspace_repo.items.keys()) if self.workspace_repo else set()

    def require_member_manage_access(self, target_member_id, actor_member_id):
        member = self.member_repo.get_by_id(target_member_id)
        if member is None:
            raise NotFoundError("Member not found.")
        if (
            self.user_repo is not None
            and self.user_repo.get_by_member_id(target_member_id) is not None
        ):
            raise ForbiddenError(
                "User accounts cannot be deleted globally; remove them from the workspace instead."
            )
        return member


class _FakeMemberRepo(_InMemoryRepo):
    def list_all(self, *, role=None, q=None, member_ids=None):
        result = list(self.items.values())
        if member_ids is not None:
            result = [m for m in result if m.id in member_ids]
        return result

    def get_by_id(self, member_id):
        return self.items.get(member_id)

    def get_by_email(self, email, *, exclude_member_id=None):
        for m in self.items.values():
            if m.email.lower() == email.lower() and m.id != exclude_member_id:
                return m
        return None

    def list_by_ids(self, member_ids):
        return [self.items[mid] for mid in member_ids if mid in self.items]

    def get_first(self):
        return next(iter(self.items.values()), None)

    def count(self):
        return len(self.items)


class _FakeCommentRepo(_InMemoryRepo):
    def list_by_task(self, task_id):
        return [c for c in self.items.values() if c.task_id == task_id]


class _FakeActivityService:
    def __init__(self, member_repo, project_repo=None):
        self.member_repo = member_repo
        self.events = []
        self.deleted_notifications_for = []

    def record_activity(self, **kwargs):
        self.events.append(kwargs)
        return SimpleNamespace(**kwargs)

    def resolve_members(self, member_ids):
        if not member_ids:
            return []
        found = self.member_repo.list_by_ids(member_ids)
        if len(found) != len(set(member_ids)):
            raise NotFoundError("One or more members not found.")
        return found

    def delete_project_notifications(self, project_ids):
        self.deleted_notifications_for.append(project_ids)


def test_task_service_unit_lifecycle_with_injected_fakes():
    owner = SimpleNamespace(id="m-ts", name="Owner", email="owner@orbitflow.com", role="Admin")
    ws = SimpleNamespace(
        id="ws-1",
        owner_id="m-ts",
        memberships=[SimpleNamespace(member_id="m-ts", role="Owner")],
    )
    proj = SimpleNamespace(id="p-1", workspace_id="ws-1", name="Core", tasks=[])
    task_repo = _FakeTaskRepo()
    ws_repo = _FakeWorkspaceRepo({"ws-1": ws})
    proj_repo = _FakeProjectRepo({"p-1": proj})
    mem_repo = _FakeMemberRepo({"m-ts": owner})
    comment_repo = _FakeCommentRepo()
    act_service = _FakeActivityService(mem_repo)
    authz = _FakeAuthz(ws_repo=ws_repo, proj_repo=proj_repo, task_repo=task_repo, member_repo=mem_repo)

    service = TaskService(task_repo, proj_repo, mem_repo, comment_repo, act_service, authz)

    created = service.create_task(
        TaskCreate(project_id="p-1", title="Unit Task", priority="high"),
        actor_member_id="m-ts",
    )
    assert created.completed_at is None
    assert task_repo.committed == 1
    assert act_service.events[-1]["activity_type"] == "create"

    updated = service.update_task(
        created.id, TaskUpdate(status="done"), actor_member_id="m-ts"
    )
    assert updated.completed_at is not None
    assert act_service.events[-1]["activity_type"] == "complete"

    with pytest.raises(NotFoundError):
        service.create_task(
            TaskCreate(project_id="missing", title="Fail"), actor_member_id="m-ts"
        )


def test_workspace_project_member_and_analytics_services_unit():
    owner = Member(
        id="m-ts",
        name="Owner",
        initials="OW",
        email="owner@orbitflow.com",
        role="Admin",
        palette_index=0,
    )
    maya = Member(
        id="m-maya",
        name="Maya Lin",
        initials="ML",
        email="maya@orbitflow.com",
        role="Member",
        palette_index=1,
    )
    maya_user = SimpleNamespace(
        id="usr-maya",
        email="maya@orbitflow.com",
        full_name="Maya Lin",
        is_active=True,
        is_verified=True,
        member_id="m-maya",
    )
    mem_repo = _FakeMemberRepo({"m-ts": owner, "m-maya": maya})
    user_repo = _FakeUserRepo([maya_user])
    ws_repo = _FakeWorkspaceRepo()
    proj_repo = _FakeProjectRepo()
    task_repo = _FakeTaskRepo()
    act_service = _FakeActivityService(mem_repo)
    authz = _FakeAuthz(
        ws_repo=ws_repo,
        proj_repo=proj_repo,
        task_repo=task_repo,
        member_repo=mem_repo,
        user_repo=user_repo,
    )

    ws_service = WorkspaceService(
        ws_repo, proj_repo, act_service, authz=authz, member_repo=mem_repo, task_repo=task_repo
    )
    proj_service = ProjectService(proj_repo, ws_repo, act_service, authz=authz)
    mem_service = MemberService(mem_repo, ws_repo, task_repo, act_service, authz=authz)
    analytics_service = AnalyticsService(task_repo, authz=authz)

    ws = ws_service.create_workspace(
        WorkspaceCreate(name="Unit WS", description=""), actor_member_id="m-ts"
    )
    assert ws.description == "Team collaboration workspace."

    proj = proj_service.create_project(
        ProjectCreate(workspace_id=ws.id, name="Unit Proj"), actor_member_id="m-ts"
    )
    assert proj.workspace_id == ws.id
    assert proj.memberships[0].role == "Admin"

    member = mem_service.create_member(
        MemberCreate(name="Maya Lin", email="maya@orbitflow.com", workspace_ids=[ws.id]),
        actor_member_id="m-ts",
    )
    assert member.initials == "ML"

    with pytest.raises(BadRequestError):
        mem_service.create_member(
            MemberCreate(name="Fake User", email="missing@orbitflow.com", workspace_ids=[ws.id]),
            actor_member_id="m-ts",
        )

    with pytest.raises(BadRequestError):
        mem_service.delete_member("m-ts", actor_member_id="m-ts")

    now = datetime.now(timezone.utc)
    task_repo.add(
        SimpleNamespace(
            id="t-1",
            project_id=proj.id,
            title="Overdue",
            status="todo",
            priority="high",
            due_date="2020-01-01",
            assignee_id=member.id,
            created_at=now,
        )
    )
    task_repo.add(
        SimpleNamespace(
            id="t-2",
            project_id=proj.id,
            title="Finished",
            status="done",
            priority="low",
            due_date="2020-01-01",
            assignee_id=member.id,
            created_at=now,
        )
    )

    summary = analytics_service.get_analytics_summary(
        period="month", project_id=proj.id, actor_member_id="m-ts"
    )
    assert summary.total == 2
    assert summary.completed == 1
    assert summary.overdue == 1
    assert summary.completion_rate == 50

    with pytest.raises(ForbiddenError):
        mem_service.delete_member(member.id, actor_member_id="m-ts")
    ws_service.remove_workspace_member(ws.id, member.id, actor_member_id="m-ts")
    assert task_repo.get_by_id("t-1").assignee_id == "m-ts"

    ws_service.delete_workspace(ws.id, actor_member_id="m-ts")
    assert {proj.id} in act_service.deleted_notifications_for


def test_p4_fail_closed_internal_services_reject_missing_actor_or_authz():
    owner = Member(
        id="m-ts",
        name="Owner",
        initials="OW",
        email="owner@orbitflow.com",
        role="Admin",
        palette_index=0,
    )
    ws = SimpleNamespace(
        id="ws-1",
        owner_id="m-ts",
        memberships=[SimpleNamespace(member_id="m-ts", role="Owner")],
    )
    proj = SimpleNamespace(id="p-1", workspace_id="ws-1", name="Core", memberships=[])
    task = SimpleNamespace(id="t-1", project_id="p-1", title="T", assignee_id="m-ts")
    noti = SimpleNamespace(id="n-1", recipient_id="m-ts", project_id="p-1", read=False)

    mem_repo = _FakeMemberRepo({"m-ts": owner})
    ws_repo = _FakeWorkspaceRepo({"ws-1": ws})
    proj_repo = _FakeProjectRepo({"p-1": proj})
    task_repo = _FakeTaskRepo({"t-1": task})
    comment_repo = _FakeCommentRepo()
    noti_repo = SimpleNamespace(
        list_all=lambda **_kw: [noti],
        list_by_recipient_with_total=lambda *_a, **_kw: ([noti], 1),
        get_by_id=lambda _id: noti,
        mark_all_read=lambda: (_ for _ in ()).throw(AssertionError("must fail closed")),
        mark_all_read_for_recipient=lambda _id: (_ for _ in ()).throw(AssertionError("must fail closed")),
        commit=lambda: None,
        refresh=lambda _x: None,
    )
    settings_repo = SimpleNamespace(
        get_by_member_id=lambda _id: (_ for _ in ()).throw(AssertionError("must fail closed")),
        add=lambda _x: None,
        commit=lambda: None,
        refresh=lambda _x: None,
        reset_demo_for_member=lambda _id: (_ for _ in ()).throw(AssertionError("must fail closed")),
    )
    act_repo = SimpleNamespace(list_all_with_total=lambda **_kw: ([], 0))
    act_service = ActivityService(act_repo, mem_repo, noti_repo, authz=None)
    authz = _FakeAuthz(ws_repo=ws_repo, proj_repo=proj_repo, task_repo=task_repo, member_repo=mem_repo)

    for use_authz in (None, authz):
        act_srv = ActivityService(act_repo, mem_repo, noti_repo, authz=use_authz)
        ws_srv = WorkspaceService(ws_repo, proj_repo, act_srv, authz=use_authz, member_repo=mem_repo)
        proj_srv = ProjectService(proj_repo, ws_repo, act_srv, authz=use_authz, member_repo=mem_repo)
        task_srv = TaskService(task_repo, proj_repo, mem_repo, comment_repo, act_srv, authz=use_authz)
        mem_srv = MemberService(mem_repo, ws_repo, task_repo, act_srv, authz=use_authz)
        ana_srv = AnalyticsService(task_repo, authz=use_authz)
        noti_srv = NotificationService(noti_repo, authz=use_authz)
        set_srv = SettingsService(settings_repo, mem_repo, authz=use_authz)

        actor_values = ("m-ts", None, "") if use_authz is None else (None, "")
        for actor in actor_values:
            calls = [
                lambda: act_srv.list_activities(actor_member_id=actor),
                lambda: ws_srv.list_workspaces(actor_member_id=actor),
                lambda: ws_srv.get_workspace("ws-1", actor_member_id=actor),
                lambda: ws_srv.create_workspace(WorkspaceCreate(name="X"), actor_member_id=actor),
                lambda: ws_srv.update_workspace("ws-1", WorkspaceUpdate(name="Y"), actor_member_id=actor),
                lambda: ws_srv.delete_workspace("ws-1", actor_member_id=actor),
                lambda: ws_srv.list_workspace_members("ws-1", actor_member_id=actor),
                lambda: ws_srv.invite_workspace_member(
                    "ws-1", WorkspaceMemberInviteRequest(member_id="m-ts"), actor_member_id=actor
                ),
                lambda: ws_srv.remove_workspace_member("ws-1", "m-ts", actor_member_id=actor),
                lambda: proj_srv.list_projects(actor_member_id=actor),
                lambda: proj_srv.get_project("p-1", actor_member_id=actor),
                lambda: proj_srv.create_project(
                    ProjectCreate(workspace_id="ws-1", name="P"), actor_member_id=actor
                ),
                lambda: proj_srv.delete_project("p-1", actor_member_id=actor),
                lambda: proj_srv.list_project_members("p-1", actor_member_id=actor),
                lambda: proj_srv.invite_project_member(
                    "p-1", ProjectMemberInviteRequest(member_id="m-ts"), actor_member_id=actor
                ),
                lambda: task_srv.list_tasks(actor_member_id=actor),
                lambda: task_srv.get_task("t-1", actor_member_id=actor),
                lambda: task_srv.list_task_comments("t-1", actor_member_id=actor),
                lambda: task_srv.create_task(
                    TaskCreate(project_id="p-1", title="T"), actor_member_id=actor
                ),
                lambda: task_srv.update_task("t-1", TaskUpdate(title="Z"), actor_member_id=actor),
                lambda: task_srv.delete_task("t-1", actor_member_id=actor),
                lambda: task_srv.add_task_comment("t-1", CommentCreate(text="Hi"), actor_member_id=actor),
                lambda: mem_srv.list_members(actor_member_id=actor),
                lambda: mem_srv.get_member("m-ts", actor_member_id=actor),
                lambda: mem_srv.create_member(
                    MemberCreate(name="New", email="new@orbitflow.com"), actor_member_id=actor
                ),
                lambda: mem_srv.update_member("m-ts", MemberUpdate(name="X"), actor_member_id=actor),
                lambda: mem_srv.delete_member("m-ts", actor_member_id=actor),
                lambda: ana_srv.get_analytics_summary(actor_member_id=actor),
                lambda: noti_srv.list_notifications(actor_member_id=actor),
                lambda: noti_srv.mark_notification_read("n-1", actor_member_id=actor),
                lambda: noti_srv.mark_all_notifications_read(actor_member_id=actor),
                lambda: set_srv.get_or_create_settings(actor_member_id=actor),
                lambda: set_srv.update_settings(
                    SettingsUpdate(user_name="X"), actor_member_id=actor
                ),
                lambda: set_srv.reset_demo(actor_member_id=actor),
            ]
            for fn in calls:
                with pytest.raises(ForbiddenError):
                    fn()


def test_fastapi_dependency_override_on_service(client):
    class _StubTaskService:
        def list_tasks(self, **_kwargs):
            return []

    client.app.dependency_overrides[get_task_service] = lambda: _StubTaskService()
    client.app.dependency_overrides[get_current_member_id] = lambda: "m-ts"
    try:
        res = client.get("/api/v1/tasks")
        assert res.status_code == 200
        assert res.json() == []
    finally:
        client.app.dependency_overrides.pop(get_task_service, None)
        client.app.dependency_overrides.pop(get_current_member_id, None)
