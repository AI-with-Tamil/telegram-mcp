"""models.py

Purpose:
    Define validated input models and enums for the Telegram MCP server.

Depends on:
    - pydantic BaseModel and Field validation

Do not import from:
    - tool modules
    - HTTP client modules
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResponseFormat(str, Enum):
    """Supported output detail levels for approval buffering."""

    CONCISE = "concise"
    DETAILED = "detailed"


class ParseMode(str, Enum):
    """Supported Telegram text formatting modes."""

    PLAIN = "plain"
    MARKDOWN_V2 = "markdown_v2"


class MediaType(str, Enum):
    """Supported Telegram media types for outbound sends."""

    PHOTO = "photo"
    DOCUMENT = "document"
    AUDIO = "audio"


class SendMessageParams(BaseModel):
    """Validated input for sending a Telegram text message."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",
    )

    text: str = Field(..., min_length=1, max_length=4096)
    parse_mode: ParseMode = Field(default=ParseMode.PLAIN)
    reply_to_message_id: int | None = Field(default=None)


class SendMediaParams(BaseModel):
    """Validated input for sending Telegram media."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",
    )

    media_type: MediaType = Field(...)
    source: str = Field(..., min_length=1)
    caption: str | None = Field(default=None, max_length=1024)
    reply_to_message_id: int | None = Field(default=None)


class RequestApprovalParams(BaseModel):
    """Validated input for Telegram approval prompts."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",
    )

    question: str = Field(..., min_length=1, max_length=500)
    options: list[str] = Field(
        default_factory=lambda: ["Yes", "No"],
        min_length=2,
        max_length=4,
    )
    offset: int | None = Field(default=None)
    timeout: int = Field(default=120, ge=10, le=600)
    response_format: ResponseFormat = Field(default=ResponseFormat.CONCISE)

    @field_validator("options")
    @classmethod
    def validate_options(cls, value: list[str]) -> list[str]:
        cleaned = [option.strip() for option in value]
        if any(not option for option in cleaned):
            raise ValueError("approval options must not be empty")
        return cleaned


class ReportProgressParams(BaseModel):
    """Validated input for progress message creation and edits."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",
    )

    text: str = Field(..., min_length=1, max_length=1000)
    message_id: int | None = Field(default=None)


class ToolErrorResult(BaseModel):
    """Structured error payload returned by Telegram MCP tools."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",
    )

    ok: Literal[False] = False
    error: str = Field(..., min_length=1)


class SendMessageResult(BaseModel):
    """Structured success payload for tg_send_message."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    ok: Literal[True] = True
    message_id: int
    status: Literal["sent"] = "sent"


class SendMediaResult(BaseModel):
    """Structured success payload for tg_send_media."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    ok: Literal[True] = True
    message_id: int
    status: Literal["sent"] = "sent"
    media_type: MediaType


class ProgressAction(str, Enum):
    """Supported progress message mutations."""

    CREATED = "created"
    EDITED = "edited"


class ReportProgressResult(BaseModel):
    """Structured success payload for tg_report_progress."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    ok: Literal[True] = True
    message_id: int
    action: ProgressAction


class ApprovalResult(BaseModel):
    """Structured success payload for tg_request_approval."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    ok: Literal[True] = True
    answer: str
    message_id: int
    next_offset: int | None = None
    buffered_messages: list[dict[str, Any]] = Field(default_factory=list)
    callback_query_id: str | None = None
    chosen_option: str | None = None
