"""Verify profile selection at configuration, registration and MCP dispatch."""

import json
from pathlib import Path
from typing import get_args
from unittest.mock import AsyncMock

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError

from freecad_mcp.bridge.base import ConnectionStatus
from freecad_mcp.config import ServerConfig, ToolProfile
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools.catalog import TOOLS

_COUNTS = {
    "core": 31,
    "modeling": 47,
    "parametric": 60,
    "manufacturing": 24,
    "printing": 3,
    "drawing": 6,
    "development": 12,
}


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "Core",
        "other",
        "core,",
        "core,,printing",
        "core,unknown",
        "null",
        '["core"]',
        '"core"',
    ],
)
def test_invalid_profiles(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Never widen an empty or partially invalid selection to all tools."""
    monkeypatch.setenv("FREECAD_TOOL_PROFILES", value)
    with pytest.raises(ValidationError, match="tool_profiles"):
        ServerConfig()


def test_profile_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure settings and metadata agree, including printing-only extra tags."""
    monkeypatch.delenv("FREECAD_TOOL_PROFILES", raising=False)
    assert ServerConfig().tool_profiles is None
    monkeypatch.setenv("FREECAD_TOOL_PROFILES", "printing, core,printing")
    assert ServerConfig().tool_profiles == {"core", "printing"}
    assert (
        set(get_args(ToolProfile))
        == set(_COUNTS)
        == {p for spec in TOOLS.values() for p in spec.profiles}
    )


def test_documented_profiles() -> None:
    """Keep the configuration table aligned with the measured profile sizes."""
    guide = (
        Path(__file__).resolve().parents[2] / "docs/getting-started/configuration.md"
    )
    section = (
        guide.read_text(encoding="utf-8").split("## Tool profiles")[1].split("## ")[0]
    )
    counts = {}
    for line in section.splitlines():
        if line.startswith("| `"):
            _, name, count, *_ = line.split("|")
            counts[name.strip().strip("`")] = int(count)
    assert counts == _COUNTS


@pytest.mark.asyncio
@pytest.mark.parametrize("unsafe", [False, True])
async def test_profile_union(unsafe: bool) -> None:
    """Each filter preserves the exact schema, annotations and registry order."""
    full = MCPServer("full")
    register_all_tools(full, AsyncMock(), allow_unsafe_code=unsafe)
    tools = await full.list_tools()
    assert len(tools) == (181 if unsafe else 176)
    for profiles in [
        *(frozenset([p]) for p in _COUNTS),
        frozenset({"modeling", "printing", "core"}),
        frozenset(_COUNTS),
    ]:
        server = MCPServer("subset")
        register_all_tools(
            server, AsyncMock(), allow_unsafe_code=unsafe, profiles=profiles
        )
        selected = await server.list_tools()
        assert selected == [
            t for t in tools if not profiles.isdisjoint(TOOLS[t.name].profiles)
        ]
        assert len({t.name for t in selected}) == len(selected)
        if len(profiles) == 1 and not unsafe:
            assert len(selected) == _COUNTS[next(iter(profiles))]
        if profiles == frozenset(_COUNTS):
            assert selected == tools
    assert await full.list_tools() == tools


@pytest.mark.asyncio
async def test_documented_modeling_union() -> None:
    """The documented union can complete both guides with default review."""
    profiles = frozenset({"core", "parametric", "modeling"})
    server = MCPServer("modeling")
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(
        True, "socket", "1.1", True
    )
    register_all_tools(server, bridge, profiles=profiles)
    register_resources(server, bridge, profiles=profiles)
    async with Client(server) as client:
        for task in ("sketch-to-step", "recompute-recovery"):
            guide = await client.read_resource("freecad://discovery/workflows/" + task)
            assert json.loads(getattr(guide.contents[0], "text", ""))["steps"]


@pytest.mark.asyncio
async def test_profile_restrictions() -> None:
    """Filtered names are absent from calls, reservations and live discovery."""
    server = MCPServer("restricted")
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(
        True, "socket", "1.1", True
    )
    profiles = frozenset({"development", "printing"})
    register_all_tools(server, bridge, profiles=profiles)
    register_resources(server, bridge, profiles=profiles)
    async with Client(server) as client:
        for name in ("execute_python", "create_box"):
            result = await client.call_tool(name, {})
            assert result.is_error
            assert getattr(result.content[0], "text", "") == f"Unknown tool: {name}"
            reserve = await client.call_tool("prepare_operation", {"tool_name": name})
            assert reserve.is_error
        bridge.assert_not_awaited()
        miss = await client.read_resource("freecad://discovery/search/create-box-xyz")
        result = json.loads(getattr(miss.contents[0], "text", ""))
        assert result["matches"] == []
        registered = {t.name for t in (await client.list_tools()).tools}
        assert set(result["refinements"]) <= registered
        bridge.assert_not_awaited()
        for path, field, expected in [
            ("", "profiles", ["development", "printing"]),
            ("/schema/create_box", "registered", False),
            ("/search/cuboid", "matches", []),
            ("/workflows/sketch-to-step", "error", "missing_tools"),
            ("/schema/export_stl", "review", "file"),
        ]:
            data = await client.read_resource("freecad://discovery" + path)
            assert json.loads(getattr(data.contents[0], "text", ""))[field] == expected


@pytest.mark.asyncio
async def test_parametric_sketch_removal() -> None:
    """Element deletion is never a fallback for an excluded object operation."""
    server = MCPServer("parametric")
    bridge = AsyncMock()
    profiles = frozenset({"parametric"})
    register_all_tools(server, bridge, profiles=profiles)
    register_resources(server, bridge, profiles=profiles)
    async with Client(server) as client:
        registered = {t.name for t in (await client.list_tools()).tools}
        assert "delete_object" not in registered
        assert {"delete_sketch_constraint", "delete_sketch_geometry"} <= registered
        miss = await client.read_resource("freecad://discovery/search/remove-sketch")
        result = json.loads(getattr(miss.contents[0], "text", ""))
        assert not result["matches"]
        assert "delete_object" not in json.dumps(result)
        bridge.assert_not_awaited()


@pytest.mark.asyncio
async def test_core_with_reviewed_execution() -> None:
    """Core can run reviewed Python even without the development profile."""
    server = MCPServer("core")
    bridge = AsyncMock()
    profiles = frozenset({"core"})
    register_all_tools(server, bridge, profiles=profiles, allow_unsafe_code=True)
    register_resources(server, bridge, profiles=profiles)
    async with Client(server) as client:
        registered = {t.name for t in (await client.list_tools()).tools}
        assert "safe_execute" in registered
        assert not registered.intersection({"execute_python", "run_macro"})
        miss = await client.read_resource(
            "freecad://discovery/search/run-python-script"
        )
        result = json.loads(getattr(miss.contents[0], "text", ""))
        assert "No direct Python" not in result.get("hint", "")
        assert "safe_execute" in result["refinements"]


@pytest.mark.asyncio
async def test_invalid_direct_selection() -> None:
    """Reject invalid Python selections before even partial registration."""
    server = MCPServer("invalid")
    for selection in (frozenset(), frozenset({"core", "unknown"})):
        with pytest.raises(ValueError, match="known tool profiles"):
            register_all_tools(server, AsyncMock(), profiles=selection)
        assert not await server.list_tools()
