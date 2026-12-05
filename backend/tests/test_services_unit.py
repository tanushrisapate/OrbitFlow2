from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.core.dependencies import get_current_member_id, get_task_service
from app.core.exceptions import BadRequestError, NotFoundError
from app.models import Member
from app.schemas import MemberCreate, ProjectCreate, TaskCreate, TaskUpdate, WorkspaceCreate
from app.services import (
    AnalyticsService,
    MemberService,
    ProjectService,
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

    def reassign_assignee(self, from_member_id, to_member_id):
        for task in self.items.values():
            if task.assignee_id == from_member_id:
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

    def list_ids_by_workspace(self, workspace_id):
        return {p.id for p in self.items.values() if p.workspace_id == workspace_id}


class _FakeWorkspaceRepo(_InMemoryRepo):
    def list_all(self, *, q=None, sort_by="recent", sort_order="desc", member_id=None):
        return list(self.items.values())

    def get_by_id(self, workspace_id, *, with_members=False):
        return self.items.get(workspace_id)

    def list_by_ids(self, workspace_ids, *, with_members=False):
        return [self.items[wid] for wid in workspace_ids if wid in self.items]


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

    def resolve_members(self, member_ids, fallback_default=False):
        if member_ids:
            found = self.member_repo.list_by_ids(member_ids)
            if len(found) != len(set(member_ids)):
                raise NotFoundError("One or more members not found.")
            return found
        if fallback_default:
            owner = self.member_repo.get_by_id("m-ts") or self.member_repo.get_first()
            return [owner] if owner else []
        return []

    def delete_project_notifications(self, project_ids):
        self.deleted_notifications_for.append(project_ids)


def test_task_service_unit_lifecycle_with_injected_fakes():
    owner = SimpleNamespace(id="m-ts", name="Owner", email="owner@orbitflow.com", role="Admin")
    proj = SimpleNamespace(id="p-1", workspace_id="ws-1", name="Core", tasks=[])
    task_repo = _FakeTaskRepo()
    proj_repo = _FakeProjectRepo({"p-1": proj})
    mem_repo = _FakeMemberRepo({"m-ts": owner})
    comment_repo = _FakeCommentRepo()
    act_service = _FakeActivityService(mem_repo)

    service = TaskService(task_repo, proj_repo, mem_repo, comment_repo, act_service)

    created = service.create_task(
        TaskCreate(project_id="p-1", title="Unit Task", priority="high")
    )
    assert created.completed_at is None
    assert task_repo.committed == 1
    assert act_service.events[-1]["activity_type"] == "create"

    updated = service.update_task(created.id, TaskUpdate(status="done"))
    assert updated.completed_at is not None
    assert act_service.events[-1]["activity_type"] == "complete"

    with pytest.raises(NotFoundError):
        service.create_task(TaskCreate(project_id="missing", title="Fail"))


def test_workspace_project_member_and_analytics_services_unit():
    owner = Member(
        id="m-ts",
        name="Owner",
        initials="OW",
        email="owner@orbitflow.com",
        role="Admin",
        palette_index=0,
    )
    mem_repo = _FakeMemberRepo({"m-ts": owner})
    ws_repo = _FakeWorkspaceRepo()
    proj_repo = _FakeProjectRepo()
    task_repo = _FakeTaskRepo()
    act_service = _FakeActivityService(mem_repo)

    ws_service = WorkspaceService(ws_repo, proj_repo, act_service)
    proj_service = ProjectService(proj_repo, ws_repo, act_service)
    mem_service = MemberService(mem_repo, ws_repo, task_repo, act_service)
    analytics_service = AnalyticsService(task_repo)

    ws = ws_service.create_workspace(WorkspaceCreate(name="Unit WS", description=""))
    assert ws.description == "Team collaboration workspace."

    proj = proj_service.create_project(ProjectCreate(workspace_id=ws.id, name="Unit Proj"))
    assert proj.workspace_id == ws.id

    member = mem_service.create_member(
        MemberCreate(name="Maya Lin", email="maya@orbitflow.com", workspace_ids=[ws.id])
    )
    assert member.initials == "ML"

    with pytest.raises(BadRequestError):
        mem_service.delete_member("m-ts")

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

    summary = analytics_service.get_analytics_summary(period="month", project_id=proj.id)
    assert summary.total == 2
    assert summary.completed == 1
    assert summary.overdue == 1
    assert summary.completion_rate == 50

    mem_service.delete_member(member.id)
    assert task_repo.get_by_id("t-1").assignee_id == "m-ts"

    ws_service.delete_workspace(ws.id)
    assert {proj.id} in act_service.deleted_notifications_for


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
