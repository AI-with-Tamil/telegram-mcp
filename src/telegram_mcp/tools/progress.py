"""progress.py

Purpose:
    Register the MCP tool that creates and edits a reusable progress message.

Depends on:
    - telegram_mcp.client.telegram
    - telegram_mcp.models
    - telegram_mcp.server

Do not import from:
    - tests
"""

from __future__ import annotations

from typing import Any

import httpx
from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import format_tool_error
from telegram_mcp.models import (
    ProgressAction,
    ReportProgressParams,
    ReportProgressResult,
    ToolErrorResult,
)
from telegram_mcp.server import TelegramServerContext, mcp


def _get_server_context(
    ctx: Context[ServerSession, TelegramServerContext],
) -> TelegramServerContext:
    return ctx.request_context.lifespan_context


def _validate_progress(raw: dict[str, Any]) -> ReportProgressParams | ToolErrorResult:
    try:
        return ReportProgressParams.model_validate(raw)
    except ValidationError as validation_error:
        return ToolErrorResult(
            error=format_tool_error(
                validation_error,
                context="Check parameters and retry.",
            )
        )


async def run_report_progress(
    params: ReportProgressParams,
    server_context: TelegramServerContext,
) -> ReportProgressResult | ToolErrorResult:
    """Create or edit the progress message tracked by the calling agent."""

    try:
        if params.message_id is None:
            telegram_response = await telegram_api.send_message(
                server_context.http_client,
                server_context.bot_token,
                server_context.chat_id,
                params.text,
            )
            return ReportProgressResult(
                message_id=telegram_response["result"]["message_id"],
                action=ProgressAction.CREATED,
            )

        await telegram_api.edit_message_text(
            server_context.http_client,
            server_context.bot_token,
            server_context.chat_id,
            params.message_id,
            params.text,
        )
        return ReportProgressResult(
            message_id=params.message_id,
            action=ProgressAction.EDITED,
        )
    except httpx.HTTPStatusError as http_error:
        response_text = http_error.response.text.lower()
        if "message to edit not found" in response_text:
            return ToolErrorResult(
                error=(
                    f"Error: progress message_id {params.message_id} was not found. "
                    "Pass message_id=None to create a new one."
                )
            )
        return ToolErrorResult(error=format_tool_error(http_error))
    except Exception as unexpected_error:
        return ToolErrorResult(error=format_tool_error(unexpected_error))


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
    ctx: Context[ServerSession, TelegramServerContext] | None = None,
) -> ReportProgressResult | ToolErrorResult:
    """Create or update a single Telegram progress message."""

    params = _validate_progress({"text": text, "message_id": message_id})
    if isinstance(params, ToolErrorResult):
        return params

    return await run_report_progress(params, _get_server_context(ctx))
