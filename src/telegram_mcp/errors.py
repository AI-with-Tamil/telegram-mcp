"""errors.py

Purpose:
    Centralize actionable error formatting and shared Telegram file limits.

Depends on:
    - httpx exception types

Do not import from:
    - tool modules
"""

from __future__ import annotations

import httpx

# Maximum file size that will be inlined into buffered approval payloads.
INLINE_CAP: int = 5_000_000

# Telegram's documented limit for bot-side file downloads.
TELEGRAM_LIMIT: int = 20_000_000


def format_tool_error(error: Exception, *, context: str = "") -> str:
    """Convert low-level exceptions into actionable tool-facing messages.

    Args:
        error: Original exception raised by the client or tool helper.
        context: Optional recovery guidance appended to the formatted message.

    Returns:
        A single actionable sentence suitable for a tool response.

    Note:
        Preserves existing `Error:` RuntimeError messages verbatim.
    """

    context_suffix = f" {context.strip()}".rstrip() if context else ""

    if isinstance(error, RuntimeError) and str(error).startswith("Error:"):
        return str(error)

    if isinstance(error, httpx.HTTPStatusError):
        status_code = error.response.status_code
        if status_code == 400:
            return (
                f"Error: Bad request — {error.response.text}. "
                f"Check parameters.{context_suffix}"
            )
        if status_code in {401, 404}:
            return (
                "Error: BOT_TOKEN is invalid. "
                "Check TELEGRAM_BOT_TOKEN in .env and restart."
            )
        if status_code == 403:
            return (
                "Error: Bot cannot send to this chat. "
                "Ensure the user has started the bot."
            )
        if status_code == 429:
            return "Error: Telegram rate limit hit. Wait a few seconds and retry."
        return f"Error: Telegram API returned {status_code}.{context_suffix}"

    if isinstance(error, httpx.TimeoutException):
        return "Error: Request to Telegram timed out. Check your network and retry."

    if isinstance(error, FileNotFoundError):
        return (
            f"Error: File not found at {error.filename}. "
            "Verify the path before calling."
        )

    return (
        "Error: Unexpected error — "
        f"{type(error).__name__}: {error}.{context_suffix}"
    )
