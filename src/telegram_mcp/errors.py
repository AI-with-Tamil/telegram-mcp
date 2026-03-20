from __future__ import annotations

import httpx

INLINE_CAP = 5_000_000
TELEGRAM_LIMIT = 20_000_000


def format_error(e: Exception, context: str = "") -> str:
    suffix = f" {context.strip()}".rstrip() if context else ""

    if isinstance(e, RuntimeError) and str(e).startswith("Error:"):
        return str(e)

    if isinstance(e, httpx.HTTPStatusError):
        status_code = e.response.status_code
        if status_code == 400:
            return (
                f"Error: Bad request — {e.response.text}. "
                f"Check parameters.{suffix}"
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
        return f"Error: Telegram API returned {status_code}.{suffix}"

    if isinstance(e, httpx.TimeoutException):
        return "Error: Request to Telegram timed out. Check your network and retry."

    if isinstance(e, FileNotFoundError):
        return (
            f"Error: File not found at {e.filename}. "
            "Verify the path before calling."
        )

    return f"Error: Unexpected error — {type(e).__name__}: {e}.{suffix}"
