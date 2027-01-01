"""Compare V5g against typed calls without connecting to user documents."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import CallToolResult, RequestParamsMeta

from freecad_mcp.bridge.base import ConnectionStatus
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools.operations import OPERATION_META
from tests.evaluation.compact import compact_server, measure


@asynccontextmanager
async def _pair(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[Client, Client, AsyncMock]]:
    """One private typed connection with a known bridge generation."""
    monkeypatch.setenv("FREECAD_TRANSPORT", "stdio")
    bridge = AsyncMock()
    bridge.operation_instance = None
    bridge.get_status.return_value = ConnectionStatus(
        True,
        "socket",
        "1.1",
        True,
        health={"instance_id": "fixture", "operation_tracking": True},
    )
    bridge.get_freecad_version.return_value = {"version": "1.1"}
    bridge.create_document.return_value = SimpleNamespace(
        name="Probe", label="Probe", path=None
    )
    get_bridge = AsyncMock(return_value=bridge)
    typed = MCPServer("typed")
    profiles = frozenset({"development", "core"})
    register_all_tools(typed, get_bridge, profiles=profiles)
    register_resources(typed, get_bridge, profiles=profiles)
    async with Client(typed) as direct, Client(compact_server(direct)) as compact:
        yield direct, compact, bridge


async def _dispatch(
    client: Client, name: str, args: dict[str, Any], op: str | None = None
) -> CallToolResult:
    meta = cast("RequestParamsMeta", {OPERATION_META: op}) if op else None
    return await client.call_tool(
        "dispatch", {"tool": name, "arguments": args}, meta=meta
    )


async def test_eager_response_size() -> None:
    """Count discovery overhead and require the same status response."""
    result = await measure()
    assert result["tools"] == [176, 3]
    sizes = result["response_bytes"]
    assert sizes["typed_status"] == sizes["compact_status"]
    assert (
        sizes["compact_list"] + sizes["search"] + sizes["describe"]
        < sizes["typed_list"]
    )


async def test_schema_validation_and_registration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Outer schema loses target fields. Typed validation still runs inside."""
    async with _pair(monkeypatch) as (_, compact, bridge):
        outer = {t.name: t for t in (await compact.list_tools()).tools}
        assert set(outer) == {"search", "describe", "dispatch"}
        params = outer["dispatch"].input_schema["properties"]
        assert "properties" not in params["arguments"]
        schema = await compact.call_tool("describe", {"tool": "open_document"})
        target = schema.structured_content["tool"]
        assert "path" in target["inputSchema"]["required"]
        assert target["annotations"]["openWorldHint"] is True
        assert outer["dispatch"].annotations is None
        assert (
            await compact.call_tool(
                "dispatch", {"tool": "open_document", "arguments": 7}
            )
        ).is_error
        bridge.open_document.assert_not_awaited()


@pytest.mark.parametrize(
    ("name", "args"),
    [
        pytest.param("open_document", {}, id="missing-path"),
        pytest.param("open_document", {"path": []}, id="invalid-path-type"),
        pytest.param("execute_python", {"code": "_result_ = 42"}, id="unsafe-disabled"),
        pytest.param("create_box", {}, id="profile-excluded"),
        pytest.param("unknown", {}, id="unknown-tool"),
    ],
)
async def test_rejected_dispatch(
    monkeypatch: pytest.MonkeyPatch, name: str, args: dict[str, Any]
) -> None:
    """Require the original typed error and no bridge execution on rejection."""
    async with _pair(monkeypatch) as (direct, compact, bridge):
        typed = await direct.call_tool(name, args)
        routed = await _dispatch(compact, name, args)
        assert typed.is_error and routed == typed
        bridge.open_document.assert_not_awaited()
        bridge.execute_reviewed_python.assert_not_awaited()
        bridge.execute_python.assert_not_awaited()
        if name != "open_document":
            unavailable = await compact.call_tool("describe", {"tool": name})
            assert unavailable.structured_content == {"registered": False}


@pytest.mark.parametrize("fail", [False, True])
async def test_operation_binding_and_errors(
    monkeypatch: pytest.MonkeyPatch, fail: bool
) -> None:
    """Preserve IDs, original tool name, terminal result and single use."""
    async with _pair(monkeypatch) as (direct, compact, bridge):
        name = "get_freecad_version"
        if fail:
            bridge.get_freecad_version.side_effect = RuntimeError("fixture failure")
        reservation = await _dispatch(compact, "prepare_operation", {"tool_name": name})
        op = reservation.structured_content["operation_id"]
        assert (await _dispatch(compact, "create_document", {}, op)).is_error
        bridge.create_document.assert_not_awaited()
        result = await _dispatch(compact, name, {}, op)
        assert result.meta and result.meta[OPERATION_META] == op
        assert result.is_error is fail
        assert (await _dispatch(compact, name, {}, op)).is_error
        bridge.get_freecad_version.assert_awaited_once()
        lookup = {"operation_id": op}
        status = await _dispatch(compact, "get_operation_status", lookup)
        assert status == await direct.call_tool("get_operation_status", lookup)
        assert status.structured_content["tool"] == name
        assert status.structured_content["state"] == ("failed" if fail else "succeeded")
        reference = await direct.call_tool(name, {})
        assert result.content == reference.content
        assert result.structured_content == reference.structured_content


async def test_name_only_permissions(monkeypatch: pytest.MonkeyPatch) -> None:
    """A client granting just the status name cannot express that via dispatch."""
    async with _pair(monkeypatch) as (direct, compact, bridge):
        status = "get_connection_status"
        edit = "create_document"

        async def permitted(client: Client, allowed: str, name: str) -> bool:
            tool = name if client is direct else "dispatch"
            if tool != allowed:
                return False
            args = {} if client is direct else {"tool": name, "arguments": {}}
            return not (await client.call_tool(tool, args)).is_error

        assert await permitted(direct, status, status)
        assert not await permitted(direct, status, edit)
        assert not await permitted(compact, status, status)
        bridge.create_document.assert_not_awaited()
        assert await permitted(compact, "dispatch", status)
        assert await permitted(compact, "dispatch", edit)
        bridge.create_document.assert_awaited_once()
