"""Exercise session discovery through MCP with a changing bridge."""

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import TextResourceContents

from freecad_mcp.bridge.base import ConnectionStatus
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools


async def _read(client: Client, path: str = "") -> dict[str, Any]:
    content = (await client.read_resource("freecad://discovery" + path)).contents[0]
    assert isinstance(content, TextResourceContents)
    return json.loads(content.text)


def _server(bridge: AsyncMock, *, optional: bool = False) -> MCPServer:
    server = MCPServer("discovery")
    register_all_tools(server, bridge, allow_unsafe_code=optional)
    register_resources(server, bridge)
    return server


@pytest.mark.asyncio
@pytest.mark.parametrize("optional", [False, True])
async def test_registered_schemas(optional: bool) -> None:
    """Disabled handlers have no hits or schemas, even on a capable bridge."""
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(
        True, "socket", "1.1", True
    )
    async with Client(_server(bridge, optional=optional)) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        summary = await _read(client)
        assert (
            summary["registered"] == sum(summary["categories"].values()) == len(tools)
        )
        assert summary["gui_available"] and summary["mode"] == "socket"
        assert len(json.dumps(summary)) < 1000
        for name in ("create_box", "execute_python", "absent", "cuboid"):
            schema = await _read(client, "/schema/" + name)
            if name in tools:
                assert schema["registered"]
                assert schema["tool"] == tools[name].model_dump(
                    mode="json", by_alias=True, exclude_none=True
                )
                assert "inputSchema" in schema["tool"]
            else:
                assert schema == {"registered": False}
        hits = (await _read(client, "/search/execute_python"))["matches"]
        assert any(hit["name"] == "execute_python" for hit in hits) == optional


@pytest.mark.asyncio
async def test_search_bounds_and_ranking() -> None:
    """Exact names and ambiguous aliases rank first with stable ties."""
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(True, "socket")
    async with Client(_server(bridge)) as client:
        for query in ("---", "absentxyz"):
            assert await _read(client, "/search/" + query) == {
                "matches": [],
                "total": 0,
                "truncated": False,
            }
        for query in ("a" * 97, "a-" * 9):
            assert (await _read(client, "/search/" + query))[
                "error"
            ] == "query_too_long"
        bridge.assert_not_awaited()
        for query, expected in (
            ("STP", ["export_step", "import_step"]),
            ("round%20edges", ["fillet_edges"]),
            ("pad_sketch", ["pad_sketch"]),
            ("alias-cell", ["spreadsheet_set_alias"]),
        ):
            hits = (await _read(client, "/search/" + query))["matches"]
            assert [hit["name"] for hit in hits][: len(expected)] == expected
        result = await _read(client, "/search/cam")
        assert result == await _read(client, "/search/CAM")
        assert result["truncated"] and result["total"] > len(result["matches"]) == 8
        assert "inputSchema" not in json.dumps(result)


@pytest.mark.asyncio
async def test_live_prerequisites(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refresh status per read and keep schemas available through outages."""
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "False")
    bridge = AsyncMock()
    status = bridge.return_value.get_status
    async with Client(_server(bridge, optional=True)) as client:

        async def state(name: str) -> str:
            return str((await _read(client, "/schema/" + name))["availability"])

        status.return_value = ConnectionStatus(True, "xmlrpc", "1.0.2", False)
        assert await state("create_box") == "ready"
        assert await state("get_screenshot") == "blocked"
        assert await state("cam_feeds_speeds") == "blocked"
        assert await state("execute_python") == "blocked"
        assert await state("export_step") == "blocked"
        assert await state("close_document") == "conditional"
        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "True")
        assert await state("export_step") == "ready"
        assert await state("execute_python") == "blocked"
        status.return_value = ConnectionStatus(True, "socket", "unknown", None)
        assert await state("get_screenshot") == "unknown"
        assert await state("cam_feeds_speeds") == "unknown"
        status.return_value = ConnectionStatus(True, "socket", "26.3.0", True)
        assert await state("cam_feeds_speeds") == "conditional"
        assert await state("get_screenshot") == "ready"
        assert await state("execute_python") == "conditional"
        assert await state("prepare_operation") == "blocked"
        status.return_value.health = {"operation_tracking": True}
        assert await state("prepare_operation") == "ready"
        assert await state("get_operation_result") == "blocked"
        status.return_value.health["operation_results"] = True
        assert await state("get_operation_result") == "ready"
        status.return_value = ConnectionStatus(True, "embedded", "1.1", False)
        assert await state("get_console_log") == "blocked"
        assert await state("get_console_output") == "blocked"
        status.return_value = ConnectionStatus(False, "socket")
        assert await state("create_box") == "blocked"
        assert await state("get_connection_status") == "ready"
        status.side_effect = RuntimeError("private details")
        assert await state("create_box") == "unknown"
        result = await _read(client, "/search/cuboid")
        assert result["matches"][0]["availability"] == "unknown"
        assert "private details" not in json.dumps(result)
