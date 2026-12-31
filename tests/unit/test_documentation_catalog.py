"""Compare the public references with in-process MCP discovery."""

import json
import re
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import TextResourceContents, Tool
from scripts.render_tool_reference import render

from freecad_mcp.prompts import register_prompts
from freecad_mcp.resources import register_resources
from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools._registration import _FILE_TARGETS, catalog_tool, file_tool
from freecad_mcp.tools.catalog import TOOLS, catalog, workflow_steps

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


def check_discovery_text(tools: list[Tool]) -> None:
    """Verify the titles and review requirements actually sent to clients."""
    titles = set()
    for tool in tools:
        spec = TOOLS[tool.name]
        assert tool.title and tool.title == spec.title
        titles.add(tool.title.casefold())
        assert tool.description and tool.description == spec.tool_description
        assert "Args:" not in tool.description
        assert "Returns:" not in tool.description
        if spec.gui:
            assert "GUI" in tool.description
        if spec.approval != "none":
            assert "GUI/socket" in tool.description and "review" in tool.description
        if spec.file_target:
            field, action, _ = spec.file_target
            assert f"{action}: {field}" in tool.description
    assert len(titles) == len(tools)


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
        if not optional:
            for spec in TOOLS.values():
                if spec.unsafe:
                    denied = await client.call_tool(spec.name, {})
                    assert denied.is_error
                    assert (
                        getattr(denied.content[0], "text", "")
                        == f"Unknown tool: {spec.name}"
                    )
        response = await client.read_resource("freecad://capabilities")
    content = response.contents[0]
    assert isinstance(content, TextResourceContents)
    capabilities = json.loads(content.text)
    rows = catalog_rows("tools.md")
    guide = (GUIDES / "tools.md").read_text(encoding="utf-8")
    check_discovery_text(tools)
    specs = catalog(allow_unsafe_code=optional)
    registered = {tool.name: tool.input_schema for tool in tools}
    assert len(registered) == len(tools) == len(specs)
    assert registered.keys() == {spec.name for spec in specs}
    if optional:
        assert render(guide, registered) == guide
    for spec in specs:
        assert spec.name in spec.search_terms
        assert spec.profiles
        assert rows[spec.name][1:] == [spec.flags, spec.purpose]
        if spec.file_target:
            field = spec.file_target[0].split(".")[0]
            assert field in registered[spec.name]["properties"]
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
    for category, group in capabilities["tools"].items():
        for entry in group["tools"]:
            spec = TOOLS[entry["name"]]
            assert spec.category == category
            assert spec.description == entry["description"]
            assert list(spec.key_params) == entry["key_params"]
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


def test_catalog_projections() -> None:
    """Keep aliases, groupings and workflow references inside the selected mode."""
    defaults = {spec.name for spec in catalog()}
    assert set(TOOLS) - defaults == {
        "execute_python",
        "safe_execute",
        "run_macro",
        "create_macro",
        "create_macro_from_template",
    }
    assert "stp" in TOOLS["export_step"].search_terms
    assert "stp" not in TOOLS
    assert "printing" in TOOLS["export_stl"].profiles
    assert "parametric" in TOOLS["pad_sketch"].profiles
    assert "gui" in TOOLS["get_selection"].requirements
    assert TOOLS["create_macro"].requirements == (
        "unsafe_enabled",
        "gui_socket_for_review",
    )
    assert TOOLS["create_macro"].approval == "file"
    assert TOOLS["run_macro"].approval == "code"
    assert TOOLS["close_document"].approval == "save_if_requested"
    assert TOOLS["get_connection_status"].approval == "none"
    assert workflow_steps("{create_box} then {export_step}") == [
        "create_box then export_step"
    ]
    for ref in ("{missing}", "{execute_python}", "{stp}"):
        with pytest.raises(KeyError):
            workflow_steps(ref)


@pytest.mark.parametrize(
    ("name", "file", "unsafe"),
    [
        ("execute_python", False, None),
        ("export_step", False, None),
        ("create_macro", True, None),
        ("create_macro", False, True),
        ("list_objects", True, None),
        ("list_objects", False, True),
    ],
)
def test_registration_rejects_policy_mismatch(
    name: str, file: bool, unsafe: bool | None
) -> None:
    """A mismatched decorator must fail before SDK registration."""
    server = Mock()
    register = file_tool if file else catalog_tool
    with pytest.raises(ValueError, match="registration mismatch"):
        register(server, allow_unsafe_code=unsafe)(Mock(__name__=name))
    server.tool.assert_not_called()


def test_registration_rejects_missing_metadata() -> None:
    """A new handler needs a shared definition before it can be exposed."""
    server = Mock()
    with pytest.raises(KeyError, match="unknown_tool"):
        catalog_tool(server)(Mock(__name__="unknown_tool"))
    server.tool.assert_not_called()


@pytest.mark.parametrize(
    ("standalone", "body"),
    [
        ("extrude_shape", "pad_sketch"),
        ("revolve_shape", "revolution_sketch"),
        ("part_loft", "loft_sketches"),
        ("part_sweep", "sweep_sketch"),
    ],
)
def test_workbench_choices(standalone: str, body: str) -> None:
    """Show users when the similar-looking Body operation applies."""
    part = TOOLS[standalone]
    design = TOOLS[body]
    assert part.title.startswith("Part ")
    assert "standalone" in part.tool_description
    assert body in part.tool_description
    assert design.title.startswith("PartDesign ")
    assert "Body" in design.tool_description and "sketch" in design.tool_description


@pytest.mark.parametrize(
    ("name", "terms"),
    [
        ("execute_python", ("full permissions", "_result_", "ReviewExecutionUnknown")),
        ("run_macro", ("full permissions", "dependencies")),
        ("safe_execute", ("full permissions", "external effects")),
        ("edit_object", ("replace_expression", "explicitly")),
        ("close_document", ("unsaved", "save_changes")),
        ("pad_sketch", ("PartDesign", "active document", "Body", "committed")),
        (
            "pocket_sketch",
            ("PartDesign", "active document", "committed", "ThroughAll", "roll back"),
        ),
        (
            "cam_add_tool_controller",
            ("horiz_feed", "vert_feed", "800 mm/min", "mm/s", "rpm"),
        ),
        ("cam_inspect_path", ("mm/s", "feeds_mm_per_min", "mm/min")),
        ("cam_feeds_speeds", ("mm/min", "apply=true")),
        ("cam_set_properties", ("800 mm/min", "replace expressions")),
        ("cam_import_tool_library", ("overwrite", "tool bit")),
        ("cam_post_process", ("overwrite", "Simulate", "split_files=false")),
        ("cam_simulate", ("collision", "holder", "miss narrow cuts")),
        ("get_operation_result", ("retain_result", "truncated", "incomplete")),
    ],
)
def test_compact_help_preserves_warnings(name: str, terms: tuple[str, ...]) -> None:
    """Long docstrings stay local while essential safeguards travel with tools."""
    text = TOOLS[name].tool_description.lower()
    for term in terms:
        assert term.lower() in text
