from __future__ import annotations

import base64

import pytest

from telegram_mcp.errors import TELEGRAM_LIMIT
from telegram_mcp.inbound import normalize_message
from telegram_mcp.models import ResponseFormat


@pytest.mark.asyncio
async def test_normalize_message_detailed_text_includes_metadata(
    app_context,
) -> None:
    result = await normalize_message(
        {
            "message_id": 77,
            "chat": {"id": 12345},
            "from": {"id": 1, "first_name": "Taylor", "username": "taylor"},
            "date": 1700000123,
            "text": "details",
        },
        server_context=app_context,
        response_format=ResponseFormat.DETAILED,
        update_id=200,
    )

    assert result == {
        "type": "text",
        "text": "details",
        "update_id": 200,
        "message_id": 77,
        "chat_id": 12345,
        "from": {
            "id": 1,
            "is_bot": None,
            "first_name": "Taylor",
            "username": "taylor",
        },
        "timestamp": 1700000123,
    }


@pytest.mark.asyncio
async def test_normalize_message_image_inlines_small_file_content(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_get_file(http, token: str, file_id: str) -> dict:
        assert file_id == "image-1"
        return {"result": {"file_path": "photos/image.jpg", "file_size": 256}}

    async def fake_download_file(http, token: str, file_path: str) -> bytes:
        assert file_path == "photos/image.jpg"
        return b"image-bytes"

    from telegram_mcp import inbound as inbound_tools

    monkeypatch.setattr(inbound_tools.telegram_api, "get_file", fake_get_file)
    monkeypatch.setattr(inbound_tools.telegram_api, "download_file", fake_download_file)

    result = await normalize_message(
        {
            "message_id": 44,
            "chat": {"id": 12345},
            "date": 1700001000,
            "caption": "diagram",
            "photo": [
                {"file_id": "image-1", "file_size": 256},
            ],
        },
        server_context=app_context,
        response_format=ResponseFormat.CONCISE,
        update_id=300,
    )

    assert result == {
        "type": "image",
        "file_id": "image-1",
        "mime_type": "image/jpeg",
        "size_bytes": 256,
        "caption": "diagram",
        "inlined": True,
        "content_base64": base64.b64encode(b"image-bytes").decode("ascii"),
    }


@pytest.mark.asyncio
async def test_normalize_message_marks_voice_as_unsupported(
    app_context,
) -> None:
    result = await normalize_message(
        {
            "message_id": 47,
            "chat": {"id": 12345},
            "date": 1700001003,
            "voice": {
                "file_id": "voice-1",
                "duration": 4,
                "file_size": 1024,
            },
        },
        server_context=app_context,
        response_format=ResponseFormat.CONCISE,
        update_id=600,
    )

    assert result == {
        "type": "unsupported",
        "text": "Unsupported Telegram message type.",
    }


@pytest.mark.asyncio
async def test_normalize_message_rejects_files_over_telegram_download_limit(
    monkeypatch: pytest.MonkeyPatch,
    app_context,
) -> None:
    async def fake_get_file(http, token: str, file_id: str) -> dict:
        return {
            "result": {
                "file_path": "docs/big.pdf",
                "file_size": TELEGRAM_LIMIT + 1,
            }
        }

    from telegram_mcp import inbound as inbound_tools

    monkeypatch.setattr(inbound_tools.telegram_api, "get_file", fake_get_file)

    with pytest.raises(RuntimeError, match="20 MB download limit"):
        await normalize_message(
            {
                "message_id": 46,
                "chat": {"id": 12345},
                "date": 1700001002,
                "document": {
                    "file_id": "doc-2",
                    "file_name": "big.pdf",
                "mime_type": "application/pdf",
                "file_size": TELEGRAM_LIMIT - 1,
            },
        },
        server_context=app_context,
        response_format=ResponseFormat.CONCISE,
        update_id=500,
    )
