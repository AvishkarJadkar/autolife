import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import APIModel

Mode = Literal["auto", "ask", "off"]


class ToolPermissionOut(BaseModel):
    name: str
    label: str
    description: str
    group: str
    risk: Literal["read", "reversible", "consequential"]
    modes: list[Mode]  # the modes this tool may be set to
    mode: Mode  # what applies now
    default_mode: Mode
    custom: bool  # the user changed it from the default
    pending_approvals: int  # waiting approvals for this tool (withdrawn if it's turned off)


class PermissionsOut(BaseModel):
    autonomy: Literal["ask", "auto_reversible"]
    groups: list[str]
    tools: list[ToolPermissionOut]


class ToolPermissionIn(BaseModel):
    mode: Mode


class PermissionChangeOut(BaseModel):
    tool: ToolPermissionOut
    withdrawn: int  # pending approvals withdrawn because the tool was turned off


ActivityCategory = Literal[
    "tasks",
    "reminders",
    "calendar",
    "journal",
    "goals",
    "memory",
    "email",
    "approvals",
    "automations",
    "assistant",
    "security",
    "settings",
]


class ActivityItem(APIModel):
    id: uuid.UUID
    actor: str
    action: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    data: dict
    ip_address: str | None
    created_at: datetime


class ActivityPage(BaseModel):
    items: list[ActivityItem]
    next_cursor: str | None  # pass as `cursor` for the next (older) page
