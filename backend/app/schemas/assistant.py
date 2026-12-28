"""Pydantic schemas for the MedCoord AI Doctor Assistant API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

PageContext = Literal[
    "dashboard",
    "emergency_intake",
    "patient_queue",
    "bed_management",
    "equipment_management",
    "staff_management",
    "patient_transfers",
    "audit_history",
    "settings",
]


class AssistantSuggestion(BaseModel):
    """Clickable contextual suggestion shown inside the chat panel."""

    id: str
    label: str
    prompt: str
    action_type: Literal["ask", "navigate"] = "ask"
    target_route: str | None = None


class AssistantHistoryMessage(BaseModel):
    """Prior session message sent as conversation context."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class AssistantChatRequest(BaseModel):
    """Incoming chat message payload."""

    message: str = Field(min_length=1, max_length=800)
    page_context: PageContext = "dashboard"
    history: list[AssistantHistoryMessage] = Field(default_factory=list, max_length=10)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Please enter a question for the assistant.")
        return cleaned


class AssistantMetricChip(BaseModel):
    """Compact verified metric badge displayed above/inside chat answers."""

    label: str
    value: str
    tone: Literal["teal", "blue", "amber", "red", "navy"] = "teal"


class AssistantResponse(BaseModel):
    """Structured response returned by POST /api/v1/assistant/chat."""

    answer: str
    mode: Literal["llm", "fallback", "disabled"]
    provider: str
    model: str | None = None
    source: Literal["Live PostgreSQL data", "Operational guidance", "Safety policy"]
    retrieved_at: datetime
    tools_used: list[str] = Field(default_factory=list)
    metrics: list[AssistantMetricChip] = Field(default_factory=list)
    verified_records: list[dict[str, Any]] = Field(default_factory=list)
    suggestions: list[AssistantSuggestion] = Field(default_factory=list)
    fallback_notice: str | None = None
    medical_safety_note: str | None = None


class AssistantStatusResponse(BaseModel):
    """Non-sensitive status of the assistant (never exposes API keys)."""

    enabled: bool
    mode: Literal["llm", "fallback", "disabled"]
    provider: str
    model: str | None = None
