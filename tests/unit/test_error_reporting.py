"""Test public error reporting through the SDK and the real FreeCAD handlers."""

import logging
from unittest.mock import AsyncMock

import pytest
from mcp import Client, MCPError
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import TextContent

from freecad_mcp.bridge.base import ExecutionResult
from freecad_mcp.bridge.embedded import EmbeddedBridge
from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.errors import failure_reason
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools


def failure(
    kind: str, message: str | None = None, trace: str | None = None
) -> ExecutionResult:
    """Simulate a failed execution with independent diagnostic and output streams."""
    return ExecutionResult(
        False,
        None,
        "private stdout",
        "private stderr",
        1.0,
        error_type=kind,
        error_traceback=trace,
        error_message=message,
    )


@pytest.fixture
def bridge() -> XmlRpcBridge:
    """Use actual bridge methods with a simulated FreeCAD execution boundary."""
    return XmlRpcBridge()


@pytest.fixture
def server(bridge: XmlRpcBridge) -> MCPServer:
    """Register the real handlers without opening a network connection."""
    mcp = MCPServer("test")
    get_bridge = AsyncMock(return_value=bridge)
    register_all_tools(mcp, get_bridge)
    register_resources(mcp, get_bridge)
    return mcp


@pytest.mark.asyncio
async def test_sketch_reason_reaches_client_without_frames(server, bridge, caplog):
    """Use the explicit reason even when FreeCAD also produced stderr and frames."""
    caplog.set_level(logging.DEBUG, logger="freecad_mcp.errors")
    bridge.execute_python = AsyncMock(
        return_value=failure(
            "ValueError",
            "Sketch not found: 'Base'",
            'Traceback (most recent call last):\n  File "/private/model.py", line 3\nValueError: hidden',
        )
    )
    async with Client(server) as client:
        result = await client.call_tool("get_sketch_info", {"sketch_name": "Base"})
    assert result.is_error
    assert result.structured_content is None
    content = result.content[0]
    assert isinstance(content, TextContent)
    assert (
        content.text == "Error executing tool get_sketch_info: Sketch not found: 'Base'"
    )
    assert "/private/model.py" in caplog.text


@pytest.mark.asyncio
async def test_failure_is_distinct_from_an_empty_document_list(server, bridge):
    """A disconnected session cannot masquerade as a successful empty read."""
    bridge.execute_python = AsyncMock(
        side_effect=[
            failure("ConnectionError", "private connection detail"),
            ExecutionResult(True, [], "", "", 1),
        ]
    )
    async with Client(server) as client:
        failed = await client.call_tool("list_documents", {})
        empty = await client.call_tool("list_documents", {})
    assert failed.is_error
    assert isinstance(failed.content[0], TextContent)
    assert "Start the Robust MCP Bridge" in failed.content[0].text
    assert "private" not in failed.content[0].text
    assert not empty.is_error
    assert empty.structured_content == {"result": []}


@pytest.mark.asyncio
@pytest.mark.parametrize("uri", ["freecad://documents", "freecad://objects/Model/Box"])
async def test_resource_failure_uses_protocol_error(server, bridge, uri):
    """Static resources and templates retain the SDK's error code and URI."""
    bridge.execute_python = AsyncMock(
        return_value=failure("ValueError", "No document found")
    )
    async with Client(server) as client:
        with pytest.raises(MCPError) as caught:
            await client.read_resource(uri)
    assert caught.value.code == -32603
    assert caught.value.data == {"uri": uri}
    assert "No document found" in caught.value.message


@pytest.mark.asyncio
async def test_rejected_argument_needs_no_bridge_call(server, bridge):
    """Local validation gives the caller a correction before executing code."""
    bridge.execute_python = AsyncMock()
    async with Client(server) as client:
        result = await client.call_tool(
            "boolean_operation",
            {"operation": "other", "object1_name": "A", "object2_name": "B"},
        )
    assert result.is_error
    assert isinstance(result.content[0], TextContent)
    assert "Use: fuse, cut, common" in result.content[0].text
    bridge.execute_python.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("exception", [ValueError, RuntimeError, KeyError])
async def test_unanticipated_exception_stays_private(server, bridge, caplog, exception):
    """Even an unmarked ValueError may contain secrets or implementation details."""
    bridge.execute_python = AsyncMock(side_effect=exception("private detail"))
    async with Client(server) as client:
        result = await client.call_tool("get_sketch_info", {"sketch_name": "Base"})
    assert result.is_error
    assert isinstance(result.content[0], TextContent)
    assert result.content[0].text == "Error executing tool get_sketch_info"
    assert any(
        record.exc_info and "private detail" in record.exc_text
        for record in caplog.records
        if record.exc_text
    )


@pytest.mark.asyncio
async def test_sdk_errors_pass_through(server, bridge):
    """A review denial appears once and a protocol error stays a protocol error."""
    bridge.execute_python = AsyncMock(
        side_effect=[
            ToolError("ReviewDenied"),
            MCPError(-32602, "Invalid request"),
        ]
    )
    async with Client(server) as client:
        denied = await client.call_tool("get_sketch_info", {"sketch_name": "Base"})
        assert denied.is_error
        assert isinstance(denied.content[0], TextContent)
        assert denied.content[0].text.count("ReviewDenied") == 1
        with pytest.raises(MCPError) as caught:
            await client.call_tool("get_sketch_info", {"sketch_name": "Base"})
    assert caught.value.code == -32602


@pytest.mark.parametrize(
    ("kind", "message", "expected"),
    [
        (
            "TimeoutError",
            "Execution timed out; queued code was cancelled before execution",
            "cancelled before execution",
        ),
        ("TimeoutError", None, "may continue"),
        ("RequestNotSentError", None, "not executed"),
        ("Overloaded", "Bridge execution queue is full", "queue is full"),
        ("ValueError", "Invalid plane\nprivate detail", "Invalid plane"),
        ("KeyError", "", "Operation failed"),
        ("UnexpectedError", "private detail", "Operation failed"),
        ("ValueError", "Failed: /private/local.FCMacro", "Operation failed"),
        ("RuntimeError", r"Failed: C:\private\local.FCMacro", "Operation failed"),
        ("RuntimeError", "password=private", "Operation failed"),
        ("ValueError", "invalid\x00private", "Operation failed"),
    ],
)
def test_reason_policy(kind, message, expected):
    """Bound public text and distinguish uncertain execution from a safe retry."""
    reason = failure_reason(failure(kind, message), "Operation failed")
    assert expected in reason
    assert "private" not in reason


def test_legacy_traceback_only_exposes_final_exception():
    """Do not return a truncated traceback ending in source or an exception note."""
    trace = (
        'Traceback (most recent call last):\n  File "private.py", line 1\n    private()'
    )
    assert failure_reason(failure("ValueError", trace=trace), "failed") == "failed"
    trace += "\nValueError: invalid radius"
    assert (
        failure_reason(failure("ValueError", trace=trace), "failed")
        == "ValueError: invalid radius"
    )
    assert (
        failure_reason(failure("ValueError", trace=trace + "\nprivate note"), "failed")
        == "failed"
    )
    assert len(failure_reason(failure("ValueError", "x" * 1000), "failed")) == 512


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_type", [XmlRpcBridge, SocketBridge, EmbeddedBridge])
@pytest.mark.parametrize(
    "method", ["get_documents", "get_objects", "get_workbenches", "get_freecad_version"]
)
async def test_failed_reads_never_report_success(bridge_type, method):
    """Check shared read behavior in all modes without importing FreeCAD."""
    bridge = bridge_type()
    bridge.execute_python = AsyncMock(return_value=failure("TimeoutError"))
    with pytest.raises((ValueError, RuntimeError), match="may continue"):
        await getattr(bridge, method)()


@pytest.mark.asyncio
async def test_connection_failure_does_not_leave_a_bridge(monkeypatch, caplog):
    """Initialization fails closed and records setup guidance on the server."""
    from freecad_mcp import server as application

    bridge = AsyncMock()
    bridge.connect.side_effect = ConnectionError("refused")
    monkeypatch.setenv("FREECAD_MODE", "socket")
    monkeypatch.setattr(application, "_bridge", None)
    monkeypatch.setattr(
        application, "credentials_from_config", lambda _: ("test", None)
    )
    monkeypatch.setattr("freecad_mcp.bridge.socket.SocketBridge", lambda **_: bridge)
    with pytest.raises(ConnectionError, match="refused"):
        async with application.lifespan(application.mcp):
            pytest.fail("A failed bridge must prevent startup")
    assert "freecad-mcp --check" in caplog.text
    with pytest.raises(RuntimeError, match="Start the Robust MCP Bridge"):
        await application.get_bridge()


@pytest.mark.asyncio
async def test_view_failure_does_not_claim_success(server, bridge):
    """A failed view operation must reach the caller."""
    bridge.execute_python = AsyncMock(
        return_value=failure("ValueError", "No active view")
    )
    async with Client(server) as client:
        result = await client.call_tool("set_view_angle", {"view_angle": "Front"})
    assert result.is_error
    assert isinstance(result.content[0], TextContent)
    assert "No active view" in result.content[0].text


def test_partial_cam_publication_preserves_warning_without_paths():
    """Do not hide the risk of existing output when withholding private paths."""
    message = "CAM output publication failed after these files were published: ['/private/one.nc']"
    reason = failure_reason(failure("RuntimeError", message), "CAM failed")
    assert "some files were published" in reason
    assert "private" not in reason
