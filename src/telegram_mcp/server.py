from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
import os

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

if not BOT_TOKEN:
    raise RuntimeError(
        "Error: TELEGRAM_BOT_TOKEN is missing. Set it in .env and restart the server."
    )
if not CHAT_ID:
    raise RuntimeError(
        "Error: TELEGRAM_CHAT_ID is missing. "
        "Set it in .env — this server is single-chat by design."
    )


@dataclass
class AppContext:
    http: httpx.AsyncClient
    bot_token: str
    chat_id: str


@asynccontextmanager
async def app_lifespan(server: FastMCP) -> AsyncIterator[AppContext]:
    del server
    async with httpx.AsyncClient(timeout=30.0) as client:
        yield AppContext(
            http=client,
            bot_token=BOT_TOKEN,
            chat_id=CHAT_ID,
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
1. Treat next_offset as the single source of truth for Telegram updates.
   Always pass it into tg_receive_input and tg_request_approval.
2. Always store and reuse message_id returned by tg_report_progress.
3. Always handle all outcomes from tg_request_approval:
   a selected option, 'timeout', and any buffered_messages.
4. Process buffered_messages before continuing your normal receive loop.
5. Use response_format='detailed' only when you need IDs for follow-up calls.
    """.strip(),
)

# Tool modules register themselves onto mcp when imported.
import telegram_mcp.tools.receive  # noqa: E402, F401
import telegram_mcp.tools.send  # noqa: E402, F401
import telegram_mcp.tools.approval  # noqa: E402, F401
import telegram_mcp.tools.progress  # noqa: E402, F401


def main() -> None:
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
