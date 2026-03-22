# Telegram MCP Server - Implementation Plan

This document is the initial plan for building `telegram-mcp` from scratch.
It is meant to guide implementation.

## Goal

Build a slim Python MCP server that lets an agent interact with one Telegram
chat through a small set of high-value tools.

The server should let an MCP agent:
- send text messages
- send media
- maintain one reusable progress message
- ask for explicit human approval with inline buttons

## Product Shape

### Scope

- Single Telegram bot
- Single configured Telegram chat
- HTTP-served MCP server using Streamable HTTP
- Stateless workflow model where the agent carries its own reusable IDs and cursors

### Non-goals

- Multi-user or multi-chat routing
- Generic inbound chat polling as a public MCP tool
- Voice transcription
- Webhook-first architecture
- Large framework abstractions beyond what FastMCP already provides

## Design Principles

### 1. Keep the MCP surface narrow.

The public tool set should stay small and action-oriented:
- `tg_send_message`
- `tg_send_media`
- `tg_request_approval`
- `tg_report_progress`

### 2. Keep workflow state with the agent.

The server should not own long-lived conversational state.

The agent should carry:
- the `message_id` returned by `tg_report_progress`
- the `next_offset` returned by `tg_request_approval`

### 3. Treat approval as the only inbound polling flow.

The only place the server should read Telegram updates is inside
`tg_request_approval`, where it needs to wait for an inline-button callback.

If normal chat messages arrive while approval is waiting, the tool should return
them as `buffered_messages` so the agent can decide what to do next.

### 4. Prefer structured results over plain strings.

Tool responses should be machine-readable by default.

Target shape:
- success: `{"ok": true, ...}`
- failure: `{"ok": false, "error": "..."}`

### 5. Optimize for clarity over completeness.

This server should be understandable by a junior engineer without digging
through hidden framework behavior or unnecessary helper layers.

## Proposed Architecture

```text
Telegram user
    <-> Telegram Bot API
    <-> telegram_mcp/client/telegram.py
    <-> FastMCP server
    <-> MCP client / agent
```

Internal approval flow:

```text
tg_request_approval(...)
    -> send approval prompt with inline keyboard
    -> poll getUpdates for callback_query + message
    -> if callback matches this prompt:
         acknowledge tap
         disable buttons
         return answer + next_offset + buffered_messages
    -> if normal chat message arrives:
         normalize it
         append to buffered_messages
    -> if timeout:
         return answer="timeout" + next_offset + buffered_messages
```

## Proposed Project Structure

```text
telegram-mcp/
├── src/
│   └── telegram_mcp/
│       ├── __init__.py
│       ├── server.py
│       ├── tools/
│       │   ├── __init__.py
│       │   ├── send.py
│       │   ├── approval.py
│       │   └── progress.py
│       ├── client/
│       │   ├── __init__.py
│       │   └── telegram.py
│       ├── inbound.py
│       ├── models.py
│       └── errors.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_client.py
│   ├── test_send.py
│   ├── test_progress.py
│   ├── test_approval.py
│   ├── test_inbound.py
│   └── test_contracts.py
├── pyproject.toml
├── .env.example
├── .python-version
├── uv.lock
└── README.md
```

## Technical Choices

### Language and Runtime

- Python 3.11+
- `uv` for package management
- `mcp[cli]` for FastMCP server support

### Core Libraries

- `httpx` for Telegram Bot API requests
- `pydantic` for input and output validation
- `python-dotenv` for local environment loading

### Test Stack

- `pytest`
- `pytest-asyncio`
- `respx`

### Transport

- Streamable HTTP
- `stateless_http=True`
- `json_response=True`

## Environment Model

Required environment variables:

```bash
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

Planned behavior:
- fail fast if `TELEGRAM_BOT_TOKEN` is missing
- fail fast if `TELEGRAM_CHAT_ID` is missing
- reject approval polling when a webhook is configured

## Planned Module Responsibilities

### `server.py`

Responsibilities:
- load environment variables
- validate required settings
- create the `FastMCP` instance
- create one shared `httpx.AsyncClient` in lifespan
- import tool modules so they register themselves
- expose `main()`

### `client/telegram.py`

Responsibilities:
- hold all raw Telegram Bot API calls
- centralize HTTP request logic
- keep Telegram-specific payload handling out of tool modules

Expected methods:
- `get_updates`
- `send_message`
- `edit_message_text`
- `edit_message_reply_markup`
- `send_photo`
- `send_document`
- `send_audio`
- `answer_callback_query`
- `get_file`
- `download_file`
- `get_webhook_info`

### `tools/send.py`

Responsibilities:
- define `tg_send_message`
- define `tg_send_media`
- validate message and media inputs
- detect path vs URL vs Telegram `file_id`
- return structured results

### `tools/progress.py`

Responsibilities:
- define `tg_report_progress`
- create a progress message when `message_id=None`
- edit an existing progress message when `message_id` is provided

### `tools/approval.py`

Responsibilities:
- define `tg_request_approval`
- send inline approval prompts
- wait for callback queries
- collect any normal messages seen during that wait into `buffered_messages`
- return `next_offset` so the agent can chain approval calls safely

### `inbound.py`

Responsibilities:
- support `tg_request_approval`
- normalize buffered inbound Telegram messages
- apply file download and inline rules
- reject unsupported message types with explicit payloads

This is an internal helper module, not a public MCP tool.

### `models.py`

Responsibilities:
- input models for all tools
- output models for all tools
- enums for parse mode, media type, and response detail level
- shared structured error result model

### `errors.py`

Responsibilities:
- convert low-level exceptions into short actionable error messages
- keep Telegram-specific troubleshooting text in one place

## Planned Public Tool Contracts

### `tg_send_message`

```text
Input:
  text                 str
  parse_mode           plain | markdown_v2
  reply_to_message_id  int | None

Success:
  {"ok": true, "message_id": 1044, "status": "sent"}

Failure:
  {"ok": false, "error": "..."}
```

### `tg_send_media`

```text
Input:
  media_type           photo | document | audio
  source               str
  caption              str | None
  reply_to_message_id  int | None

Success:
  {
    "ok": true,
    "message_id": 1045,
    "status": "sent",
    "media_type": "photo"
  }

Failure:
  {"ok": false, "error": "..."}
```

`source` should support:
- local file path
- public URL
- Telegram `file_id`

### `tg_report_progress`

```text
Input:
  text        str
  message_id  int | None

Success:
  {"ok": true, "message_id": 1046, "action": "created"}
  {"ok": true, "message_id": 1046, "action": "edited"}

Failure:
  {"ok": false, "error": "..."}
```

Usage expectation:
- first call with `message_id=None`
- store the returned `message_id`
- reuse it for future progress updates

### `tg_request_approval`

```text
Input:
  question         str
  options          list[str]
  offset           int | None
  timeout          int
  response_format  concise | detailed

Success:
  {
    "ok": true,
    "answer": "Yes",
    "message_id": 1048,
    "next_offset": 1051,
    "buffered_messages": []
  }

Timeout:
  {
    "ok": true,
    "answer": "timeout",
    "message_id": 1048,
    "next_offset": 1051,
    "buffered_messages": []
  }

Failure:
  {"ok": false, "error": "..."}
```

Detailed mode should additionally include:
- callback metadata
- detailed buffered message metadata

## Planned Buffered Message Rules

Only `tg_request_approval` should use these rules.

### Text

- return plain text directly

### Photos and Documents

- return metadata such as `file_id`, `mime_type`, `size_bytes`, `caption`, and filename
- inline `content_base64` only when files are below a defined inline cap

### Unsupported Types

- return an explicit unsupported payload
- do not add voice transcription in the initial version

### Limits

- respect Telegram's bot download limits
- use a smaller inline cap to avoid oversized MCP payloads

## Planned Error Style

Errors should be:
- short
- actionable
- specific enough for an agent to recover

Target payload:

```json
{
  "ok": false,
  "error": "Error: BOT_TOKEN is invalid. Check TELEGRAM_BOT_TOKEN in .env and restart."
}
```

Representative failures:
- missing bot token
- missing chat ID
- webhook configured while approval polling
- invalid reply target
- invalid file path
- progress message not found
- approval timeout validation failure

## Implementation Phases

### Phase 1 - Scaffold

- create project layout
- add `pyproject.toml`
- configure `uv`
- start a minimal FastMCP server

Goal:
- `uv run telegram-mcp` starts successfully

### Phase 2 - Shared Infrastructure

- implement settings loading
- add shared `httpx.AsyncClient`
- build Telegram API wrapper
- add error-formatting helpers

Goal:
- raw Telegram send/edit/update calls can be tested in isolation

### Phase 3 - Outbound Tools

- implement `tg_send_message`
- implement `tg_send_media`
- implement `tg_report_progress`

Goal:
- agent can send messages and manage one progress message

### Phase 4 - Approval Flow

- implement `tg_request_approval`
- add callback handling
- return `next_offset` and `buffered_messages`

Goal:
- approval works end to end with one blocking tool call

### Phase 5 - Internal Inbound Normalization

- implement `inbound.py`
- normalize buffered text and supported media
- add webhook guard

Goal:
- approval returns safe structured buffered messages

### Phase 6 - Contract Hardening

- convert tool outputs to typed structured models
- verify MCP schemas
- tighten docs and error behavior

Goal:
- tools expose stable MCP-friendly contracts

### Phase 7 - Docs and Manual Validation

- write README
- verify with MCP Inspector
- test against a real Telegram chat

Goal:
- server is usable by an external MCP client with minimal setup

## Testing Plan

### Unit and Tool Tests

Cover:
- Telegram client request/response handling
- model validation
- send-message behavior
- send-media routing
- progress create/edit behavior
- approval success and timeout behavior
- inbound normalization for buffered messages
- MCP contract/schema behavior

### Manual Checks

- connect with MCP Inspector
- send a Telegram message from the agent
- send a document from the agent
- create and update one progress message
- complete one approval flow through Telegram buttons

## Initial Connection Target

Run:

```bash
uv sync
uv run telegram-mcp
```

Client connection target:

```json
{
  "mcpServers": {
    "telegram": {
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

## Key Decisions To Preserve

- Keep the server single-chat.
- Keep the public tool surface to four tools.
- Keep workflow state with the agent.
- Keep approval as the only polling-based inbound path.
- Keep the first version slim by excluding transcription.
