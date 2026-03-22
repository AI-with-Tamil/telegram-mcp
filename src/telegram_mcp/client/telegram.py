"""telegram.py

Purpose:
    Encapsulate raw Telegram Bot API HTTP calls behind typed async helpers.

Depends on:
    - httpx.AsyncClient

Do not import from:
    - MCP tool modules
    - tests
"""

from __future__ import annotations

from os import PathLike
from typing import Any

import httpx

TELEGRAM_API_URL_TEMPLATE: str = "https://api.telegram.org/bot{token}/{method}"
TELEGRAM_FILE_URL_TEMPLATE: str = "https://api.telegram.org/file/bot{token}/{file_path}"
UploadSource = str | tuple[str, bytes | PathLike[str] | Any, str | None]


def _method_url(token: str, method: str) -> str:
    return TELEGRAM_API_URL_TEMPLATE.format(token=token, method=method)


def _compact_payload(**kwargs: Any) -> dict[str, Any]:
    return {key: value for key, value in kwargs.items() if value is not None}


async def _post_json(
    client: httpx.AsyncClient,
    token: str,
    method: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = _method_url(token, method)
    if payload is None:
        response = await client.post(url)
    else:
        response = await client.post(url, json=payload)
    response.raise_for_status()
    return response.json()


async def _post_form(
    client: httpx.AsyncClient,
    token: str,
    method: str,
    form_fields: dict[str, Any] | None = None,
    files: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response = await client.post(
        _method_url(token, method),
        data=form_fields,
        files=files,
    )
    response.raise_for_status()
    return response.json()


async def get_webhook_info(
    client: httpx.AsyncClient,
    token: str,
) -> dict[str, Any]:
    return await _post_json(client, token, "getWebhookInfo")


async def delete_webhook(
    client: httpx.AsyncClient,
    token: str,
) -> dict[str, Any]:
    return await _post_json(client, token, "deleteWebhook")


async def get_updates(
    client: httpx.AsyncClient,
    token: str,
    offset: int | None,
    limit: int,
    timeout: int,
    allowed_updates: list[str] | None = None,
) -> dict[str, Any]:
    payload = _compact_payload(
        offset=offset,
        limit=limit,
        timeout=timeout,
        allowed_updates=allowed_updates,
    )
    return await _post_json(client, token, "getUpdates", payload)


async def send_message(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    text: str,
    parse_mode: str | None = None,
    reply_to: int | None = None,
    reply_markup: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = _compact_payload(
        chat_id=chat_id,
        text=text,
        parse_mode=parse_mode,
        reply_to_message_id=reply_to,
        reply_markup=reply_markup,
    )
    return await _post_json(client, token, "sendMessage", payload)


async def edit_message_text(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    message_id: int,
    text: str,
) -> dict[str, Any]:
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
    }
    return await _post_json(client, token, "editMessageText", payload)


async def edit_message_reply_markup(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    message_id: int,
    reply_markup: dict[str, Any] | None,
) -> dict[str, Any]:
    payload = _compact_payload(
        chat_id=chat_id,
        message_id=message_id,
        reply_markup=reply_markup,
    )
    return await _post_json(client, token, "editMessageReplyMarkup", payload)


async def _send_media(
    client: httpx.AsyncClient,
    token: str,
    method: str,
    media_field: str,
    chat_id: str,
    source: UploadSource,
    caption: str | None = None,
    reply_to: int | None = None,
) -> dict[str, Any]:
    form_fields = _compact_payload(
        chat_id=chat_id,
        caption=caption,
        reply_to_message_id=reply_to,
    )

    if isinstance(source, str):
        form_fields[media_field] = source
        return await _post_form(client, token, method, form_fields=form_fields)

    files = {media_field: source}
    return await _post_form(client, token, method, form_fields=form_fields, files=files)


async def send_photo(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    source: UploadSource,
    caption: str | None = None,
    reply_to: int | None = None,
) -> dict[str, Any]:
    return await _send_media(
        client,
        token,
        "sendPhoto",
        "photo",
        chat_id,
        source,
        caption=caption,
        reply_to=reply_to,
    )


async def send_document(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    source: UploadSource,
    caption: str | None = None,
    reply_to: int | None = None,
) -> dict[str, Any]:
    return await _send_media(
        client,
        token,
        "sendDocument",
        "document",
        chat_id,
        source,
        caption=caption,
        reply_to=reply_to,
    )


async def send_audio(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str,
    source: UploadSource,
    caption: str | None = None,
    reply_to: int | None = None,
) -> dict[str, Any]:
    return await _send_media(
        client,
        token,
        "sendAudio",
        "audio",
        chat_id,
        source,
        caption=caption,
        reply_to=reply_to,
    )


async def answer_callback_query(
    client: httpx.AsyncClient,
    token: str,
    callback_query_id: str,
    text: str | None = None,
) -> dict[str, Any]:
    payload = _compact_payload(
        callback_query_id=callback_query_id,
        text=text,
    )
    return await _post_json(client, token, "answerCallbackQuery", payload)


async def get_file(
    client: httpx.AsyncClient,
    token: str,
    file_id: str,
) -> dict[str, Any]:
    payload = {"file_id": file_id}
    return await _post_json(client, token, "getFile", payload)


async def download_file(
    client: httpx.AsyncClient,
    token: str,
    file_path: str,
) -> bytes:
    response = await client.get(
        TELEGRAM_FILE_URL_TEMPLATE.format(token=token, file_path=file_path)
    )
    response.raise_for_status()
    return response.content
