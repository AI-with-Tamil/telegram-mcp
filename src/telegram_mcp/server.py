"""server.py

Purpose:
    Initialize the FastMCP server and shared Telegram runtime context.

Depends on:
    - dotenv.load_dotenv
    - httpx.AsyncClient
    - mcp.server.fastmcp.FastMCP

Do not import from:
    - tests
    - client modules
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import cache
import os

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP


@dataclass(frozen=True)
class ServerSettings:
    """Owns validated environment-backed server configuration.

    Responsible for:
        - Loading the Telegram bot token from the process environment
        - Loading the single-chat identifier used by the server
        - Preserving validated settings for reuse during app lifespan

    Never:
        - Creates network clients
        - Reads Telegram updates
        - Registers MCP tools
    """

    bot_token: str
    chat_id: str


@dataclass(frozen=True)
class TelegramServerContext:
    """Owns request-scoped infrastructure shared by Telegram MCP tools.

    Responsible for:
        - Holding the shared httpx async client
        - Exposing validated Telegram credentials to tool handlers

    Never:
        - Mutates server settings
        - Performs tool-specific business logic
    """

    http_client: httpx.AsyncClient
    bot_token: str
    chat_id: str


@cache
def get_server_settings() -> ServerSettings:
    """Load and validate environment-backed server settings.

    Returns:
        ServerSettings with the configured Telegram bot token and chat ID.

    Raises:
        RuntimeError: If TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is missing.

    Note:
        Cached after the first successful load. Safe to call repeatedly.
    """

    load_dotenv()

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        raise RuntimeError(
            "Error: TELEGRAM_BOT_TOKEN is missing. Set it in .env and restart the server."
        )

    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not chat_id:
        raise RuntimeError(
            "Error: TELEGRAM_CHAT_ID is missing. "
            "Set it in .env — this server is single-chat by design."
        )

    return ServerSettings(bot_token=bot_token, chat_id=chat_id)


@asynccontextmanager
async def app_lifespan(server: FastMCP) -> AsyncIterator[TelegramServerContext]:
    """Create the shared async client and validated Telegram runtime context."""

    del server
    settings = get_server_settings()

    async with httpx.AsyncClient(timeout=30.0) as http_client:
        yield TelegramServerContext(
            http_client=http_client,
            bot_token=settings.bot_token,
            chat_id=settings.chat_id,
        )


mcp = FastMCP(
    "telegram_mcp",
    lifespan=app_lifespan,
    stateless_http=True,
    json_response=True,
    port=8000,
    instructions="""
You are connected to a Telegram bot that bridges you to a human.

Rules:
1. Always store and reuse message_id returned by tg_report_progress.
2. Always handle all outcomes from tg_request_approval:
   a selected option, 'timeout', and any buffered_messages.
3. If you call tg_request_approval again after a previous approval flow,
   pass forward its next_offset.
4. Process buffered_messages before continuing.
5. Use response_format='detailed' only when you need IDs for follow-up calls.
    """.strip(),
)

# Tool modules register themselves onto mcp when imported.
import telegram_mcp.tools.send  # noqa: E402, F401
import telegram_mcp.tools.approval  # noqa: E402, F401
import telegram_mcp.tools.progress  # noqa: E402, F401


def main() -> None:
    """Run the Telegram MCP server over streamable HTTP."""

    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
