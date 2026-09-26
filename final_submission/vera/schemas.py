"""Pydantic models for the public challenge contract."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ContextScope(str, Enum):
    category = "category"
    merchant = "merchant"
    customer = "customer"
    trigger = "trigger"


class ContextRequest(APIModel):
    scope: ContextScope
    context_id: str = Field(min_length=1, max_length=512, pattern=r"^\S+$")
    version: int = Field(ge=1)
    payload: dict[str, Any]
    delivered_at: datetime


class ContextAcknowledgement(APIModel):
    accepted: bool
    ack_id: str | None = None
    stored_at: str | None = None
    reason: str | None = None
    current_version: int | None = None


class Action(APIModel):
    conversation_id: str
    merchant_id: str
    customer_id: str | None = None
    send_as: Literal["vera", "merchant_on_behalf"]
    trigger_id: str
    template_name: str | None = None
    template_params: list[str] | None = None
    body: str
    cta: str
    suppression_key: str
    rationale: str


class TickRequest(APIModel):
    now: datetime
    available_triggers: list[
        Annotated[str, Field(min_length=1, max_length=512)]
    ] = Field(default_factory=list, max_length=1000)


class TickResponse(APIModel):
    actions: list[Action] = Field(default_factory=list)


class ReplyRequest(APIModel):
    conversation_id: str = Field(min_length=1, max_length=512)
    merchant_id: str | None = Field(default=None, max_length=512)
    customer_id: str | None = Field(default=None, max_length=512)
    from_role: Literal["merchant", "customer"]
    message: str = Field(min_length=1, max_length=10_000)
    received_at: datetime
    turn_number: int = Field(ge=1)


class ReplyResponse(APIModel):
    action: Literal["send", "wait", "end"]
    body: str | None = None
    cta: str | None = None
    wait_seconds: int | None = Field(default=None, ge=0)
    rationale: str


class ContextCounts(APIModel):
    category: int = 0
    merchant: int = 0
    customer: int = 0
    trigger: int = 0


class HealthResponse(APIModel):
    status: Literal["ok"]
    uptime_seconds: int = Field(ge=0)
    contexts_loaded: ContextCounts


class MetadataResponse(APIModel):
    team_name: str
    team_members: list[str]
    model: str
    approach: str
    contact_email: str
    version: str
    submitted_at: str


class TeardownResponse(APIModel):
    status: Literal["ok"]
    cleared: bool
