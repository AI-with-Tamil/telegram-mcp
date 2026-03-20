from __future__ import annotations

import base64
import json
import mimetypes
from typing import Any

from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import INLINE_CAP, TELEGRAM_LIMIT, format_error
from telegram_mcp.models import ReceiveInputParams, ResponseFormat
from telegram_mcp.server import AppContext, mcp
from telegram_mcp.transcribe import transcribe_voice_bytes


def _app_context(ctx: Context[ServerSession, AppContext]) -> AppContext:
    return ctx.request_context.lifespan_context


def _validate_receive_input(raw: dict[str, Any]) -> ReceiveInputParams | str:
    try:
        return ReceiveInputParams.model_validate(raw)
    except ValidationError as exc:
        return format_error(exc, "Check parameters and retry.")


async def ensure_polling_allowed(app: AppContext) -> None:
    webhook_info = await telegram_api.get_webhook_info(app.http, app.bot_token)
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
    app: AppContext,
    file_path: str,
    size_bytes: int,
) -> dict[str, Any]:
    if size_bytes >= INLINE_CAP:
        return {"inlined": False}

    raw_content = await telegram_api.download_file(app.http, app.bot_token, file_path)
    return {
        "inlined": True,
        "content_base64": base64.b64encode(raw_content).decode("ascii"),
    }


async def _fetch_file_result(
    *,
    app: AppContext,
    file_id: str,
    size_bytes: int,
) -> dict[str, Any]:
    if size_bytes > TELEGRAM_LIMIT:
        raise RuntimeError("Error: file size exceeds Telegram 20 MB download limit.")

    response = await telegram_api.get_file(app.http, app.bot_token, file_id)
    result = response["result"]
    resolved_size = result.get("file_size", size_bytes)
    if resolved_size > TELEGRAM_LIMIT:
        raise RuntimeError("Error: file size exceeds Telegram 20 MB download limit.")

    file_path = result["file_path"]

    return {
        "file_path": file_path,
        "size_bytes": resolved_size,
        **(
            await _download_inline_content(
                app=app,
                file_path=file_path,
                size_bytes=resolved_size,
            )
        ),
    }


async def normalize_message(
    message: dict[str, Any],
    *,
    app: AppContext,
    response_format: ResponseFormat,
    update_id: int,
) -> dict[str, Any] | None:
    payload: dict[str, Any]

    if "text" in message:
        payload = {
            "type": "text",
            "text": message["text"],
        }
    elif "voice" in message:
        voice = message["voice"]
        size_bytes = voice.get("file_size", 0)
        if size_bytes > TELEGRAM_LIMIT:
            raise RuntimeError("Error: file size exceeds Telegram 20 MB download limit.")

        file_id = voice["file_id"]
        file_result = await telegram_api.get_file(app.http, app.bot_token, file_id)
        file_path = file_result["result"]["file_path"]
        audio_bytes = await telegram_api.download_file(app.http, app.bot_token, file_path)
        transcript = await transcribe_voice_bytes(
            audio_bytes,
            filename=file_path.rsplit("/", 1)[-1],
            mime_type="audio/ogg",
        )
        payload = {
            "type": "voice",
            "text": transcript,
            "file_id": file_id,
            "duration_seconds": voice.get("duration"),
        }
    elif "photo" in message:
        photo = max(
            message["photo"],
            key=lambda item: item.get("file_size", 0),
        )
        size_bytes = photo.get("file_size", 0)
        file_data = await _fetch_file_result(
            app=app,
            file_id=photo["file_id"],
            size_bytes=size_bytes,
        )
        payload = {
            "type": "image",
            "file_id": photo["file_id"],
            "mime_type": _mime_type_from_path(file_data["file_path"], "image/jpeg"),
            "size_bytes": file_data["size_bytes"],
            "caption": message.get("caption"),
            "inlined": file_data["inlined"],
        }
        if "content_base64" in file_data:
            payload["content_base64"] = file_data["content_base64"]
    elif "document" in message:
        document = message["document"]
        size_bytes = document.get("file_size", 0)
        file_data = await _fetch_file_result(
            app=app,
            file_id=document["file_id"],
            size_bytes=size_bytes,
        )
        payload = {
            "type": "document",
            "file_id": document["file_id"],
            "filename": document.get("file_name"),
            "mime_type": document.get("mime_type")
            or _mime_type_from_path(file_data["file_path"], "application/octet-stream"),
            "size_bytes": file_data["size_bytes"],
            "caption": message.get("caption"),
            "inlined": file_data["inlined"],
        }
        if "content_base64" in file_data:
            payload["content_base64"] = file_data["content_base64"]
    else:
        payload = {
            "type": "unsupported",
            "text": "Unsupported Telegram message type.",
        }

    if response_format == ResponseFormat.DETAILED:
        _apply_detailed_fields(payload, update_id=update_id, message=message)

    return payload


async def run_receive_input(
    params: ReceiveInputParams,
    app: AppContext,
) -> str:
    try:
        await ensure_polling_allowed(app)
        response = await telegram_api.get_updates(
            app.http,
            app.bot_token,
            offset=params.offset,
            limit=params.limit,
            timeout=params.timeout,
            allowed_updates=["message"],
        )
        updates = response.get("result", [])
        messages: list[dict[str, Any]] = []
        next_offset = None

        for update in updates:
            update_id = update["update_id"]
            next_offset = update_id + 1
            message = update.get("message")
            if not message:
                continue

            if str(message.get("chat", {}).get("id")) != app.chat_id:
                continue

            normalized = await normalize_message(
                message,
                app=app,
                response_format=params.response_format,
                update_id=update_id,
            )
            if normalized is not None:
                messages.append(normalized)

        result = {
            "messages": messages,
            "count": len(messages),
            "has_more": len(updates) == params.limit,
            "next_offset": next_offset,
        }
        return json.dumps(result)
    except Exception as exc:
        return format_error(exc)


@mcp.tool(
    name="tg_receive_input",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def tg_receive_input(
    offset: int | None = None,
    limit: int = 5,
    timeout: int = 20,
    response_format: ResponseFormat = ResponseFormat.CONCISE,
    ctx: Context[ServerSession, AppContext] = None,
) -> str:
    """Poll Telegram updates for the configured chat and normalize supported messages."""

    params = _validate_receive_input(
        {
            "offset": offset,
            "limit": limit,
            "timeout": timeout,
            "response_format": response_format,
        }
    )
    if isinstance(params, str):
        return params

    return await run_receive_input(params, _app_context(ctx))
