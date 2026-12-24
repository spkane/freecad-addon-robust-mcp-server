"""Live test of the errors that MCP clients receive from FreeCAD."""

import pytest
from mcp import Client
from mcp_types import TextContent

from freecad_mcp.server import mcp

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_client_receives_the_freecad_error() -> None:
    """The error raised in FreeCAD reaches a client of the production server."""
    async with Client(mcp) as client:
        document = await client.call_tool("create_document", {"name": "McpToolError"})
        assert not document.is_error, document.content
        name = document.structured_content["name"]
        try:
            result = await client.call_tool(
                "get_sketch_info", {"sketch_name": "Missing", "doc_name": name}
            )
        finally:
            await client.call_tool("close_document", {"doc_name": name})
    assert result.is_error
    content = result.content[0]
    assert isinstance(content, TextContent)
    assert "Sketch not found: 'Missing'" in content.text
