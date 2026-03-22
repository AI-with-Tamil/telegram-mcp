from __future__ import annotations

from pathlib import Path

import pytest

from telegram_mcp.models import MediaType, ParseMode, SendMediaParams, SendMessageParams
from telegram_mcp.tools import send as send_tools


@pytest.mark.asyncio
async def test_send_message_plain_text_returns_message_id(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_send_message(
        http,
        token: str,
        chat_id: str,
        text: str,
        parse_mode: str | None = None,
        reply_to: int | None = None,
        reply_markup=None,
    ) -> dict:
        assert http is app_context.http_client
        assert token == app_context.bot_token
        assert chat_id == app_context.chat_id
        assert text == "hello"
        assert parse_mode is None
        assert reply_to is None
        assert reply_markup is None
        return {"result": {"message_id": 11}}

    monkeypatch.setattr(send_tools.telegram_api, "send_message", fake_send_message)

    result = await send_tools.run_send_message(
        SendMessageParams(text="hello", parse_mode=ParseMode.PLAIN),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 11,
        "status": "sent",
    }


@pytest.mark.asyncio
async def test_send_message_rejects_overlong_text() -> None:
    result = await send_tools.tg_send_message("x" * 4097)
    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": "Error: text exceeds 4096 characters. Split the message or summarize it.",
    }


@pytest.mark.asyncio
async def test_send_message_plain_parse_mode_omits_parse_mode(
    monkeypatch: pytest.MonkeyPatch,
    tool_ctx,
) -> None:
    async def fake_send_message(
        http,
        token: str,
        chat_id: str,
        text: str,
        parse_mode: str | None = None,
        reply_to: int | None = None,
        reply_markup=None,
    ) -> dict:
        assert parse_mode is None
        return {"result": {"message_id": 21}}

    monkeypatch.setattr(send_tools.telegram_api, "send_message", fake_send_message)

    result = await send_tools.tg_send_message(
        "plain message",
        parse_mode=ParseMode.PLAIN,
        ctx=tool_ctx,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 21,
        "status": "sent",
    }


@pytest.mark.asyncio
async def test_send_message_invalid_bot_token_returns_actionable_error(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
    make_http_status_error,
) -> None:
    async def fake_send_message(
        http,
        token: str,
        chat_id: str,
        text: str,
        parse_mode: str | None = None,
        reply_to: int | None = None,
        reply_markup=None,
    ) -> dict:
        raise make_http_status_error(404, "Not Found")

    monkeypatch.setattr(send_tools.telegram_api, "send_message", fake_send_message)

    result = await send_tools.run_send_message(
        SendMessageParams(text="hello"),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": "Error: BOT_TOKEN is invalid. Check TELEGRAM_BOT_TOKEN in .env and restart.",
    }


@pytest.mark.asyncio
async def test_send_media_photo_uses_file_tuple_for_local_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    app_context,
) -> None:
    image_path = tmp_path / "image.png"
    image_path.write_bytes(b"png-bytes")

    async def fake_send_photo(
        http,
        token: str,
        chat_id: str,
        source,
        caption: str | None = None,
        reply_to: int | None = None,
    ) -> dict:
        assert source[0] == "image.png"
        assert source[1].read() == b"png-bytes"
        assert source[2] == "image/png"
        return {"result": {"message_id": 31}}

    monkeypatch.setattr(send_tools.telegram_api, "send_photo", fake_send_photo)

    result = await send_tools.run_send_media(
        SendMediaParams(media_type=MediaType.PHOTO, source=str(image_path)),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 31,
        "status": "sent",
        "media_type": "photo",
    }


@pytest.mark.asyncio
async def test_send_media_document_uses_url_source(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_send_document(
        http,
        token: str,
        chat_id: str,
        source,
        caption: str | None = None,
        reply_to: int | None = None,
    ) -> dict:
        assert source == "https://example.com/file.pdf"
        return {"result": {"message_id": 32}}

    monkeypatch.setattr(send_tools.telegram_api, "send_document", fake_send_document)

    result = await send_tools.run_send_media(
        SendMediaParams(
            media_type=MediaType.DOCUMENT,
            source="https://example.com/file.pdf",
        ),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 32,
        "status": "sent",
        "media_type": "document",
    }


@pytest.mark.asyncio
async def test_send_media_audio_uses_file_id_source(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_send_audio(
        http,
        token: str,
        chat_id: str,
        source,
        caption: str | None = None,
        reply_to: int | None = None,
    ) -> dict:
        assert source == "audio-file-id"
        return {"result": {"message_id": 33}}

    monkeypatch.setattr(send_tools.telegram_api, "send_audio", fake_send_audio)

    result = await send_tools.run_send_media(
        SendMediaParams(media_type=MediaType.AUDIO, source="audio-file-id"),
        app_context,
    )

    assert result.model_dump(mode="json") == {
        "ok": True,
        "message_id": 33,
        "status": "sent",
        "media_type": "audio",
    }


@pytest.mark.asyncio
async def test_send_media_returns_actionable_error_for_missing_local_file(
    tool_ctx,
) -> None:
    result = await send_tools.tg_send_media(
        media_type=MediaType.PHOTO,
        source="./does-not-exist.png",
        ctx=tool_ctx,
    )

    assert result.model_dump(mode="json") == {
        "ok": False,
        "error": "Error: File not found at ./does-not-exist.png. Verify the path before calling.",
    }
