from __future__ import annotations

import os
from typing import Any

from openai import AsyncOpenAI


def _extract_text(response: Any) -> str:
    if isinstance(response, str):
        return response

    text = getattr(response, "text", None)
    if isinstance(text, str):
        return text

    raise RuntimeError(
        "Error: voice transcription failed. Ask the user to resend or continue without transcript."
    )


async def transcribe_voice_bytes(
    audio_bytes: bytes,
    *,
    filename: str = "voice.ogg",
    mime_type: str = "audio/ogg",
) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Error: OPENAI_API_KEY is missing. Set it in .env before processing voice messages."
        )

    client = AsyncOpenAI(api_key=api_key)
    try:
        response = await client.audio.transcriptions.create(
            file=(filename, audio_bytes, mime_type),
            model="whisper-1",
            response_format="text",
        )
    except Exception as exc:  # pragma: no cover - network failures are mocked in tests
        raise RuntimeError(
            "Error: voice transcription failed. Ask the user to resend or continue without transcript."
        ) from exc

    text = _extract_text(response).strip()
    if not text:
        raise RuntimeError(
            "Error: voice transcription failed. Ask the user to resend or continue without transcript."
        )

    return text
