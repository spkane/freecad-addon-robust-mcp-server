"""Compare the public references with in-process MCP discovery."""

import json
import re
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import TextResourceContents

from freecad_mcp.prompts import register_prompts
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools._registration import _FILE_TARGETS

GUIDES = Path(__file__).resolve().parents[2] / "docs" / "guide"


def catalog_rows(page: str) -> dict[str, list[str]]:
    """Read reference rows keyed by a code-formatted first column."""
    rows = {}
    for line in (GUIDES / page).read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        key, *cells = (cell.strip() for cell in line.strip("|").split("|"))
        name = key.strip("`")
        if "/" in name and not name.startswith("freecad://"):
            continue  # Skip the table of MCP requests such as resources/read.
        assert name not in rows, f"Duplicate {name} in {page}"
        rows[name] = cells
    return rows


@pytest.mark.asyncio
@pytest.mark.parametrize("optional", [False, True])
async def test_tool_catalog(optional: bool) -> None:
    """Check tool names, arguments and review flags under both profiles."""
    server = MCPServer("catalog")
    bridge = AsyncMock()
    register_all_tools(server, bridge, allow_unsafe_code=optional)
    register_resources(server, bridge)
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        response = await client.read_resource("freecad://capabilities")
    content = response.contents[0]
    assert isinstance(content, TextResourceContents)
    capabilities = json.loads(content.text)
    rows = catalog_rows("tools.md")
    guide = (GUIDES / "tools.md").read_text(encoding="utf-8")
    label = "with unsafe tools" if optional else "tools by default"
    assert f"**{len(tools)} {label}" in guide
    if not optional:
        assert f"| **{len(tools)}** |" in guide
    assert {tool.name for tool in tools} == {
        name
        for name, (_, flags, _) in rows.items()
        if optional or "Optional" not in flags
    }
    assert {name for name, (_, flags, _) in rows.items() if "File" in flags} == set(
        _FILE_TARGETS
    )
    entries = [
        entry
        for category in capabilities["tools"].values()
        for entry in category["tools"]
    ]
    assert len(entries) == len(rows)
    params = {entry["name"]: set(entry["key_params"]) for entry in entries}
    assert params.keys() == rows.keys()
    for tool in tools:
        arguments = re.findall(r"`(\w+)(\??): ([^`]+)`", rows[tool.name][0])
        required = {
            name
            for name, nullable, spec in arguments
            if not nullable and "=" not in spec
        }
        schema = tool.input_schema
        assert {name for name, _, _ in arguments} == set(schema["properties"]), (
            tool.name
        )
        assert required == set(schema.get("required", [])), tool.name
        assert required <= params[tool.name] <= schema["properties"].keys(), tool.name
        for name, nullable, spec in arguments:
            if name in required:
                continue
            expected = None if nullable else json.loads(spec.split("=", 1)[1])
            assert schema["properties"][name]["default"] == expected, (tool.name, name)
    bridge.assert_not_awaited()


@pytest.mark.asyncio
async def test_resource_and_prompt_catalog() -> None:
    """Check documented URIs and prompt arguments against both MCP surfaces."""
    server = MCPServer("catalog")
    bridge = AsyncMock()
    register_resources(server, bridge)
    register_prompts(server, bridge)
    async with Client(server) as client:
        prompts = (await client.list_prompts()).prompts
        resources = (await client.list_resources()).resources
        templates = (await client.list_resource_templates()).resource_templates
        response = await client.read_resource("freecad://capabilities")
    content = response.contents[0]
    assert isinstance(content, TextResourceContents)
    capabilities = json.loads(content.text)
    rows = catalog_rows("resources.md")
    uris = {str(resource.uri) for resource in resources}
    uris.update(str(template.uri_template) for template in templates)
    assert uris == {entry["uri"] for entry in capabilities["resources"]}
    assert rows.keys() == uris | {prompt.name for prompt in prompts}
    params = {
        entry["name"]: set(entry.get("key_params", []))
        for entry in capabilities["prompts"]
    }
    assert params.keys() == {prompt.name for prompt in prompts}
    for prompt in prompts:
        documented = re.findall(r"`(\w+)(=[^`]*)?`", rows[prompt.name][0])
        arguments = prompt.arguments or []
        assert {name for name, _ in documented} == params[prompt.name]
        assert {arg.name for arg in arguments} == params[prompt.name]
        assert {name for name, default in documented if not default} == {
            arg.name for arg in arguments if arg.required
        }
    bridge.assert_not_awaited()
