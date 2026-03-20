from __future__ import annotations

import json
import time
from typing import Any, Callable

from mcp.server.fastmcp import Context
from mcp.server.session import ServerSession
from pydantic import ValidationError

from telegram_mcp.client import telegram as telegram_api
from telegram_mcp.errors import format_error
from telegram_mcp.models import RequestApprovalParams, ResponseFormat
from telegram_mcp.server import AppContext, mcp
from telegram_mcp.tools.receive import ensure_polling_allowed, normalize_message


def _app_context(ctx: Context[ServerSession, AppContext]) -> AppContext:
    return ctx.request_context.lifespan_context


def _validate_approval(raw: dict[str, Any]) -> RequestApprovalParams | str:
    try:
        return RequestApprovalParams.model_validate(raw)
    except ValidationError as exc:
        for error in exc.errors():
            if error["loc"] == ("timeout",):
                return "Error: approval timeout must be between 10 and 600 seconds."
        return format_error(exc, "Check parameters and retry.")


def _approval_markup(options: list[str]) -> dict[str, Any]:
    return {
        "inline_keyboard": [
            [{"text": option, "callback_data": option}] for option in options
        ]
    }


async def run_request_approval(
    params: RequestApprovalParams,
    app: AppContext,
    *,
    monotonic: Callable[[], float] = time.monotonic,
) -> str:
    try:
        await ensure_polling_allowed(app)
        prompt = await telegram_api.send_message(
            app.http,
            app.bot_token,
            app.chat_id,
            params.question,
            reply_markup=_approval_markup(params.options),
        )
        approval_message_id = prompt["result"]["message_id"]

        current_offset = params.offset
        deadline = monotonic() + params.timeout
        buffered_messages: list[dict[str, Any]] = []

        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                result = {
                    "answer": "timeout",
                    "message_id": approval_message_id,
                    "next_offset": current_offset,
                    "buffered_messages": buffered_messages,
                }
                if params.response_format == ResponseFormat.DETAILED:
                    result["chosen_option"] = "timeout"
                    result["callback_query_id"] = None
                return json.dumps(result)

            poll_timeout = max(0, min(20, int(remaining)))
            updates = await telegram_api.get_updates(
                app.http,
                app.bot_token,
                offset=current_offset,
                limit=100,
                timeout=poll_timeout,
                allowed_updates=["callback_query", "message"],
            )
            results = updates.get("result", [])

            for update in results:
                current_offset = update["update_id"] + 1

                callback_query = update.get("callback_query")
                if callback_query:
                    callback_message_id = callback_query.get("message", {}).get(
                        "message_id"
                    )
                    if callback_message_id != approval_message_id:
                        continue

                    await telegram_api.answer_callback_query(
                        app.http,
                        app.bot_token,
                        callback_query["id"],
                    )
                    await telegram_api.edit_message_reply_markup(
                        app.http,
                        app.bot_token,
                        app.chat_id,
                        approval_message_id,
                        {"inline_keyboard": []},
                    )

                    result = {
                        "answer": callback_query.get("data", "timeout"),
                        "message_id": approval_message_id,
                        "next_offset": current_offset,
                        "buffered_messages": buffered_messages,
                    }
                    if params.response_format == ResponseFormat.DETAILED:
                        result["callback_query_id"] = callback_query["id"]
                        result["chosen_option"] = callback_query.get("data", "timeout")
                    return json.dumps(result)

                message = update.get("message")
                if message and str(message.get("chat", {}).get("id")) == app.chat_id:
                    normalized = await normalize_message(
                        message,
                        app=app,
                        response_format=params.response_format,
                        update_id=update["update_id"],
                    )
                    if normalized is not None:
                        buffered_messages.append(normalized)

            if not results and poll_timeout == 0:
                result = {
                    "answer": "timeout",
                    "message_id": approval_message_id,
                    "next_offset": current_offset,
                    "buffered_messages": buffered_messages,
                }
                if params.response_format == ResponseFormat.DETAILED:
                    result["chosen_option"] = "timeout"
                    result["callback_query_id"] = None
                return json.dumps(result)
    except Exception as exc:
        return format_error(exc)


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
    options: list[str] | None = None,
    offset: int | None = None,
    timeout: int = 120,
    response_format: ResponseFormat = ResponseFormat.CONCISE,
    ctx: Context[ServerSession, AppContext] = None,
) -> str:
    """Send an approval prompt to Telegram and wait for an inline-button response."""

    params = _validate_approval(
        {
            "question": question,
            "options": options if options is not None else ["Yes", "No"],
            "offset": offset,
            "timeout": timeout,
            "response_format": response_format,
        }
    )
    if isinstance(params, str):
        return params

    return await run_request_approval(params, _app_context(ctx))
