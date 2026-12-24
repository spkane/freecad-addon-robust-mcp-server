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
        assert document.structured_content is not None
        name = document.structured_content["name"]
        try:
            result = await client.call_tool(
                "get_sketch_info", {"sketch_name": "Missing", "doc_name": name}
            )
            box = await client.call_tool(
                "create_box", {"name": "Block", "doc_name": name}
            )
            assert not box.is_error, box.content
            wrong_type = await client.call_tool(
                "get_sketch_info", {"sketch_name": "Block", "doc_name": name}
            )
            assert wrong_type.is_error
            assert isinstance(wrong_type.content[0], TextContent)
            assert "Object is not a sketch" in wrong_type.content[0].text
        finally:
            closed = await client.call_tool("close_document", {"doc_name": name})
            assert not closed.is_error, closed.content
    assert result.is_error
    content = result.content[0]
    assert isinstance(content, TextContent)
    assert "Sketch not found: 'Missing'" in content.text
    assert "Traceback" not in content.text
    assert "File " not in content.text
