from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResponseFormat(str, Enum):
    CONCISE = "concise"
    DETAILED = "detailed"


class ParseMode(str, Enum):
    PLAIN = "plain"
    MARKDOWN_V2 = "markdown_v2"


class MediaType(str, Enum):
    PHOTO = "photo"
    DOCUMENT = "document"
    AUDIO = "audio"


class ReceiveInputParams(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    offset: Optional[int] = Field(default=None)
    limit: int = Field(default=5, ge=1, le=100)
    timeout: int = Field(default=20, ge=0, le=50)
    response_format: ResponseFormat = Field(default=ResponseFormat.CONCISE)


class SendMessageParams(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    text: str = Field(..., min_length=1, max_length=4096)
    parse_mode: ParseMode = Field(default=ParseMode.PLAIN)
    reply_to_message_id: Optional[int] = Field(default=None)


class SendMediaParams(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    media_type: MediaType = Field(...)
    source: str = Field(..., min_length=1)
    caption: Optional[str] = Field(default=None, max_length=1024)
    reply_to_message_id: Optional[int] = Field(default=None)


class RequestApprovalParams(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    question: str = Field(..., min_length=1, max_length=500)
    options: list[str] = Field(
        default_factory=lambda: ["Yes", "No"],
        min_length=2,
        max_length=4,
    )
    offset: Optional[int] = Field(default=None)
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
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    text: str = Field(..., min_length=1, max_length=1000)
    message_id: Optional[int] = Field(default=None)
