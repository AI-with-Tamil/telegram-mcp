"""inbound.py

Purpose:
    Normalize Telegram inbound messages used by approval buffering flows.

Depends on:
    - telegram_mcp.client.telegram
    - telegram_mcp.errors

Do not import from:
    - MCP tool registration modules
"""

from __future__ import annotations

import base64
import mimetypes
from typing import Any

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import INLINE_CAP, TELEGRAM_LIMIT
from telegram_mcp.models import ResponseFormat
from telegram_mcp.server import TelegramServerContext


async def ensure_polling_allowed(server_context: TelegramServerContext) -> None:
    """Reject polling-based flows when the Telegram bot is configured for webhooks."""

    webhook_info = await telegram_api.get_webhook_info(
        server_context.http_client,
        server_context.bot_token,
    )
    url = webhook_info.get("result", {}).get("url", "")
    if url:
        raise RuntimeError(
            "Error: getUpdates cannot be used while a webhook is configured. "
            "Delete the webhook or switch architectures."
        )


def _from_payload(message: dict[str, Any]) -> dict[str, Any]:
    sender = message.get("from") or {}
    return {
        "id": sender.get("id"),
        "is_bot": sender.get("is_bot"),
        "first_name": sender.get("first_name"),
        "username": sender.get("username"),
    }


def _apply_detailed_fields(
    payload: dict[str, Any],
    *,
    update_id: int,
    message: dict[str, Any],
) -> None:
    payload.update(
        {
            "update_id": update_id,
            "message_id": message.get("message_id"),
            "chat_id": message.get("chat", {}).get("id"),
            "from": _from_payload(message),
            "timestamp": message.get("date"),
        }
    )


def _mime_type_from_path(file_path: str | None, default: str) -> str:
    guessed, _ = mimetypes.guess_type(file_path or "")
    return guessed or default


async def _download_inline_content(
    *,
    server_context: TelegramServerContext,
    file_path: str,
    size_bytes: int,
) -> dict[str, Any]:
    if size_bytes >= INLINE_CAP:
        return {"inlined": False}

    raw_content = await telegram_api.download_file(
        server_context.http_client,
        server_context.bot_token,
        file_path,
    )
    return {
        "inlined": True,
        "content_base64": base64.b64encode(raw_content).decode("ascii"),
    }


async def _fetch_file_result(
    *,
    server_context: TelegramServerContext,
    file_id: str,
    size_bytes: int,
) -> dict[str, Any]:
    if size_bytes > TELEGRAM_LIMIT:
        raise RuntimeError("Error: file size exceeds Telegram 20 MB download limit.")

    telegram_response = await telegram_api.get_file(
        server_context.http_client,
        server_context.bot_token,
        file_id,
    )
    telegram_result = telegram_response["result"]
    resolved_size = telegram_result.get("file_size", size_bytes)
    if resolved_size > TELEGRAM_LIMIT:
        raise RuntimeError("Error: file size exceeds Telegram 20 MB download limit.")

    file_path = telegram_result["file_path"]

    return {
        "file_path": file_path,
        "size_bytes": resolved_size,
        **(
            await _download_inline_content(
                server_context=server_context,
                file_path=file_path,
                size_bytes=resolved_size,
            )
        ),
    }


async def _normalize_photo_message(
    photo_message: list[dict[str, Any]],
    *,
    server_context: TelegramServerContext,
    caption: str | None,
) -> dict[str, Any]:
    largest_photo = max(
        photo_message,
        key=lambda photo_variant: photo_variant.get("file_size", 0),
    )
    file_details = await _fetch_file_result(
        server_context=server_context,
        file_id=largest_photo["file_id"],
        size_bytes=largest_photo.get("file_size", 0),
    )
    normalized_photo = {
        "type": "image",
        "file_id": largest_photo["file_id"],
        "mime_type": _mime_type_from_path(file_details["file_path"], "image/jpeg"),
        "size_bytes": file_details["size_bytes"],
        "caption": caption,
        "inlined": file_details["inlined"],
    }
    if "content_base64" in file_details:
        normalized_photo["content_base64"] = file_details["content_base64"]
    return normalized_photo


async def _normalize_document_message(
    document_message: dict[str, Any],
    *,
    server_context: TelegramServerContext,
    caption: str | None,
) -> dict[str, Any]:
    file_details = await _fetch_file_result(
        server_context=server_context,
        file_id=document_message["file_id"],
        size_bytes=document_message.get("file_size", 0),
    )
    normalized_document = {
        "type": "document",
        "file_id": document_message["file_id"],
        "filename": document_message.get("file_name"),
        "mime_type": document_message.get("mime_type")
        or _mime_type_from_path(
            file_details["file_path"],
            "application/octet-stream",
        ),
        "size_bytes": file_details["size_bytes"],
        "caption": caption,
        "inlined": file_details["inlined"],
    }
    if "content_base64" in file_details:
        normalized_document["content_base64"] = file_details["content_base64"]
    return normalized_document


async def normalize_message(
    telegram_message: dict[str, Any],
    *,
    server_context: TelegramServerContext,
    response_format: ResponseFormat,
    update_id: int,
) -> dict[str, Any]:
    """Normalize one Telegram message into the approval-buffer payload shape.

    Args:
        telegram_message: Raw Telegram `message` object from `getUpdates`.
        server_context: Shared Telegram server context with client and credentials.
        response_format: Requested detail level for buffered messages.
        update_id: Telegram update ID paired with the message.

    Returns:
        A normalized message payload ready for approval buffering.

    Raises:
        RuntimeError: If media exceeds Telegram download limits.

    Note:
        This function intentionally downloads inlineable media so approval callers
        receive a self-contained buffer payload.
    """

    normalized_message: dict[str, Any]

    if "text" in telegram_message:
        normalized_message = {
            "type": "text",
            "text": telegram_message["text"],
        }
    elif "voice" in telegram_message:
        normalized_message = {
            "type": "unsupported",
            "text": "Unsupported Telegram message type.",
        }
    elif "photo" in telegram_message:
        normalized_message = await _normalize_photo_message(
            telegram_message["photo"],
            server_context=server_context,
            caption=telegram_message.get("caption"),
        )
    elif "document" in telegram_message:
        normalized_message = await _normalize_document_message(
            telegram_message["document"],
            server_context=server_context,
            caption=telegram_message.get("caption"),
        )
    else:
        normalized_message = {
            "type": "unsupported",
            "text": "Unsupported Telegram message type.",
        }

    if response_format == ResponseFormat.DETAILED:
        _apply_detailed_fields(
            normalized_message,
            update_id=update_id,
            message=telegram_message,
        )

    return normalized_message
