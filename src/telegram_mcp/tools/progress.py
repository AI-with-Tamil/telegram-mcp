from __future__ import annotations

from typing import Any

import httpx
from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import format_error
from telegram_mcp.models import ReportProgressParams
from telegram_mcp.server import AppContext, mcp


def _app_context(ctx: Context[ServerSession, AppContext]) -> AppContext:
    return ctx.request_context.lifespan_context


def _validate_progress(raw: dict[str, Any]) -> ReportProgressParams | str:
    try:
        return ReportProgressParams.model_validate(raw)
    except ValidationError as exc:
        return format_error(exc, "Check parameters and retry.")


async def run_report_progress(
    params: ReportProgressParams,
    app: AppContext,
) -> dict[str, Any] | str:
    try:
        if params.message_id is None:
            response = await telegram_api.send_message(
                app.http,
                app.bot_token,
                app.chat_id,
                params.text,
            )
            return {
                "message_id": response["result"]["message_id"],
                "action": "created",
            }

        await telegram_api.edit_message_text(
            app.http,
            app.bot_token,
            app.chat_id,
            params.message_id,
            params.text,
        )
        return {
            "message_id": params.message_id,
            "action": "edited",
        }
    except httpx.HTTPStatusError as exc:
        response_text = exc.response.text.lower()
        if "message to edit not found" in response_text:
            return (
                f"Error: progress message_id {params.message_id} was not found. "
                "Pass message_id=None to create a new one."
            )
        return format_error(exc)
    except Exception as exc:
        return format_error(exc)


@mcp.tool(
    name="tg_report_progress",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def tg_report_progress(
    text: str,
    message_id: int | None = None,
    ctx: Context[ServerSession, AppContext] = None,
) -> dict[str, Any] | str:
    """Create or update a single Telegram progress message."""

    params = _validate_progress({"text": text, "message_id": message_id})
    if isinstance(params, str):
        return params

    return await run_report_progress(params, _app_context(ctx))
