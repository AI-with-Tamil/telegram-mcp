from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import format_error
from telegram_mcp.models import MediaType, ParseMode, SendMediaParams, SendMessageParams
from telegram_mcp.server import AppContext, mcp


def _app_context(ctx: Context[ServerSession, AppContext]) -> AppContext:
    return ctx.request_context.lifespan_context


def _validate_send_message(raw: dict[str, Any]) -> SendMessageParams | str:
    try:
        return SendMessageParams.model_validate(raw)
    except ValidationError as exc:
        for error in exc.errors():
            if error["loc"] == ("text",) and error["type"] == "string_too_long":
                return (
                    "Error: text exceeds 4096 characters. "
                    "Split the message or summarize it."
                )
        return format_error(exc, "Check parameters and retry.")


def _validate_send_media(raw: dict[str, Any]) -> SendMediaParams | str:
    try:
        return SendMediaParams.model_validate(raw)
    except ValidationError as exc:
        return format_error(exc, "Check parameters and retry.")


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
    app: AppContext,
) -> dict[str, Any] | str:
    try:
        response = await telegram_api.send_message(
            app.http,
            app.bot_token,
            app.chat_id,
            params.text,
            parse_mode=_parse_mode_value(params.parse_mode),
            reply_to=params.reply_to_message_id,
        )
        return {
            "message_id": response["result"]["message_id"],
            "status": "sent",
        }
    except httpx.HTTPStatusError as exc:
        response_text = exc.response.text.lower()
        if "reply message not found" in response_text or "replied message not found" in response_text:
            return (
                "Error: reply_to_message_id "
                f"{params.reply_to_message_id} was not found. "
                "The original message may have been deleted."
            )
        return format_error(exc)
    except Exception as exc:  # pragma: no cover - unexpected safety net
        return format_error(exc)


async def run_send_media(
    params: SendMediaParams,
    app: AppContext,
) -> dict[str, Any] | str:
    upload = None
    file_handle: Any | None = None

    try:
        upload = _prepare_upload_source(params.source)
        if isinstance(upload, tuple):
            file_handle = upload[1]

        client_method = {
            MediaType.PHOTO: telegram_api.send_photo,
            MediaType.DOCUMENT: telegram_api.send_document,
            MediaType.AUDIO: telegram_api.send_audio,
        }[params.media_type]

        response = await client_method(
            app.http,
            app.bot_token,
            app.chat_id,
            upload,
            caption=params.caption,
            reply_to=params.reply_to_message_id,
        )
        return {
            "message_id": response["result"]["message_id"],
            "status": "sent",
            "media_type": params.media_type.value,
        }
    except Exception as exc:
        return format_error(exc)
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
    ctx: Context[ServerSession, AppContext] = None,
) -> dict[str, Any] | str:
    """Send a text message to the configured Telegram chat."""

    params = _validate_send_message(
        {
            "text": text,
            "parse_mode": parse_mode,
            "reply_to_message_id": reply_to_message_id,
        }
    )
    if isinstance(params, str):
        return params

    return await run_send_message(params, _app_context(ctx))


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
    ctx: Context[ServerSession, AppContext] = None,
) -> dict[str, Any] | str:
    """Send a photo, document, or audio item to the configured Telegram chat."""

    params = _validate_send_media(
        {
            "media_type": media_type,
            "source": source,
            "caption": caption,
            "reply_to_message_id": reply_to_message_id,
        }
    )
    if isinstance(params, str):
        return params

    return await run_send_media(params, _app_context(ctx))
