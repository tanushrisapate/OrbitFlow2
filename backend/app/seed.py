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
    RefreshToken,
    Task,
    User,
    UserSettings,
    Workspace,
    WorkspaceMember,
    project_members,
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


def seed_demo_data(db: Session) -> None:
    """Seed initial demo records when the database has no members yet."""
    existing_member = db.scalar(select(Member.id).limit(1))
    if existing_member is not None:
        return

    now = datetime.now(timezone.utc)
    mins_ago = lambda m: now - timedelta(minutes=m)
    hours_ago = lambda h: now - timedelta(hours=h)
    days_ago = lambda d: now - timedelta(days=d)

    members = {
        "m-ts": Member(
            id="m-ts",
            name="Tanushri Sapate",
            initials="TS",
            email="tanushri@orbitflow.com",
            role="Admin",
            palette_index=0,
        ),
        "m-rs": Member(
            id="m-rs",
            name="Riya Singh",
            initials="RS",
            email="riya@orbitflow.com",
            role="Member",
            palette_index=1,
        ),
        "m-aa": Member(
            id="m-aa",
            name="Aarav Anand",
            initials="AA",
            email="aarav@orbitflow.com",
            role="Member",
            palette_index=2,
        ),
        "m-nk": Member(
            id="m-nk",
            name="Neha Kulkarni",
            initials="NK",
            email="neha@orbitflow.com",
            role="Admin",
            palette_index=3,
        ),
        "m-ap": Member(
            id="m-ap",
            name="Aditya Patil",
            initials="AP",
            email="aditya@orbitflow.com",
            role="Member",
            palette_index=4,
        ),
        "m-ps": Member(
            id="m-ps",
            name="Priya Sharma",
            initials="PS",
            email="priya@orbitflow.com",
            role="Member",
            palette_index=5,
        ),
    }
    db.add_all(members.values())
    db.flush()

    def _ws_memberships(ws_id: str, owner_id: str, member_ids: list[str]) -> list[WorkspaceMember]:
        return [
            WorkspaceMember(
                workspace_id=ws_id,
                member_id=mid,
                role=(
                    "Owner"
                    if mid == owner_id
                    else "Admin"
                    if members[mid].role == "Admin"
                    else "Member"
                ),
            )
            for mid in member_ids
        ]

    workspaces = [
        Workspace(
            id="ws-product",
            owner_id="m-ts",
            name="Product Team",
            description="Core web app design, frontend delivery, and sprint planning.",
            theme_id="product",
            created_at=days_ago(30),
            memberships=_ws_memberships(
                "ws-product", "m-ts", ["m-ts", "m-rs", "m-aa", "m-nk", "m-ap", "m-ps"]
            ),
        ),
        Workspace(
            id="ws-ai",
            owner_id="m-ts",
            name="AI Lab",
            description="Smart analytics, automation experiments, and model benchmarks.",
            theme_id="ai",
            created_at=days_ago(24),
            memberships=_ws_memberships("ws-ai", "m-ts", ["m-ts", "m-aa", "m-nk", "m-rs"]),
        ),
        Workspace(
            id="ws-hackathon",
            owner_id="m-ts",
            name="Hackathon",
            description="Rapid prototypes, pitch decks, and weekend build sprints.",
            theme_id="hackathon",
            created_at=days_ago(18),
            memberships=_ws_memberships("ws-hackathon", "m-ts", ["m-ts", "m-nk", "m-ps", "m-ap"]),
        ),
        Workspace(
            id="ws-research",
            owner_id="m-rs",
            name="Research",
            description="User interviews, usability studies, and workflow findings.",
            theme_id="research",
            created_at=days_ago(15),
            memberships=_ws_memberships("ws-research", "m-rs", ["m-rs", "m-aa", "m-ps"]),
        ),
        Workspace(
            id="ws-placement",
            owner_id="m-ts",
            name="Placement Prep",
            description="DSA practice, mock interviews, and portfolio reviews.",
            theme_id="placement",
            created_at=days_ago(12),
            memberships=_ws_memberships("ws-placement", "m-ts", ["m-ts", "m-aa", "m-nk", "m-ap"]),
        ),
        Workspace(
            id="ws-personal",
            owner_id="m-ts",
            name="Personal",
            description="Personal reading list, habit goals, and side projects.",
            theme_id="personal",
            created_at=days_ago(9),
            memberships=_ws_memberships("ws-personal", "m-ts", ["m-ts"]),
        ),
    ]
    db.add_all(workspaces)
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
            members=[members[k] for k in ["m-aa", "m-rs", "m-ps", "m-nk"]],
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
            members=[members[k] for k in ["m-ts", "m-nk", "m-rs"]],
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
            members=[members[k] for k in ["m-ps", "m-rs", "m-ap"]],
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
            members=[members[k] for k in ["m-aa", "m-ps", "m-rs"]],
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
            members=[members[k] for k in ["m-ts", "m-aa", "m-nk"]],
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
            members=[members[k] for k in ["m-ts", "m-ps", "m-ap"]],
        ),
    ]
    db.add_all(projects)

    tasks = [
        Task(
            id="task-1",
            project_id="proj-website",
            title="Design new homepage",
            description="Create responsive hero layout, value propositions, and feature highlight grid.",
            status="todo",
            priority="high",
            due_date=offset_iso_date(6),
            assignee_id="m-aa",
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
            assignee_id="m-nk",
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
            assignee_id="m-rs",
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
            assignee_id="m-ts",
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
            assignee_id="m-nk",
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
            assignee_id="m-ap",
            created_at=days_ago(7),
        ),
    ]
    db.add_all(tasks)

    comments = [
        Comment(
            id="c-1",
            task_id="task-1",
            author_id="m-ts",
            text="Make sure the green CTA contrast passes accessibility checks.",
            created_at=hours_ago(18),
        ),
        Comment(
            id="c-2",
            task_id="task-4",
            author_id="m-aa",
            text="Looks good! Please also add the mobile menu.",
            created_at=hours_ago(4),
        ),
    ]
    db.add_all(comments)

    activities = [
        Activity(
            id="act-1",
            type="status",
            actor_id="m-rs",
            project_id="proj-website",
            task_id="task-4",
            message="updated task status to In Progress",
            detail="Build navbar component",
            created_at=mins_ago(42),
        ),
        Activity(
            id="act-2",
            type="comment",
            actor_id="m-aa",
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
            actor_id="m-ts",
            project_id="proj-orbitflow",
            task_id="task-10",
            message="completed a task",
            detail="Interactive Kanban drag-and-drop",
            created_at=hours_ago(9),
        ),
    ]
    db.add_all(activities)

    notifications = [
        Notification(
            id="n-1",
            title='Aarav Anand commented on "Build navbar component"',
            time="4h ago",
            read=False,
            target_tab="tasks",
            project_id="proj-website",
            created_at=hours_ago(4),
        ),
        Notification(
            id="n-2",
            title="2 tasks are past their due date",
            time="Today",
            read=False,
            target_tab="tasks",
            project_id="all",
            created_at=hours_ago(2),
        ),
    ]
    db.add_all(notifications)

    db.add(
        UserSettings(
            id=1,
            user_name="Tanushri Sapate",
            user_email="tanushri@orbitflow.com",
            user_role="Workspace Owner",
            default_view="kanban",
            show_toasts=True,
            compact_cards=False,
        )
    )
    db.commit()


def reset_demo_data(db: Session) -> None:
    """Clear all persisted tables and restore the default demo seed state."""
    db.execute(delete(RefreshToken))
    db.execute(delete(User))
    db.execute(delete(Comment))
    db.execute(delete(Task))
    db.execute(delete(project_members))
    db.execute(delete(Project))
    db.execute(delete(WorkspaceMember))
    db.execute(delete(Workspace))
    db.execute(delete(Activity))
    db.execute(delete(Notification))
    db.execute(delete(UserSettings))
    db.execute(delete(Member))
    db.commit()
    seed_demo_data(db)
