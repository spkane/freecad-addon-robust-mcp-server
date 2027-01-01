"""V5g single-caller experiment. In-memory only, never install as a server."""

import asyncio
import json
from typing import Annotated, Any, cast
from unittest.mock import AsyncMock

from mcp import Client
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import CallToolResult, RequestParamsMeta, TextResourceContents
from pydantic import Field

from freecad_mcp.bridge.base import ConnectionStatus
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools.operations import OPERATION_META

Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=96)]
Query = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_ -]+$", max_length=96)]


def compact_server(backend: Client) -> MCPServer:
    """Wrap one private typed session. Never pool callers behind this client."""
    server = MCPServer("compact-experiment")

    async def read(path: str) -> dict[str, Any]:
        result = await backend.read_resource("freecad://discovery/" + path)
        content = result.contents[0]
        assert isinstance(content, TextResourceContents)
        return json.loads(content.text)

    @server.tool()
    async def search(query: Query) -> dict[str, Any]:
        """Find registered FreeCAD tools by keyword or alias."""
        return await read("search/" + query.replace(" ", "-"))

    @server.tool()
    async def describe(tool: Name) -> dict[str, Any]:
        """Get the typed schema and review requirements for one exact name."""
        return await read("schema/" + tool)

    @server.tool()
    async def dispatch(
        tool: Name, arguments: dict[str, Any], ctx: Context
    ) -> CallToolResult:
        """Call a registered tool with its typed arguments. May edit files or run code."""
        meta = dict(ctx.request_context.meta or {})
        reservation = None
        if OPERATION_META in meta:
            reservation = cast(
                "RequestParamsMeta", {OPERATION_META: meta[OPERATION_META]}
            )
        return await backend.call_tool(tool, arguments, meta=reservation)

    return server


async def measure() -> dict[str, Any]:
    """Count eager list and discovery response bytes for a fixed status lookup."""
    typed = MCPServer("typed")
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(
        True, "socket", "1.1", True
    )
    register_all_tools(typed, bridge)
    register_resources(typed, bridge)
    async with Client(typed) as direct, Client(compact_server(direct)) as compact:
        catalog = await direct.list_tools()
        small = await compact.list_tools()
        hits = await compact.call_tool("search", {"query": "ping"})
        name = "get_connection_status"
        assert hits.structured_content["matches"][0]["name"] == name
        schema = await compact.call_tool("describe", {"tool": name})
        spec = next(t for t in catalog.tools if t.name == name)
        assert schema.structured_content["tool"] == spec.model_dump(
            by_alias=True, mode="json", exclude_none=True
        )
        status = await direct.call_tool(name, {})
        routed = await compact.call_tool("dispatch", {"tool": name, "arguments": {}})
        assert not status.is_error and status.structured_content["connected"]
        assert routed == status
        return {
            "tools": [len(catalog.tools), len(small.tools)],
            "response_bytes": {
                key: len(
                    value.model_dump_json(by_alias=True, exclude_none=True).encode()
                )
                for key, value in {
                    "typed_list": catalog,
                    "compact_list": small,
                    "search": hits,
                    "describe": schema,
                    "typed_status": status,
                    "compact_status": routed,
                }.items()
            },
        }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(measure()), indent=2))
