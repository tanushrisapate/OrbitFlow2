from datetime import date, datetime, timedelta, timezone
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    Comment,
    Member,
    Notification,
    Project,
    ProjectMember,
    RefreshToken,
    Task,
    User,
    UserSettings,
    Workspace,
    WorkspaceMember,
)

DEFAULT_OWNER_ID = "m-ts"


def make_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def get_initials(name: str) -> str:
    parts = [p for p in str(name or "").strip().split() if p]
    if not parts:
        return "OF"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def offset_iso_date(days_offset: int) -> str:
    return (date.today() + timedelta(days=days_offset)).isoformat()


def _demo_member_specs() -> list[dict]:
    return [
        {
            "id": "m-ts",
            "name": "Tanushri Sapate",
            "initials": "TS",
            "email": "tanushri@orbitflow.com",
            "role": "Admin",
            "palette_index": 0,
        },
        {
            "id": "m-rs",
            "name": "Riya Singh",
            "initials": "RS",
            "email": "riya@orbitflow.com",
            "role": "Member",
            "palette_index": 1,
        },
        {
            "id": "m-aa",
            "name": "Aarav Anand",
            "initials": "AA",
            "email": "aarav@orbitflow.com",
            "role": "Member",
            "palette_index": 2,
        },
        {
            "id": "m-nk",
            "name": "Neha Kulkarni",
            "initials": "NK",
            "email": "neha@orbitflow.com",
            "role": "Admin",
            "palette_index": 3,
        },
        {
            "id": "m-ap",
            "name": "Aditya Patil",
            "initials": "AP",
            "email": "aditya@orbitflow.com",
            "role": "Member",
            "palette_index": 4,
        },
        {
            "id": "m-ps",
            "name": "Priya Sharma",
            "initials": "PS",
            "email": "priya@orbitflow.com",
            "role": "Member",
            "palette_index": 5,
        },
    ]


def _ws_memberships(
    ws_id: str,
    owner_id: str,
    member_ids: list[str],
    members: dict[str, Member],
    *,
    admin_ids: set[str] | None = None,
) -> list[WorkspaceMember]:
    admins = admin_ids or set()
    return [
        WorkspaceMember(
            workspace_id=ws_id,
            member_id=mid,
            role=(
                "Owner"
                if mid == owner_id
                else "Admin"
                if mid in admins
                else "Member"
            ),
        )
        for mid in member_ids
        if mid in members
    ]


def _proj_memberships(
    proj_id: str,
    admin_ids: list[str] | set[str],
    member_ids: list[str],
    members: dict[str, Member],
) -> list[ProjectMember]:
    admins = set(admin_ids)
    ordered_ids = [*[mid for mid in admin_ids if mid in members], *[mid for mid in member_ids if mid not in admins]]
    return [
        ProjectMember(
            id=make_id("pm"),
            project_id=proj_id,
            member_id=mid,
            role="Admin" if mid in admins else "Member",
        )
        for mid in ordered_ids
        if mid in members
    ]


def _seed_owner_demo_slice(
    db: Session, members: dict[str, Member], *, include_global_noti: bool = True
) -> None:
    """Seed workspaces, projects, tasks, comments, activities, notifications, and settings for DEFAULT_OWNER_ID."""
    now = datetime.now(timezone.utc)
    mins_ago = lambda m: now - timedelta(minutes=m)
    hours_ago = lambda h: now - timedelta(hours=h)
    days_ago = lambda d: now - timedelta(days=d)

    owner_workspaces = [
        Workspace(
            id="ws-product",
            owner_id="m-ts",
            name="Product Team",
            description="Core web app design, frontend delivery, and sprint planning.",
            theme_id="product",
            created_at=days_ago(30),
            memberships=_ws_memberships(
                "ws-product",
                "m-ts",
                ["m-ts", "m-rs", "m-aa", "m-nk", "m-ap", "m-ps"],
                members,
                admin_ids={"m-nk"},
            ),
        ),
        Workspace(
            id="ws-ai",
            owner_id="m-ts",
            name="AI Lab",
            description="Smart analytics, automation experiments, and model benchmarks.",
            theme_id="ai",
            created_at=days_ago(24),
            memberships=_ws_memberships(
                "ws-ai", "m-ts", ["m-ts", "m-aa", "m-nk", "m-rs"], members
            ),
        ),
        Workspace(
            id="ws-hackathon",
            owner_id="m-ts",
            name="Hackathon",
            description="Rapid prototypes, pitch decks, and weekend build sprints.",
            theme_id="hackathon",
            created_at=days_ago(18),
            memberships=_ws_memberships(
                "ws-hackathon", "m-ts", ["m-ts", "m-nk", "m-ps", "m-ap"], members
            ),
        ),
        Workspace(
            id="ws-placement",
            owner_id="m-ts",
            name="Placement Prep",
            description="DSA practice, mock interviews, and portfolio reviews.",
            theme_id="placement",
            created_at=days_ago(12),
            memberships=_ws_memberships(
                "ws-placement", "m-ts", ["m-ts", "m-aa", "m-nk", "m-ap"], members
            ),
        ),
        Workspace(
            id="ws-personal",
            owner_id="m-ts",
            name="Personal",
            description="Personal reading list, habit goals, and side projects.",
            theme_id="personal",
            created_at=days_ago(9),
            memberships=_ws_memberships("ws-personal", "m-ts", ["m-ts"], members),
        ),
    ]
    for ws in owner_workspaces:
        if db.get(Workspace, ws.id) is None:
            db.add(ws)
    db.flush()

    projects = [
        Project(
            id="proj-website",
            workspace_id="ws-product",
            name="Website Redesign",
            description="Revamp the marketing website and improve UX across landing and onboarding.",
            due_date=offset_iso_date(14),
            symbol="fa-solid fa-globe",
            variant="green",
            created_at=days_ago(14),
            memberships=_proj_memberships(
                "proj-website", ["m-ts"], ["m-ts", "m-aa", "m-rs", "m-ps", "m-nk"], members
            ),
        ),
        Project(
            id="proj-orbitflow",
            workspace_id="ws-product",
            name="Orbit Flow",
            description="Interactive workspace, task board, and real-time analytics frontend.",
            due_date=offset_iso_date(18),
            symbol="fa-solid fa-diagram-project",
            variant="green",
            created_at=days_ago(11),
            memberships=_proj_memberships(
                "proj-orbitflow", ["m-ts"], ["m-ts", "m-nk", "m-rs", "m-aa"], members
            ),
        ),
        Project(
            id="proj-mobile",
            workspace_id="ws-product",
            name="Mobile App MVP",
            description="Build the first MVP for the mobile application with offline task sync.",
            due_date=offset_iso_date(24),
            symbol="fa-solid fa-mobile-screen-button",
            variant="yellow",
            created_at=days_ago(10),
            memberships=_proj_memberships(
                "proj-mobile", ["m-nk"], ["m-nk", "m-ts", "m-ps", "m-rs", "m-ap"], members
            ),
        ),
        Project(
            id="proj-onboarding",
            workspace_id="ws-product",
            name="Team Onboarding",
            description="Improve onboarding checklists, guides, and starter templates.",
            due_date=offset_iso_date(8),
            symbol="fa-solid fa-rocket",
            variant="green",
            created_at=days_ago(8),
            memberships=_proj_memberships(
                "proj-onboarding", ["m-ts"], ["m-ts", "m-aa", "m-ps", "m-rs"], members
            ),
        ),
        Project(
            id="proj-aidash",
            workspace_id="ws-ai",
            name="AI Dashboard",
            description="Interactive telemetry charts and workload forecasting widgets.",
            due_date=offset_iso_date(20),
            symbol="fa-solid fa-wand-magic-sparkles",
            variant="yellow",
            created_at=days_ago(6),
            memberships=_proj_memberships(
                "proj-aidash", ["m-ts"], ["m-ts", "m-aa", "m-nk"], members
            ),
        ),
        Project(
            id="proj-fitcheck",
            workspace_id="ws-hackathon",
            name="FitCheck",
            description="Weekend hackathon wellness & daily habit tracker prototype.",
            due_date=offset_iso_date(5),
            symbol="fa-solid fa-dumbbell",
            variant="green",
            created_at=days_ago(5),
            memberships=_proj_memberships(
                "proj-fitcheck", ["m-ts"], ["m-ts", "m-ps", "m-ap"], members
            ),
        ),
    ]
    for proj in projects:
        if db.get(Project, proj.id) is None:
            db.add(proj)
    db.flush()

    def _assignee(mid: str) -> str | None:
        return mid if mid in members else DEFAULT_OWNER_ID if DEFAULT_OWNER_ID in members else None

    tasks = [
        Task(
            id="task-1",
            project_id="proj-website",
            title="Design new homepage",
            description="Create responsive hero layout, value propositions, and feature highlight grid.",
            status="todo",
            priority="high",
            due_date=offset_iso_date(6),
            assignee_id=_assignee("m-aa"),
            created_at=days_ago(7),
        ),
        Task(
            id="task-4",
            project_id="proj-website",
            title="Build navbar component",
            description="Implement sticky navigation with mobile drawer and quick Get Started button.",
            status="in_progress",
            priority="high",
            due_date=offset_iso_date(-6),
            assignee_id=_assignee("m-nk"),
            created_at=days_ago(8),
        ),
        Task(
            id="task-6",
            project_id="proj-website",
            title="Update copy and content",
            description="Polish headlines and feature descriptions across the landing experience.",
            status="review",
            priority="medium",
            due_date=offset_iso_date(7),
            assignee_id=_assignee("m-rs"),
            created_at=days_ago(4),
        ),
        Task(
            id="task-10",
            project_id="proj-orbitflow",
            title="Interactive Kanban drag-and-drop",
            description="Allow dragging task cards between columns with live counter updates.",
            status="done",
            priority="high",
            due_date=offset_iso_date(-3),
            assignee_id=_assignee("m-ts"),
            created_at=days_ago(6),
            completed_at=days_ago(0),
        ),
        Task(
            id="task-11",
            project_id="proj-orbitflow",
            title="Task comments & activity log",
            description="Record task moves and new comments straight into the Activity timeline.",
            status="in_progress",
            priority="high",
            due_date=offset_iso_date(2),
            assignee_id=_assignee("m-nk"),
            created_at=days_ago(4),
        ),
        Task(
            id="task-14",
            project_id="proj-mobile",
            title="Offline task queue prototype",
            description="Persist pending updates locally and replay on reconnect.",
            status="in_progress",
            priority="high",
            due_date=offset_iso_date(-5),
            assignee_id=_assignee("m-ap"),
            created_at=days_ago(7),
        ),
    ]
    for task in tasks:
        if db.get(Task, task.id) is None:
            db.add(task)
    db.flush()

    comments = [
        Comment(
            id="c-1",
            task_id="task-1",
            author_id=_assignee("m-ts"),
            text="Make sure the green CTA contrast passes accessibility checks.",
            created_at=hours_ago(18),
        ),
        Comment(
            id="c-2",
            task_id="task-4",
            author_id=_assignee("m-aa"),
            text="Looks good! Please also add the mobile menu.",
            created_at=hours_ago(4),
        ),
    ]
    for comment in comments:
        if db.get(Comment, comment.id) is None:
            db.add(comment)

    activities = [
        Activity(
            id="act-1",
            type="status",
            actor_id=_assignee("m-rs"),
            workspace_id="ws-product",
            project_id="proj-website",
            task_id="task-4",
            message="updated task status to In Progress",
            detail="Build navbar component",
            created_at=mins_ago(42),
        ),
        Activity(
            id="act-2",
            type="comment",
            actor_id=_assignee("m-aa"),
            workspace_id="ws-product",
            project_id="proj-website",
            task_id="task-4",
            message="commented on a task",
            comment_text="Looks good! Please also add the mobile menu.",
            detail="Build navbar component",
            created_at=hours_ago(4),
        ),
        Activity(
            id="act-4",
            type="complete",
            actor_id=_assignee("m-ts"),
            workspace_id="ws-product",
            project_id="proj-orbitflow",
            task_id="task-10",
            message="completed a task",
            detail="Interactive Kanban drag-and-drop",
            created_at=hours_ago(9),
        ),
    ]
    for act in activities:
        if db.get(Activity, act.id) is None:
            db.add(act)

    notifications = [
        Notification(
            id="n-1",
            recipient_id=DEFAULT_OWNER_ID,
            title='Aarav Anand commented on "Build navbar component"',
            time="4h ago",
            read=False,
            target_tab="tasks",
            project_id="proj-website",
            created_at=hours_ago(4),
        ),
    ]
    if include_global_noti:
        notifications.append(
            Notification(
                id="n-2",
                recipient_id=DEFAULT_OWNER_ID,
                title="2 tasks are past their due date",
                time="Today",
                read=False,
                target_tab="tasks",
                project_id="all",
                created_at=hours_ago(2),
            )
        )
    for noti in notifications:
        if db.get(Notification, noti.id) is None:
            db.add(noti)

    existing_settings = db.scalar(
        select(UserSettings).where(UserSettings.member_id == DEFAULT_OWNER_ID)
    )
    if existing_settings is None:
        db.add(
            UserSettings(
                member_id=DEFAULT_OWNER_ID,
                user_name="Tanushri Sapate",
                user_email="tanushri@orbitflow.com",
                user_role="Member",
                default_view="kanban",
                show_toasts=True,
                compact_cards=False,
            )
        )


def seed_demo_data(db: Session) -> None:
    """Seed initial demo records when the database has no members yet."""
    existing_member = db.scalar(select(Member.id).limit(1))
    if existing_member is not None:
        return

    members = {spec["id"]: Member(**spec) for spec in _demo_member_specs()}
    db.add_all(members.values())
    db.flush()

    days_ago = lambda d: datetime.now(timezone.utc) - timedelta(days=d)
    research_ws = Workspace(
        id="ws-research",
        owner_id="m-rs",
        name="Research",
        description="User interviews, usability studies, and workflow findings.",
        theme_id="research",
        created_at=days_ago(15),
        memberships=_ws_memberships("ws-research", "m-rs", ["m-rs", "m-aa", "m-ps"], members),
    )
    db.add(research_ws)
    db.flush()

    _seed_owner_demo_slice(db, members, include_global_noti=True)
    db.commit()


def reset_member_demo_data(db: Session, actor_member_id: str) -> None:
    """Reset only the calling owner's workspaces, activities, and settings without affecting other users."""
    owned_workspaces = list(
        db.scalars(select(Workspace).where(Workspace.owner_id == actor_member_id))
    )
    owned_ws_ids = [ws.id for ws in owned_workspaces]
    owned_proj_ids = (
        list(db.scalars(select(Project.id).where(Project.workspace_id.in_(owned_ws_ids))))
        if owned_ws_ids
        else []
    )

    if owned_proj_ids:
        db.execute(delete(Notification).where(Notification.project_id.in_(owned_proj_ids)))
        db.execute(delete(Activity).where(Activity.project_id.in_(owned_proj_ids)))

    db.execute(
        delete(Activity).where(
            Activity.project_id.is_(None),
            Activity.actor_id == actor_member_id,
        )
    )

    for ws in owned_workspaces:
        db.delete(ws)
    db.flush()

    db.execute(delete(UserSettings).where(UserSettings.member_id == actor_member_id))
    db.execute(delete(Notification).where(Notification.recipient_id == actor_member_id))
    db.flush()

    if actor_member_id == DEFAULT_OWNER_ID:
        members: dict[str, Member] = {}
        for spec in _demo_member_specs():
            existing = db.get(Member, spec["id"])
            if existing is None:
                email_taken = db.scalar(
                    select(Member.id).where(Member.email == spec["email"])
                )
                if email_taken is None:
                    existing = Member(**spec)
                    db.add(existing)
            elif spec["id"] == DEFAULT_OWNER_ID:
                email_taken = db.scalar(
                    select(Member.id).where(
                        Member.email == spec["email"], Member.id != DEFAULT_OWNER_ID
                    )
                )
                existing.name = spec["name"]
                existing.initials = spec["initials"]
                if email_taken is None:
                    existing.email = spec["email"]
                    user = db.scalar(select(User).where(User.member_id == DEFAULT_OWNER_ID))
                    if user is not None:
                        user.full_name = spec["name"]
                        user.email = spec["email"]
            if existing is not None:
                members[spec["id"]] = existing
        db.flush()
        _seed_owner_demo_slice(db, members, include_global_noti=False)

    db.commit()


def reset_demo_data(db: Session) -> None:
    """Clear all persisted tables and restore the default demo seed state."""
    db.execute(delete(RefreshToken))
    db.execute(delete(User))
    db.execute(delete(Comment))
    db.execute(delete(Task))
    db.execute(delete(ProjectMember))
    db.execute(delete(Project))
    db.execute(delete(WorkspaceMember))
    db.execute(delete(Workspace))
    db.execute(delete(Activity))
    db.execute(delete(Notification))
    db.execute(delete(UserSettings))
    db.execute(delete(Member))
    db.commit()
    seed_demo_data(db)
