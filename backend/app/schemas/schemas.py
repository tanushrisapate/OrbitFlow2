import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

ThemeId = Literal["product", "ai", "hackathon", "research", "placement", "personal"]
ProjectVariant = Literal["green", "yellow"]
TaskStatus = Literal["todo", "in_progress", "review", "done"]
TaskPriority = Literal["high", "medium", "low"]
MemberRole = Literal["Admin", "Member"]
WorkspaceRole = Literal["Owner", "Admin", "Member"]
WorkspaceMemberAssignRole = Literal["Admin", "Member"]
ProjectRole = Literal["Admin", "Member", "Owner", "Viewer"]
ProjectMemberAssignRole = Literal["Admin", "Member"]
DefaultView = Literal["kanban", "list"]

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PASSWORD_MIN_LENGTH = 8
PASSWORD_UPPER_RE = re.compile(r"[A-Z]")
PASSWORD_LOWER_RE = re.compile(r"[a-z]")
PASSWORD_DIGIT_RE = re.compile(r"[0-9]")
PASSWORD_SPECIAL_RE = re.compile(r"[^A-Za-z0-9\s]")


class CamelModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        alias_generator=to_camel,
    )


def _strip_required(value: str, field_label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_label} cannot be blank.")
    return cleaned


def _validate_strong_password(value: str) -> str:
    if not value.strip():
        raise ValueError("Password cannot be blank.")
    missing: list[str] = []
    if len(value) < PASSWORD_MIN_LENGTH:
        missing.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    if not PASSWORD_UPPER_RE.search(value):
        missing.append("one uppercase letter (A-Z)")
    if not PASSWORD_LOWER_RE.search(value):
        missing.append("one lowercase letter (a-z)")
    if not PASSWORD_DIGIT_RE.search(value):
        missing.append("one number (0-9)")
    if not PASSWORD_SPECIAL_RE.search(value):
        missing.append("one special character (e.g. @, #, $, !, %)")
    if missing:
        raise ValueError(f"Password must include {', '.join(missing)}.")
    return value


def _validate_due_date(value: str | None) -> str | None:
    if value is None or value == "":
        return value
    if not ISO_DATE_RE.match(value):
        raise ValueError("dueDate must be in YYYY-MM-DD format.")
    datetime.strptime(value, "%Y-%m-%d")
    return value


# --- Health ---
class HealthResponse(CamelModel):
    status: str = "ok"


# --- Workspaces ---
class WorkspaceBase(CamelModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="Team collaboration workspace.", max_length=2000)
    theme_id: ThemeId = "product"
    member_ids: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _strip_required(v, "Workspace name")


class WorkspaceCreate(WorkspaceBase):
    description: str = Field(default="", max_length=2000)


class WorkspaceUpdate(CamelModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    theme_id: ThemeId | None = None
    member_ids: list[str] | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        return _strip_required(v, "Workspace name") if v is not None else None


class WorkspaceResponse(CamelModel):
    id: str
    name: str
    description: str
    theme_id: ThemeId = "product"
    member_ids: list[str] = Field(default_factory=list)
    owner_id: str | None = None
    created_at: datetime


WorkspaceOut = WorkspaceResponse


class WorkspaceMemberLookupRequest(CamelModel):
    model_config = ConfigDict(
        extra="forbid",
        from_attributes=True,
        populate_by_name=True,
        alias_generator=to_camel,
    )

    email: EmailStr


class WorkspaceMemberLookupResponse(CamelModel):
    found: bool
    email: str
    member_id: str | None = None
    name: str | None = None
    initials: str | None = None
    palette_index: int = 0
    already_member: bool = False
    verified: bool = True
    message: str


class WorkspaceMemberInviteRequest(CamelModel):
    model_config = ConfigDict(
        extra="forbid",
        from_attributes=True,
        populate_by_name=True,
        alias_generator=to_camel,
    )

    email: EmailStr | None = None
    member_id: str | None = Field(default=None, min_length=1, max_length=64)
    role: WorkspaceMemberAssignRole = "Member"

    @model_validator(mode="after")
    def validate_target_identifier(self) -> "WorkspaceMemberInviteRequest":
        if self.email is None and not self.member_id:
            raise ValueError("Provide an email address or memberId to add a workspace member.")
        return self


WorkspaceMemberAddRequest = WorkspaceMemberInviteRequest


class WorkspaceMemberRoleUpdate(CamelModel):
    role: WorkspaceMemberAssignRole


class WorkspaceMemberResponse(CamelModel):
    workspace_id: str
    member_id: str
    role: WorkspaceRole
    name: str
    initials: str
    email: str
    palette_index: int
    joined_at: datetime | None = None


# --- Projects ---
class ProjectCreate(CamelModel):
    workspace_id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    due_date: str | None = None
    symbol: str = Field(default="fa-solid fa-folder-open", min_length=1, max_length=80)
    variant: ProjectVariant = "green"
    member_ids: list[str] = Field(default_factory=list, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _strip_required(v, "Project name")

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: str | None) -> str | None:
        return _validate_due_date(v)


class ProjectUpdate(CamelModel):
    workspace_id: str | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    due_date: str | None = None
    symbol: str | None = Field(default=None, min_length=1, max_length=80)
    variant: ProjectVariant | None = None
    member_ids: list[str] | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        return _strip_required(v, "Project name") if v is not None else None

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: str | None) -> str | None:
        return _validate_due_date(v)


class ProjectResponse(CamelModel):
    id: str
    workspace_id: str
    name: str
    description: str
    due_date: str
    symbol: str
    variant: ProjectVariant
    member_ids: list[str]
    created_at: datetime


ProjectOut = ProjectResponse


class ProjectMemberInviteRequest(CamelModel):
    member_id: str = Field(..., min_length=1, max_length=64)
    role: ProjectMemberAssignRole = "Member"


class ProjectMemberRoleUpdate(CamelModel):
    role: ProjectMemberAssignRole


class ProjectMemberResponse(CamelModel):
    id: str
    project_id: str
    member_id: str
    role: ProjectRole
    name: str
    initials: str
    email: str
    palette_index: int
    joined_at: datetime | None = None


# --- Comments & Tasks ---
class CommentCreate(CamelModel):
    text: str = Field(..., min_length=1, max_length=4000)
    author_id: str | None = Field(default=None, max_length=64)

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        return _strip_required(v, "Comment text")


class CommentOut(CamelModel):
    id: str
    author_id: str | None
    text: str
    created_at: datetime


class TaskCreate(CamelModel):
    project_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=240)
    description: str = Field(default="", max_length=4000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    due_date: str | None = None
    assignee_id: str | None = Field(default=None, max_length=64)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _strip_required(v, "Task title")

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: str | None) -> str | None:
        return _validate_due_date(v)


class TaskUpdate(CamelModel):
    project_id: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: str | None = None
    assignee_id: str | None = Field(default=None, max_length=64)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str | None) -> str | None:
        return _strip_required(v, "Task title") if v is not None else None

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: str | None) -> str | None:
        return _validate_due_date(v)


class TaskResponse(CamelModel):
    id: str
    project_id: str
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_date: str
    assignee_id: str | None
    created_at: datetime
    completed_at: datetime | None
    comments: list[CommentOut] = Field(default_factory=list)


TaskOut = TaskResponse


# --- Members ---
class MemberCreate(CamelModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    role: MemberRole = "Member"
    workspace_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _strip_required(v, "Member name")


class MemberUpdate(CamelModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr | None = None
    role: MemberRole | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        return _strip_required(v, "Member name") if v is not None else None


class MemberOut(CamelModel):
    id: str
    name: str
    initials: str
    email: str
    role: MemberRole
    palette_index: int


# --- Activities ---
class ActivityOut(CamelModel):
    id: str
    type: str
    actor_id: str | None
    workspace_id: str | None = None
    project_id: str | None
    task_id: str | None
    message: str
    comment_text: str | None = None
    detail: str | None = None
    created_at: datetime


# --- Dashboard ---
DashboardTaskFilter = Literal["all", "today", "upcoming", "overdue"]


class DashboardSummaryOut(CamelModel):
    my_tasks: int
    due_today: int
    overdue: int
    upcoming: int
    accessible_projects_count: int
    accessible_workspaces_count: int
    reference_date: str


class DashboardTaskOut(CamelModel):
    id: str
    title: str
    status: TaskStatus
    priority: TaskPriority
    due_date: str
    project_id: str
    project_name: str
    workspace_id: str
    workspace_name: str
    is_overdue: bool
    created_at: datetime
    completed_at: datetime | None = None


class DashboardProjectOut(CamelModel):
    id: str
    name: str
    description: str
    symbol: str
    variant: str
    workspace_id: str
    workspace_name: str
    total_tasks: int
    completed_tasks: int
    my_tasks_count: int
    completion_percentage: int
    next_deadline: str | None = None


class DashboardActivityOut(CamelModel):
    id: str
    type: str
    actor_id: str | None
    actor_name: str
    actor_initials: str
    workspace_id: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    task_id: str | None = None
    message: str
    detail: str | None = None
    created_at: datetime


# --- Analytics ---
class TrendPoint(CamelModel):
    label: str
    value: int


class AnalyticsSummaryOut(CamelModel):
    total: int
    completed: int
    in_progress: int
    review: int = 0
    todo: int
    pending: int
    overdue: int
    completion_rate: int
    tasks_completed: int = 0
    missing_completed_at_count: int = 0
    avg_completion_hours: float | None = None
    avg_completion_sample_size: int = 0
    tasks_with_due_date: int = 0
    overdue_rate: int = 0
    period: str = "month"
    start_date: str = ""
    end_date: str = ""
    overdue_scope_mode: Literal["current_state"] = "current_state"
    trend: list[TrendPoint]


class CompletionTrendOut(CamelModel):
    grouping: Literal["daily", "weekly", "monthly"]
    start_date: str
    end_date: str
    total_completed: int
    missing_completed_at_count: int = 0
    scope_mode: Literal["activity_in_period"] = "activity_in_period"
    points: list[TrendPoint]


class StatusDistributionItem(CamelModel):
    status: TaskStatus
    label: str
    count: int
    percentage: int


class TaskDistributionOut(CamelModel):
    total: int
    scope_mode: Literal["period_scope"] = "period_scope"
    statuses: list[StatusDistributionItem]


class ProjectPerformanceItem(CamelModel):
    project_id: str
    project_name: str
    workspace_name: str
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    overdue_tasks: int
    completion_percentage: int


class ProjectPerformanceOut(CamelModel):
    sort_by: str
    scope_mode: Literal["period_scope"] = "period_scope"
    items: list[ProjectPerformanceItem]


class MemberWorkloadItem(CamelModel):
    member_id: str
    name: str
    initials: str
    palette_index: int
    assigned_tasks: int
    completed_tasks: int
    pending_tasks: int
    overdue_tasks: int
    completion_percentage: int


class MemberWorkloadOut(CamelModel):
    scope_mode: Literal["period_scope"] = "period_scope"
    items: list[MemberWorkloadItem]


class OverdueBucketOut(CamelModel):
    bucket: str
    label: str
    count: int


class OverdueProjectItem(CamelModel):
    project_id: str
    project_name: str
    days_1_to_3: int
    days_4_to_7: int
    days_over_7: int
    total_overdue: int


class OverdueAnalysisOut(CamelModel):
    total_overdue: int
    scope_mode: Literal["current_state"] = "current_state"
    by_duration: list[OverdueBucketOut]
    by_project: list[OverdueProjectItem]


# --- Notifications ---
class NotificationOut(CamelModel):
    id: str
    title: str
    time: str
    read: bool
    target_tab: str | None
    project_id: str | None


# --- Settings ---
class SettingsOut(CamelModel):
    user_name: str
    user_email: str
    user_role: str
    default_view: DefaultView
    show_toasts: bool
    compact_cards: bool


class SettingsUpdate(CamelModel):
    user_name: str | None = Field(default=None, min_length=1, max_length=120)
    user_email: EmailStr | None = None
    user_role: str | None = Field(default=None, min_length=1, max_length=120)
    default_view: DefaultView | None = None
    show_toasts: bool | None = None
    compact_cards: bool | None = None

    @field_validator("user_name")
    @classmethod
    def validate_user_name(cls, v: str | None) -> str | None:
        return _strip_required(v, "Display name") if v is not None else None

    @field_validator("user_role")
    @classmethod
    def validate_user_role(cls, v: str | None) -> str | None:
        return _strip_required(v, "Title / Role") if v is not None else None


# --- Authentication ---
class RegisterRequest(CamelModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return _strip_required(v, "Full name")

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_strong_password(v)


class LoginRequest(CamelModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class GoogleLoginRequest(CamelModel):
    id_token: str = Field(..., min_length=1, max_length=8192)

    @field_validator("id_token")
    @classmethod
    def validate_id_token(cls, v: str) -> str:
        return _strip_required(v, "Google ID token")


class UserResponse(CamelModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    is_verified: bool = True
    verified_at: datetime | None = None
    member_id: str | None
    created_at: datetime
    updated_at: datetime


class RegisterResponse(CamelModel):
    detail: str
    email: str
    verification_required: bool = False
    user: UserResponse


class RegisterSessionResponse(RegisterResponse):
    verification_required: bool = False
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ForgotPasswordRequest(CamelModel):
    email: EmailStr


class ResetPasswordRequest(CamelModel):
    token: str = Field(..., min_length=1, max_length=512)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("token")
    @classmethod
    def validate_token(cls, v: str) -> str:
        return _strip_required(v, "Reset token")

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Password cannot be blank.")
        return v


class AuthResponse(CamelModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class MessageResponse(CamelModel):
    detail: str
