"""approval.py

Purpose:
    Register the MCP tool that sends an inline approval prompt and waits for a reply.

Depends on:
    - telegram_mcp.client.telegram
    - telegram_mcp.inbound
    - telegram_mcp.models
    - telegram_mcp.server

Do not import from:
    - tests
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import format_tool_error
from telegram_mcp.inbound import ensure_polling_allowed, normalize_message
from telegram_mcp.models import (
    ApprovalResult,
    RequestApprovalParams,
    ResponseFormat,
    ToolErrorResult,
)
from telegram_mcp.server import TelegramServerContext, mcp


def _get_server_context(
    ctx: Context[ServerSession, TelegramServerContext],
) -> TelegramServerContext:
    return ctx.request_context.lifespan_context


def _validate_approval(raw: dict[str, Any]) -> RequestApprovalParams | ToolErrorResult:
    try:
        return RequestApprovalParams.model_validate(raw)
    except ValidationError as validation_error:
        for field_error in validation_error.errors():
            if field_error["loc"] == ("timeout",):
                return ToolErrorResult(
                    error="Error: approval timeout must be between 10 and 600 seconds."
                )
        return ToolErrorResult(
            error=format_tool_error(
                validation_error,
                context="Check parameters and retry.",
            )
        )


def _approval_markup(options: list[str]) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [{"text": option, "callback_data": option}] for option in options
        ]
    }


def _normalize_options_input(
    options: list[str] | str | None,
) -> list[str] | None:
    """Normalize approval options for clients that flatten arrays into strings."""

    if options is None or isinstance(options, list):
        return options

    stripped_options = options.strip()
    if not stripped_options:
        return []

    if stripped_options.startswith("["):
        try:
            parsed_options = json.loads(stripped_options)
        except json.JSONDecodeError:
            parsed_options = None
        else:
            if isinstance(parsed_options, list):
                return parsed_options

    return [option.strip() for option in stripped_options.split(",")]


async def run_request_approval(
    params: RequestApprovalParams,
    server_context: TelegramServerContext,
    *,
    monotonic: Callable[[], float] = time.monotonic,
) -> ApprovalResult | ToolErrorResult:
    """Send an approval prompt and wait for the matching callback response.

    Args:
        params: Validated approval request parameters.
        server_context: Shared Telegram runtime context.
        monotonic: Injectable monotonic clock used by tests and timeouts.

    Returns:
        A structured approval result with the answer, next offset, and any
        buffered chat messages received while waiting.

    Note:
        This function intentionally keeps polling and buffering logic in one place
        so the approval tool preserves a single cursor through Telegram updates.
    """

    try:
        await ensure_polling_allowed(server_context)
        telegram_prompt = await telegram_api.send_message(
            server_context.http_client,
            server_context.bot_token,
            server_context.chat_id,
            params.question,
            reply_markup=_approval_markup(params.options),
        )
        approval_message_id = telegram_prompt["result"]["message_id"]

        current_offset = params.offset
        deadline = monotonic() + params.timeout
        buffered_messages: list[dict[str, Any]] = []

        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return ApprovalResult(
                    answer="timeout",
                    message_id=approval_message_id,
                    next_offset=current_offset,
                    buffered_messages=buffered_messages,
                    chosen_option=(
                        "timeout"
                        if params.response_format == ResponseFormat.DETAILED
                        else None
                    ),
                )

            poll_timeout = max(0, min(20, int(remaining)))
            telegram_updates = await telegram_api.get_updates(
                server_context.http_client,
                server_context.bot_token,
                offset=current_offset,
                limit=100,
                timeout=poll_timeout,
                allowed_updates=["callback_query", "message"],
            )
            update_items = telegram_updates.get("result", [])

            for update in update_items:
                current_offset = update["update_id"] + 1

                callback_query = update.get("callback_query")
                if callback_query:
                    callback_message_id = callback_query.get("message", {}).get(
                        "message_id"
                    )
                    if callback_message_id != approval_message_id:
                        continue

                    await telegram_api.answer_callback_query(
                        server_context.http_client,
                        server_context.bot_token,
                        callback_query["id"],
                    )
                    await telegram_api.edit_message_reply_markup(
                        server_context.http_client,
                        server_context.bot_token,
                        server_context.chat_id,
                        approval_message_id,
                        {"inline_keyboard": []},
                    )

                    answer = callback_query.get("data", "timeout")
                    return ApprovalResult(
                        answer=answer,
                        message_id=approval_message_id,
                        next_offset=current_offset,
                        buffered_messages=buffered_messages,
                        callback_query_id=(
                            callback_query["id"]
                            if params.response_format == ResponseFormat.DETAILED
                            else None
                        ),
                        chosen_option=(
                            answer
                            if params.response_format == ResponseFormat.DETAILED
                            else None
                        ),
                    )

                message = update.get("message")
                if (
                    message
                    and str(message.get("chat", {}).get("id"))
                    == server_context.chat_id
                ):
                    normalized = await normalize_message(
                        message,
                        server_context=server_context,
                        response_format=params.response_format,
                        update_id=update["update_id"],
                    )
                    buffered_messages.append(normalized)

            if not update_items and poll_timeout == 0:
                return ApprovalResult(
                    answer="timeout",
                    message_id=approval_message_id,
                    next_offset=current_offset,
                    buffered_messages=buffered_messages,
                    chosen_option=(
                        "timeout"
                        if params.response_format == ResponseFormat.DETAILED
                        else None
                    ),
                )
    except Exception as unexpected_error:
        return ToolErrorResult(error=format_tool_error(unexpected_error))


@mcp.tool(
    name="tg_request_approval",
    annotations={
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def tg_request_approval(
    question: str,
    options: list[str] | str | None = None,
    offset: int | None = None,
    timeout: int = 120,
    response_format: ResponseFormat = ResponseFormat.CONCISE,
    ctx: Context[ServerSession, TelegramServerContext] | None = None,
) -> ApprovalResult | ToolErrorResult:
    """Send an approval prompt and wait for an inline-button response.

    Args:
        question: Approval question shown in the Telegram message.
        options: Button labels shown under the question. Prefer a list. A
            comma-delimited string is also accepted for client compatibility.
        offset: Telegram update offset to resume from a previous approval flow.
        timeout: Maximum time to wait for the matching callback, in seconds.
        response_format: `detailed` includes Telegram IDs on buffered messages and
            callback metadata in the result.
        ctx: FastMCP request context carrying the shared Telegram server state.

    Returns:
        A structured result with the selected answer or `timeout`, the prompt
        message ID, the next Telegram offset, and any normal chat messages that
        arrived while the tool was waiting.

    Note:
        This tool relies on Telegram polling via `getUpdates`, so it cannot run
        while a webhook is configured. Callers that chain approvals should pass
        the returned `next_offset` into the next request.
    """

    params = _validate_approval(
        {
            "question": question,
            "options": _normalize_options_input(options)
            if options is not None
            else ["Yes", "No"],
            "offset": offset,
            "timeout": timeout,
            "response_format": response_format,
        }
    )
    if isinstance(params, ToolErrorResult):
        return params

    return await run_request_approval(params, _get_server_context(ctx))
