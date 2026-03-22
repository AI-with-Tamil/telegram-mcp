from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Callable

import httpx
import pytest
import pytest_asyncio

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-bot-token")
os.environ.setdefault("TELEGRAM_CHAT_ID", "12345")

from telegram_mcp.server import TelegramServerContext


@pytest_asyncio.fixture
async def telegram_server_context() -> TelegramServerContext:
    yield TelegramServerContext(
        http_client=object(),  # type: ignore[arg-type]
        bot_token="test-bot-token",
        chat_id="12345",
    )


@pytest.fixture
def app_context(telegram_server_context: TelegramServerContext) -> TelegramServerContext:
    return telegram_server_context


@pytest.fixture
def tool_ctx(telegram_server_context: TelegramServerContext) -> SimpleNamespace:
    return SimpleNamespace(
        request_context=SimpleNamespace(
            lifespan_context=telegram_server_context,
            session=SimpleNamespace(client_params=None),
        )
    )


@pytest.fixture
def make_tool_ctx(
    telegram_server_context: TelegramServerContext,
) -> Callable[[object], SimpleNamespace]:
    def factory(session: object) -> SimpleNamespace:
        return SimpleNamespace(
            request_context=SimpleNamespace(
                lifespan_context=telegram_server_context,
                session=session,
            )
        )

    return factory


@pytest.fixture
def make_http_status_error() -> Callable[[int, str], httpx.HTTPStatusError]:
    def factory(status_code: int, text: str) -> httpx.HTTPStatusError:
        request = httpx.Request("POST", "https://api.telegram.org/test")
        response = httpx.Response(status_code, request=request, text=text)
        return httpx.HTTPStatusError(
            f"HTTP {status_code}",
            request=request,
            response=response,
        )

    return factory
