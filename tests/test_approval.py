from __future__ import annotations

import pytest

from telegram_mcp.models import ApprovalResult, RequestApprovalParams
from telegram_mcp.tools import approval as approval_tools


@pytest.mark.asyncio
async def test_request_approval_success_path_handles_buffered_messages_and_callback(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    offsets: list[int | None] = []
    answered: list[str] = []
    markup_updates: list[dict] = []
    responses = iter(
        [
            {
                "result": [
                    {
                        "update_id": 1049,
                        "callback_query": {
                            "id": "ignored-callback",
                            "data": "No",
                            "message": {"message_id": 999},
                        },
                    },
                    {
                        "update_id": 1050,
                        "message": {
                            "message_id": 77,
                            "chat": {"id": 12345},
                            "from": {"id": 1, "first_name": "Taylor"},
                            "date": 1700002000,
                            "text": "buffer me",
                        },
                    },
                ]
            },
            {
                "result": [
                    {
                        "update_id": 1051,
                        "callback_query": {
                            "id": "target-callback",
                            "data": "Yes",
                            "message": {"message_id": 1048},
                        },
                    }
                ]
            },
        ]
    )

    class Clock:
        def __init__(self, values: list[float]) -> None:
            self._values = iter(values)

        def __call__(self) -> float:
            return next(self._values)

    async def fake_get_webhook_info(http, token: str) -> dict:
        return {"result": {"url": ""}}

    async def fake_send_message(
        http,
        token: str,
        chat_id: str,
        text: str,
        parse_mode=None,
        reply_to=None,
        reply_markup=None,
    ) -> dict:
        assert text == "confirm?"
        assert reply_markup == {
            "inline_keyboard": [
                [{"text": "Yes", "callback_data": "Yes"}],
                [{"text": "No", "callback_data": "No"}],
            ]
        }
        return {"result": {"message_id": 1048}}

    async def fake_get_updates(
        http,
        token: str,
        offset,
        limit: int,
        timeout: int,
        allowed_updates=None,
    ) -> dict:
        offsets.append(offset)
        assert allowed_updates == ["callback_query", "message"]
        return next(responses)

    async def fake_answer_callback_query(http, token: str, callback_query_id: str, text=None) -> dict:
        answered.append(callback_query_id)
        return {"result": True}

    async def fake_edit_message_reply_markup(
        http,
        token: str,
        chat_id: str,
        message_id: int,
        reply_markup: dict | None,
    ) -> dict:
        markup_updates.append(
            {
                "message_id": message_id,
                "reply_markup": reply_markup,
            }
        )
        return {"result": {"message_id": message_id}}

    monkeypatch.setattr(approval_tools.telegram_api, "get_webhook_info", fake_get_webhook_info)
    monkeypatch.setattr(approval_tools.telegram_api, "send_message", fake_send_message)
    monkeypatch.setattr(approval_tools.telegram_api, "get_updates", fake_get_updates)
    monkeypatch.setattr(approval_tools.telegram_api, "answer_callback_query", fake_answer_callback_query)
    monkeypatch.setattr(approval_tools.telegram_api, "edit_message_reply_markup", fake_edit_message_reply_markup)

    result = await approval_tools.run_request_approval(
        RequestApprovalParams(question="confirm?", options=["Yes", "No"], offset=1000),
        app_context,
        monotonic=Clock([0, 0, 1]),
    )

    assert result.model_dump(mode="json", exclude_none=True) == {
        "ok": True,
        "answer": "Yes",
        "message_id": 1048,
        "next_offset": 1052,
        "buffered_messages": [{"type": "text", "text": "buffer me"}],
    }
    assert offsets == [1000, 1051]
    assert answered == ["target-callback"]
    assert markup_updates == [
        {"message_id": 1048, "reply_markup": {"inline_keyboard": []}}
    ]


@pytest.mark.asyncio
async def test_request_approval_timeout_path_returns_timeout_without_ack(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    answered = False

    class Clock:
        def __init__(self, values: list[float]) -> None:
            self._values = iter(values)

        def __call__(self) -> float:
            return next(self._values)

    async def fake_get_webhook_info(http, token: str) -> dict:
        return {"result": {"url": ""}}

    async def fake_send_message(
        http,
        token: str,
        chat_id: str,
        text: str,
        parse_mode=None,
        reply_to=None,
        reply_markup=None,
    ) -> dict:
        return {"result": {"message_id": 2048}}

    async def fake_get_updates(
        http,
        token: str,
        offset,
        limit: int,
        timeout: int,
        allowed_updates=None,
    ) -> dict:
        return {"result": []}

    async def fake_answer_callback_query(http, token: str, callback_query_id: str, text=None) -> dict:
        nonlocal answered
        answered = True
        return {"result": True}

    monkeypatch.setattr(approval_tools.telegram_api, "get_webhook_info", fake_get_webhook_info)
    monkeypatch.setattr(approval_tools.telegram_api, "send_message", fake_send_message)
    monkeypatch.setattr(approval_tools.telegram_api, "get_updates", fake_get_updates)
    monkeypatch.setattr(approval_tools.telegram_api, "answer_callback_query", fake_answer_callback_query)

    result = await approval_tools.run_request_approval(
        RequestApprovalParams(question="confirm?", options=["Yes", "No"], offset=77, timeout=10),
        app_context,
        monotonic=Clock([0, 0, 11]),
    )

    assert result.model_dump(mode="json", exclude_none=True) == {
        "ok": True,
        "answer": "timeout",
        "message_id": 2048,
        "next_offset": 77,
        "buffered_messages": [],
    }
    assert answered is False


@pytest.mark.asyncio
async def test_request_approval_rejects_invalid_timeout() -> None:
    result = await approval_tools.tg_request_approval("confirm?", timeout=9)
    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": "Error: approval timeout must be between 10 and 600 seconds.",
    }


@pytest.mark.asyncio
async def test_request_approval_accepts_comma_delimited_options_string(
    monkeypatch: pytest.MonkeyPatch,
    tool_ctx,
) -> None:
    async def fake_run_request_approval(
        params: RequestApprovalParams,
        server_context,
        *,
        monotonic=None,
    ) -> ApprovalResult:
        del server_context, monotonic
        assert params.options == ["Approve", "Decline"]
        return ApprovalResult(
            answer="Approve",
            message_id=42,
            next_offset=99,
            buffered_messages=[],
        )

    monkeypatch.setattr(
        approval_tools,
        "run_request_approval",
        fake_run_request_approval,
    )

    result = await approval_tools.tg_request_approval(
        "confirm?",
        options="Approve, Decline",
        ctx=tool_ctx,
    )

    assert result.model_dump(mode="json", exclude_none=True) == {
        "ok": True,
        "answer": "Approve",
        "message_id": 42,
        "next_offset": 99,
        "buffered_messages": [],
    }


@pytest.mark.asyncio
async def test_request_approval_returns_actionable_error_when_webhook_is_configured(
    monkeypatch: pytest.MonkeyPatch,
    tool_ctx,
) -> None:
    async def fake_get_webhook_info(http, token: str) -> dict:
        return {"result": {"url": "https://example.com/webhook"}}

    monkeypatch.setattr(approval_tools.telegram_api, "get_webhook_info", fake_get_webhook_info)

    result = await approval_tools.tg_request_approval("confirm?", ctx=tool_ctx)

    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": (
            "Error: getUpdates cannot be used while a webhook is configured. "
            "Delete the webhook or switch architectures."
        ),
    }
