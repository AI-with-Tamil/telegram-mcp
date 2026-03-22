from __future__ import annotations

import json

import httpx
import pytest
import respx

from telegram_mcp.client.telegram import (
    answer_callback_query,
    edit_message_text,
    edit_message_reply_markup,
    download_file,
    get_file,
    get_updates,
    get_webhook_info,
    send_audio,
    send_document,
    send_message,
    send_photo,
)

TOKEN = "test-token"
CHAT_ID = "12345"
BASE = "https://api.telegram.org"


@pytest.mark.asyncio
@respx.mock
async def test_get_webhook_info_uses_expected_url() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/getWebhookInfo").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"url": ""}})
    )

    async with httpx.AsyncClient() as client:
        result = await get_webhook_info(client, TOKEN)

    assert route.called
    assert result["ok"] is True


@pytest.mark.asyncio
@respx.mock
async def test_get_updates_sends_offset_limit_timeout_and_allowed_updates() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/getUpdates").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": []})
    )

    async with httpx.AsyncClient() as client:
        result = await get_updates(
            client,
            TOKEN,
            offset=42,
            limit=7,
            timeout=20,
            allowed_updates=["message", "callback_query"],
        )

    assert route.called
    assert result["result"] == []
    request = route.calls.last.request
    assert json.loads(request.content) == {
        "offset": 42,
        "limit": 7,
        "timeout": 20,
        "allowed_updates": ["message", "callback_query"],
    }


@pytest.mark.asyncio
@respx.mock
async def test_send_message_payload_uses_expected_shape() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 9}})
    )

    async with httpx.AsyncClient() as client:
        result = await send_message(
            client,
            TOKEN,
            CHAT_ID,
            "hello",
            parse_mode="MarkdownV2",
            reply_to=7,
            reply_markup={"inline_keyboard": [[{"text": "OK", "callback_data": "OK"}]]},
        )

    assert route.called
    assert result["result"]["message_id"] == 9
    request = route.calls.last.request
    assert json.loads(request.content) == {
        "chat_id": CHAT_ID,
        "text": "hello",
        "parse_mode": "MarkdownV2",
        "reply_to_message_id": 7,
        "reply_markup": {"inline_keyboard": [[{"text": "OK", "callback_data": "OK"}]]},
    }


@pytest.mark.asyncio
@respx.mock
async def test_edit_message_text_uses_expected_url_and_payload() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/editMessageText").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})
    )

    async with httpx.AsyncClient() as client:
        result = await edit_message_text(client, TOKEN, CHAT_ID, 7, "updated")

    assert route.called
    assert result["ok"] is True
    request = route.calls.last.request
    assert json.loads(request.content) == {
        "chat_id": CHAT_ID,
        "message_id": 7,
        "text": "updated",
    }


@pytest.mark.asyncio
@respx.mock
async def test_edit_message_reply_markup_uses_expected_url_and_payload() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/editMessageReplyMarkup").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 7}})
    )

    async with httpx.AsyncClient() as client:
        result = await edit_message_reply_markup(
            client,
            TOKEN,
            CHAT_ID,
            7,
            {"inline_keyboard": []},
        )

    assert route.called
    assert result["ok"] is True
    request = route.calls.last.request
    assert json.loads(request.content) == {
        "chat_id": CHAT_ID,
        "message_id": 7,
        "reply_markup": {"inline_keyboard": []},
    }


@pytest.mark.asyncio
@respx.mock
async def test_answer_callback_query_uses_expected_url_and_payload() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/answerCallbackQuery").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": True})
    )

    async with httpx.AsyncClient() as client:
        result = await answer_callback_query(client, TOKEN, "callback-id", text="done")

    assert route.called
    assert result["result"] is True
    request = route.calls.last.request
    assert json.loads(request.content) == {
        "callback_query_id": "callback-id",
        "text": "done",
    }


@pytest.mark.asyncio
@respx.mock
async def test_send_photo_uses_form_payload_for_string_source() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/sendPhoto").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 3}})
    )

    async with httpx.AsyncClient() as client:
        result = await send_photo(client, TOKEN, CHAT_ID, "https://example.com/image.png")

    assert route.called
    assert result["result"]["message_id"] == 3
    request = route.calls.last.request
    assert request.content == b"chat_id=12345&photo=https%3A%2F%2Fexample.com%2Fimage.png"


@pytest.mark.asyncio
@respx.mock
async def test_send_document_uses_form_payload_for_string_source() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/sendDocument").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 4}})
    )

    async with httpx.AsyncClient() as client:
        result = await send_document(client, TOKEN, CHAT_ID, "document-file-id")

    assert route.called
    assert result["result"]["message_id"] == 4


@pytest.mark.asyncio
@respx.mock
async def test_send_audio_uses_form_payload_for_file_tuple() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/sendAudio").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 5}})
    )

    async with httpx.AsyncClient() as client:
        result = await send_audio(
            client,
            TOKEN,
            CHAT_ID,
            ("clip.mp3", b"abc", "audio/mpeg"),
        )

    assert route.called
    assert result["result"]["message_id"] == 5
    request = route.calls.last.request
    assert b'filename="clip.mp3"' in request.content


@pytest.mark.asyncio
@respx.mock
async def test_get_file_uses_expected_payload() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/getFile").mock(
        return_value=httpx.Response(
            200,
            json={"ok": True, "result": {"file_id": "file-1", "file_path": "docs/test.pdf"}},
        )
    )

    async with httpx.AsyncClient() as client:
        result = await get_file(client, TOKEN, "file-1")

    assert route.called
    assert result["result"]["file_path"] == "docs/test.pdf"
    request = route.calls.last.request
    assert json.loads(request.content) == {"file_id": "file-1"}


@pytest.mark.asyncio
@respx.mock
async def test_download_file_uses_file_base_url() -> None:
    route = respx.get(f"{BASE}/file/bot{TOKEN}/docs/test.pdf").mock(
        return_value=httpx.Response(200, content=b"pdf-bytes")
    )

    async with httpx.AsyncClient() as client:
        result = await download_file(client, TOKEN, "docs/test.pdf")

    assert route.called
    assert result == b"pdf-bytes"


@pytest.mark.asyncio
@respx.mock
async def test_http_status_error_propagates_for_4xx_responses() -> None:
    route = respx.post(f"{BASE}/bot{TOKEN}/sendMessage").mock(
        return_value=httpx.Response(401, json={"ok": False, "description": "Unauthorized"})
    )

    async with httpx.AsyncClient() as client:
        with pytest.raises(httpx.HTTPStatusError):
            await send_message(client, TOKEN, CHAT_ID, "hello")

    assert route.called
