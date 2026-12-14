import uuid
from datetime import datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, model_validator

from app.schemas.common import APIModel, validate_timezone

Lifestyle = Literal[
    "student", "professional", "founder", "freelancer", "executive", "personal", "other"
]
FocusArea = Literal[
    "work",
    "study",
    "health",
    "fitness",
    "finance",
    "relationships",
    "learning",
    "creativity",
    "mindfulness",
    "career",
    "family",
    "side_projects",
]


class ProfileOut(APIModel):
    display_name: str
    timezone: str
    locale: str
    lifestyle: str | None
    focus_areas: list[str]
    work_start: time | None
    work_end: time | None


class PreferencesOut(APIModel):
    theme: str
    week_starts_on: int
    time_format: str
    notify_in_app: bool
    notify_browser: bool
    notify_email: bool
    daily_briefing: bool
    ai_autonomy: str
    conversation_retention_days: int


class UserOut(APIModel):
    id: uuid.UUID
    email: str
    created_at: datetime
    onboarding_completed_at: datetime | None
    has_password: bool
    # The address was confirmed through a verification link (needed for email notifications).
    email_verified: bool
    # This server can send email (SMTP configured).
    email_delivery_available: bool
    profile: ProfileOut
    preferences: PreferencesOut


class ProfileUpdate(BaseModel):
    display_name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    timezone: Annotated[str, AfterValidator(validate_timezone)] | None = None
    locale: Annotated[str, Field(min_length=2, max_length=16)] | None = None
    lifestyle: Lifestyle | None = None
    focus_areas: Annotated[list[FocusArea], Field(max_length=12)] | None = None
    work_start: time | None = None
    work_end: time | None = None

    @model_validator(mode="after")
    def _hours(self) -> "ProfileUpdate":
        if self.work_start and self.work_end and self.work_start >= self.work_end:
            raise ValueError("Working hours must end after they start")
        return self


class PreferencesUpdate(BaseModel):
    theme: Literal["system", "light", "dark"] | None = None
    week_starts_on: Annotated[int, Field(ge=0, le=6)] | None = None
    time_format: Literal["12h", "24h"] | None = None
    notify_in_app: bool | None = None
    notify_browser: bool | None = None
    notify_email: bool | None = None
    daily_briefing: bool | None = None
    ai_autonomy: Literal["ask", "auto_reversible"] | None = None
    conversation_retention_days: Literal[0, 7, 30, 90, 365] | None = None


class SessionOut(APIModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    ip_address: str | None
    user_agent: str | None
    current: bool = False


class ActivityOut(APIModel):
    id: uuid.UUID
    actor: str
    action: str
    entity_type: str | None
    data: dict
    ip_address: str | None
    created_at: datetime
