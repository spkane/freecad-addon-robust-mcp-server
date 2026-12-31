"""Reduce a loopback model request to V5a counters without keeping client context."""

import json
from typing import Any


def request_metrics(body: bytes) -> dict[str, Any]:
    """Count visible FreeCAD definitions in a decoded Responses or Messages body."""
    request = json.loads(body)
    tools = list(request["tools"])
    for item in request.get("input", []):
        if item.get("type") == "tool_search_output":
            tools.extend(item["tools"])
    names: set[str] = set()
    for entry in tools:
        name = entry.get("name", "")
        if name == "mcp__freecad":
            names.update(tool["name"] for tool in entry.get("tools", []))
        elif name.startswith("mcp__freecad__"):
            names.add(name.removeprefix("mcp__freecad__"))
    return {
        "bytes": len(body),
        "schemas": len(names),
        "status_visible": "get_connection_status" in names,
    }
