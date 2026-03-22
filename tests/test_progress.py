from __future__ import annotations

import pytest

from telegram_mcp.models import ReportProgressParams
from telegram_mcp.tools import progress as progress_tools


@pytest.mark.asyncio
async def test_report_progress_creates_message_when_no_message_id(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_send_message(
        http,
        token: str,
        chat_id: str,
        text: str,
        parse_mode=None,
        reply_to=None,
        reply_markup=None,
    ) -> dict:
        assert text == "step 1"
        return {"result": {"message_id": 50}}

    monkeypatch.setattr(progress_tools.telegram_api, "send_message", fake_send_message)

    result = await progress_tools.run_report_progress(
        ReportProgressParams(text="step 1"),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 50,
        "action": "created",
    }


@pytest.mark.asyncio
async def test_report_progress_edits_existing_message(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_edit_message_text(
        http,
        token: str,
        chat_id: str,
        message_id: int,
        text: str,
    ) -> dict:
        assert message_id == 42
        assert text == "step 2"
        return {"result": {"message_id": 42}}

    monkeypatch.setattr(progress_tools.telegram_api, "edit_message_text", fake_edit_message_text)

    result = await progress_tools.run_report_progress(
        ReportProgressParams(text="step 2", message_id=42),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 42,
        "action": "edited",
    }


@pytest.mark.asyncio
async def test_report_progress_returns_actionable_error_for_missing_message(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
    make_http_status_error,
) -> None:
    async def fake_edit_message_text(
        http,
        token: str,
        chat_id: str,
        message_id: int,
        text: str,
    ) -> dict:
        raise make_http_status_error(400, "Bad Request: message to edit not found")

    monkeypatch.setattr(progress_tools.telegram_api, "edit_message_text", fake_edit_message_text)

    result = await progress_tools.run_report_progress(
        ReportProgressParams(text="step 3", message_id=999),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": (
            "Error: progress message_id 999 was not found. "
            "Pass message_id=None to create a new one."
        ),
    }
