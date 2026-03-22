# telegram-mcp

`telegram-mcp` is a FastMCP server that lets an MCP agent send messages, media, progress updates, and approval prompts into one Telegram chat over streamable HTTP.

It is intentionally single-chat and stateless:
- Telegram credentials live in `.env`
- the agent owns any long-lived `message_id` it wants to reuse
- if the agent uses approval flows, it owns `next_offset`

## Prerequisites

1. Create a Telegram bot with BotFather and start a chat with it.
2. If you plan to use `tg_request_approval`, ensure the bot is using polling, not webhooks.
3. Create `telegram-mcp/.env` with:

```bash
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Notes:
- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are required at startup.
- If a webhook is configured, `tg_request_approval` returns:
  `Error: getUpdates cannot be used while a webhook is configured. Delete the webhook or switch architectures.`

## Install And Run

```bash
uv sync
uv run telegram-mcp
```

The server listens on `http://127.0.0.1:8000/mcp`.

## Claude Desktop

Add this MCP entry:

```json
{
  "mcpServers": {
    "telegram": {
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

Restart Claude Desktop after updating the config.

## Tools

### `tg_send_message`

Sends text to the configured chat.

Example input:

```json
{
  "text": "received your message",
  "parse_mode": "plain",
  "reply_to_message_id": null
}
```

Example output:

```json
{
  "ok": true,
  "message_id": 51,
  "status": "sent"
}
```

Rules:
- plain text omits Telegram `parse_mode`
- `markdown_v2` maps to Telegram `MarkdownV2`
- validation and Telegram failures return `{"ok": false, "error": "..." }`

### `tg_send_media`

Sends a photo, document, or audio item.

Example input:

```json
{
  "media_type": "photo",
  "source": "/absolute/path/to/image.png",
  "caption": "diagram",
  "reply_to_message_id": null
}
```

Example output:

```json
{
  "ok": true,
  "message_id": 52,
  "status": "sent",
  "media_type": "photo"
}
```

`source` may be:
- a local file path, uploaded as multipart
- a public URL
- an existing Telegram `file_id`

### `tg_report_progress`

Creates or edits one progress message in place.

Example input:

```json
{
  "text": "step 2",
  "message_id": 52
}
```

Example output:

```json
{
  "ok": true,
  "message_id": 52,
  "action": "edited"
}
```

Pattern:
1. call once with `message_id=null`
2. store the returned `message_id`
3. reuse it for later updates

### `tg_request_approval`

Sends an inline-keyboard approval prompt and polls until a matching callback is received or the timeout expires.

Example input:

```json
{
  "question": "confirm deployment?",
  "options": ["Yes", "No"],
  "offset": 1043,
  "timeout": 120,
  "response_format": "concise"
}
```

Example output:

```json
{
  "ok": true,
  "answer": "Yes",
  "message_id": 1048,
  "next_offset": 1051,
  "buffered_messages": []
}
```

Important contract:
- prefer `options` as a JSON array, but comma-delimited strings are also accepted for
  clients that flatten arrays
- `next_offset` should be stored by the agent when chaining approval calls
- normal chat messages received while waiting are returned in `buffered_messages`
- voice messages in `buffered_messages` are returned as `unsupported`
- timeout returns `"answer": "timeout"`
- `response_format="detailed"` also includes `callback_query_id`, `chosen_option`, and message metadata inside each buffered item

## Error Style

Tool failures are returned as structured error payloads:

```json
{
  "ok": false,
  "error": "Error: BOT_TOKEN is invalid. Check TELEGRAM_BOT_TOKEN in .env and restart."
}
```

## Testing

Run the automated suite with:

```bash
uv run pytest
```

This repo includes coverage for:
- raw Telegram client methods with `respx`
- send and media tool flows
- inbound normalization for buffered text, image, document, and unsupported voice messages
- progress create/edit behavior
- approval success and timeout flows

## Notes

- The installed MCP Python SDK in this project uses the transport string `streamable-http`.
- The server binds to `127.0.0.1:8000` by default and exposes the MCP endpoint at `/mcp`.
