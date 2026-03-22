from __future__ import annotations

from mcp.server.fastmcp.tools.base import Tool

from telegram_mcp.tools.approval import tg_request_approval
from telegram_mcp.tools.progress import tg_report_progress
from telegram_mcp.tools.send import tg_send_media, tg_send_message


def test_public_tool_output_schemas_are_structured() -> None:
    tool_schemas = {
        "tg_send_message": Tool.from_function(tg_send_message).output_schema,
        "tg_send_media": Tool.from_function(tg_send_media).output_schema,
        "tg_report_progress": Tool.from_function(tg_report_progress).output_schema,
        "tg_request_approval": Tool.from_function(tg_request_approval).output_schema,
    }

    for tool_name, output_schema in tool_schemas.items():
        result_schema = output_schema["properties"]["result"]
        assert "string" not in str(result_schema), tool_name
        assert "$defs" in output_schema, tool_name


def test_request_approval_schema_accepts_array_or_string_options() -> None:
    parameter_schema = Tool.from_function(tg_request_approval).parameters
    options_variants = parameter_schema["properties"]["options"]["anyOf"]

    assert {"type": "string"} in options_variants
    assert {"items": {"type": "string"}, "type": "array"} in options_variants
