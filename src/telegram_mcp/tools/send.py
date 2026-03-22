"""send.py

Purpose:
    Register MCP tools that send text and media into the configured Telegram chat.

Depends on:
    - telegram_mcp.client.telegram
    - telegram_mcp.models
    - telegram_mcp.server

Do not import from:
    - tests
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import format_tool_error
from telegram_mcp.models import (
    MediaType,
    ParseMode,
    SendMediaParams,
    SendMediaResult,
    SendMessageParams,
    SendMessageResult,
    ToolErrorResult,
)
from telegram_mcp.server import TelegramServerContext, mcp


def _get_server_context(
    ctx: Context[ServerSession, TelegramServerContext],
) -> TelegramServerContext:
    return ctx.request_context.lifespan_context


def _validate_send_message(raw: dict[str, Any]) -> SendMessageParams | ToolErrorResult:
    try:
        return SendMessageParams.model_validate(raw)
    except ValidationError as validation_error:
        for field_error in validation_error.errors():
            if (
                field_error["loc"] == ("text",)
                and field_error["type"] == "string_too_long"
            ):
                return ToolErrorResult(
                    error=(
                        "Error: text exceeds 4096 characters. "
                        "Split the message or summarize it."
                    )
                )
        return ToolErrorResult(
            error=format_tool_error(
                validation_error,
                context="Check parameters and retry.",
            )
        )


def _validate_send_media(raw: dict[str, Any]) -> SendMediaParams | ToolErrorResult:
    try:
        return SendMediaParams.model_validate(raw)
    except ValidationError as validation_error:
        return ToolErrorResult(
            error=format_tool_error(
                validation_error,
                context="Check parameters and retry.",
            )
        )


def _parse_mode_value(parse_mode: ParseMode) -> str | None:
    if parse_mode == ParseMode.MARKDOWN_V2:
        return "MarkdownV2"
    return None


def _source_is_url(source: str) -> bool:
    return source.startswith("http://") or source.startswith("https://")


def _source_looks_like_path(source: str) -> bool:
    return (
        source.startswith(".")
        or source.startswith("~")
        or "/" in source
        or source.startswith("\\")
        or bool(Path(source).suffix)
    )


def _prepare_upload_source(source: str) -> str | tuple[str, Any, str | None]:
    """Convert a user-provided source into a Telegram upload input."""

    if _source_is_url(source):
        return source

    candidate = Path(source).expanduser()
    if candidate.is_file():
        mime_type, _ = mimetypes.guess_type(candidate.name)
        return (candidate.name, candidate.open("rb"), mime_type)

    if _source_looks_like_path(source):
        raise FileNotFoundError(2, "No such file or directory", source)

    return source


async def run_send_message(
    params: SendMessageParams,
    server_context: TelegramServerContext,
) -> SendMessageResult | ToolErrorResult:
    """Send one validated text message to Telegram."""

    try:
        telegram_response = await telegram_api.send_message(
            server_context.http_client,
            server_context.bot_token,
            server_context.chat_id,
            params.text,
            parse_mode=_parse_mode_value(params.parse_mode),
            reply_to=params.reply_to_message_id,
        )
        return SendMessageResult(message_id=telegram_response["result"]["message_id"])
    except httpx.HTTPStatusError as http_error:
        response_text = http_error.response.text.lower()
        if (
            "reply message not found" in response_text
            or "replied message not found" in response_text
        ):
            return ToolErrorResult(
                error=(
                    "Error: reply_to_message_id "
                    f"{params.reply_to_message_id} was not found. "
                    "The original message may have been deleted."
                )
            )
        return ToolErrorResult(error=format_tool_error(http_error))
    except Exception as unexpected_error:  # pragma: no cover - unexpected safety net
        return ToolErrorResult(error=format_tool_error(unexpected_error))


async def run_send_media(
    params: SendMediaParams,
    server_context: TelegramServerContext,
) -> SendMediaResult | ToolErrorResult:
    """Send one validated media item to Telegram."""

    upload_source = None
    file_handle: Any | None = None

    try:
        upload_source = _prepare_upload_source(params.source)
        if isinstance(upload_source, tuple):
            file_handle = upload_source[1]

        client_method = {
            MediaType.PHOTO: telegram_api.send_photo,
            MediaType.DOCUMENT: telegram_api.send_document,
            MediaType.AUDIO: telegram_api.send_audio,
        }[params.media_type]

        telegram_response = await client_method(
            server_context.http_client,
            server_context.bot_token,
            server_context.chat_id,
            upload_source,
            caption=params.caption,
            reply_to=params.reply_to_message_id,
        )
        return SendMediaResult(
            message_id=telegram_response["result"]["message_id"],
            media_type=params.media_type,
        )
    except Exception as unexpected_error:
        return ToolErrorResult(error=format_tool_error(unexpected_error))
    finally:
        if file_handle is not None:
            file_handle.close()


@mcp.tool(
    name="tg_send_message",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def tg_send_message(
    text: str,
    parse_mode: ParseMode = ParseMode.PLAIN,
    reply_to_message_id: int | None = None,
    ctx: Context[ServerSession, TelegramServerContext] | None = None,
) -> SendMessageResult | ToolErrorResult:
    """Send a text message to the configured Telegram chat."""

    params = _validate_send_message(
        {
            "text": text,
            "parse_mode": parse_mode,
            "reply_to_message_id": reply_to_message_id,
        }
    )
    if isinstance(params, ToolErrorResult):
        return params

    return await run_send_message(params, _get_server_context(ctx))


@mcp.tool(
    name="tg_send_media",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def tg_send_media(
    media_type: MediaType,
    source: str,
    caption: str | None = None,
    reply_to_message_id: int | None = None,
    ctx: Context[ServerSession, TelegramServerContext] | None = None,
) -> SendMediaResult | ToolErrorResult:
    """Send a photo, document, or audio item to the configured Telegram chat."""

    params = _validate_send_media(
        {
            "media_type": media_type,
            "source": source,
            "caption": caption,
            "reply_to_message_id": reply_to_message_id,
        }
    )
    if isinstance(params, ToolErrorResult):
        return params

    return await run_send_media(params, _get_server_context(ctx))
