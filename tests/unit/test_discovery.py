"""Exercise session discovery through MCP with a changing bridge."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import TextResourceContents

from freecad_mcp.bridge.base import ConnectionStatus
from freecad_mcp.resources import register_resources
from freecad_mcp.resources.discovery import _contains_action
from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools.catalog import TOOLS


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
        execution = await _read(
            client, "/search/python-execution-macro-run-script-arbitrary-code"
        )
        if optional:
            assert {hit["name"] for hit in execution["matches"]} == {
                "execute_python",
                "run_macro",
            }
        else:
            assert not execution["matches"]
            assert "No direct Python or macro execution" in execution["hint"]
            assert "execute_python" not in json.dumps(execution)
            assert "run_macro" not in json.dumps(execution)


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
        for query, expected_zoom in (
            ("zoom-in", "zoom_in"),
            ("zoom-view-in", "zoom_in"),
            ("zoom-out-in-view", "zoom_out"),
            ("zoom-to-fit-in-view", "fit_all"),
            ("zoom-fit-in", "fit_all"),
        ):
            zoom = await _read(client, "/search/" + query)
            assert [hit["name"] for hit in zoom["matches"]] == [expected_zoom]
        for query, expected in (
            ("STP", ["export_step", "import_step"]),
            ("round%20edges", ["fillet_edges"]),
            ("pad_sketch", ["pad_sketch"]),
            ("alias-cell", ["spreadsheet_set_alias"]),
            ("remove-material-from-sketch", ["pocket_sketch"]),
            ("remove-the-material-from-sketch", ["pocket_sketch"]),
            ("remove-material-from-the-sketch", ["pocket_sketch"]),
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
        hit = (await _read(client, "/search/save-as-step"))["matches"][0]
        assert hit["name"] == "export_step"
        assert hit["availability"] == "blocked"
        assert hit["reason"] == "review_needs_socket"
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


@pytest.mark.asyncio
@pytest.mark.parametrize("optional", [False, True])
async def test_workflows_on_demand(
    optional: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the selected sequence reaches the client, with live review flags."""
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "False")
    bridge = AsyncMock()
    status = bridge.return_value.get_status
    status.return_value = ConnectionStatus(True, "socket", "1.1", True)
    async with Client(_server(bridge, optional=optional)) as client:
        summary = await _read(client)
        assert summary["workflows"] == "freecad://discovery/workflows"
        index = await _read(client, "/workflows")
        assert set(index) == {"sketch-to-step", "recompute-recovery"}
        assert all(task not in json.dumps(summary) for task in index)
        assert await _read(client, "/workflows/unknown") == {
            "error": "unknown_workflow",
            "workflows": summary["workflows"],
        }
        status.assert_awaited_once()
        names = {tool.name for tool in (await client.list_tools()).tools}
        guides = {}
        for task, uri in index.items():
            assert uri == summary["workflows"] + "/" + task
            status.reset_mock()
            guide = await _read(client, uri.removeprefix("freecad://discovery"))
            status.assert_awaited_once()
            assert guide["task"] == task
            assert len(json.dumps(guide)) < 1800
            assert all(step["tool"] in names for step in guide["steps"])
            guides[task] = guide["steps"]

        sketch = guides["sketch-to-step"]
        assert [step["tool"] for step in sketch] == [
            "list_documents",
            "create_document",
            "list_objects",
            "create_partdesign_body",
            "create_sketch",
            "get_sketch_info",
            "add_sketch_rectangle",
            "pad_sketch",
            "validate_document",
            "export_step",
        ]
        guidance = {step["tool"]: step["guidance"] for step in sketch}
        target = guidance["list_documents"]
        assert "doc_name throughout" in target
        assert "Never substitute the active document" in target
        assert "missing or ambiguous" in target
        assert "denial" in target and "uncertain edits" in target
        assert "Skip unless a new document" in guidance["create_document"]
        assert "Reuse their internal names" in guidance["list_objects"]
        assert "Only for a new Body" in guidance["create_partdesign_body"]
        assert "Only for a new sketch" in guidance["create_sketch"]
        assert "geometry and constraints" in guidance["get_sketch_info"]
        rectangle = guidance["add_sketch_rectangle"]
        assert "Skip existing geometry" in rectangle
        assert "requested x, y, width and height in mm" in rectangle
        assert "requested length in mm and direction" in guidance["pad_sketch"]
        assert not any(c.isdigit() for c in rectangle + guidance["pad_sketch"])
        assert sketch[-1]["review"] == "file"
        assert sketch[-1]["availability"] == "conditional"
        assert "object_names" in sketch[-1]["guidance"]
        recovery = guides["recompute-recovery"]
        assert [step["tool"] for step in recovery] == [
            "validate_document",
            "inspect_object",
            "edit_object",
            "inspect_object",
            "recompute_document",
            "validate_document",
        ]
        assert "Stop on denial or uncertain edits" in recovery[0]["guidance"]
        assert "broken_references" in recovery[1]["guidance"]
        assert (
            "source. Use its doc_name and internal object_name"
            in recovery[1]["guidance"]
        )
        for step in recovery[2:4]:
            assert "same source doc_name" in step["guidance"]
            assert "object_name" in step["guidance"]
        for step in recovery[4:]:
            assert "original failing doc_name" in step["guidance"]
        assert "failure" in recovery[3]["guidance"]
        assert "export_step" not in json.dumps(recovery)
        assert "broken_references" not in json.dumps(sketch)
        bridge.return_value.execute_python.assert_not_awaited()


@pytest.mark.asyncio
async def test_workflow_prerequisites(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never offer a partial sequence when a later step is unavailable."""
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "False")
    bridge = AsyncMock()
    status = bridge.return_value.get_status
    server = _server(bridge)
    path = "/workflows/sketch-to-step"
    async with Client(server) as client:
        status.return_value = ConnectionStatus(True, "xmlrpc", "1.1", True)
        blocked = await _read(client, path)
        assert blocked["blockers"]["export_step"]["reason"] == "review_needs_socket"
        assert "steps" not in blocked
        assert "steps" in await _read(client, "/workflows/recompute-recovery")
        status.return_value = ConnectionStatus(True, "socket", "1.1", True)
        assert "steps" in await _read(client, path)
        status.side_effect = RuntimeError("private bridge error")
        unknown = await _read(client, path)
        assert unknown["blockers"]["export_step"]["availability"] == "unknown"
        assert "steps" not in unknown and "private" not in json.dumps(unknown)
        server.remove_tool("export_step")
        status.reset_mock()
        assert await _read(client, path) == {
            "error": "missing_tools",
            "missing": ["export_step"],
        }
        status.assert_not_awaited()


@pytest.mark.asyncio
async def test_search_relevance() -> None:
    """Check all requested operations in the first five and reject absent ones."""
    cases = Path(__file__).parents[1] / "evaluation" / "search-v1.json"
    queries = json.loads(cases.read_text())
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(
        True, "socket", "26.3", True
    )
    misses = {}
    async with Client(_server(bridge)) as client:
        for query, expected in queries.items():
            result = await _read(client, "/search/" + query.replace(" ", "-"))
            names = [hit["name"] for hit in result["matches"]]
            if not expected:
                assert not names, query
            elif not set(expected).issubset(names[:5]):
                misses[query] = names[:5]
    answerable = sum(bool(names) for names in queries.values())
    assert answerable == 32 and len(queries) == 40
    assert len(misses) / answerable <= 0.10, misses


@pytest.mark.asyncio
async def test_search_conjunctions() -> None:
    """Keep verbs and their arguments together across explicit clauses."""
    bridge = AsyncMock()
    bridge.return_value.get_status.return_value = ConnectionStatus(True, "socket")
    async with Client(_server(bridge)) as client:
        for query, expected in (
            ("delete-object-Stock-and-refresh", []),
            ("delete-object-Stock-and-recompute", []),
            ("delete-object-Cut", ["delete_object"]),
            ("delete-object-and-inspect-object", ["delete_object", "inspect_object"]),
            ("delete-objects-and-inspect-object", ["delete_object", "inspect_object"]),
            ("zoom-view-in-and-zoom-view-out", ["zoom_in", "zoom_out"]),
            ("zoom-out-and-zoom-in", ["zoom_out", "zoom_in"]),
            ("zoom-in-and-unsupported", []),
            ("unsupported-and-zoom-in", []),
            ("cam-feeds-and-speeds", ["cam_feeds_speeds"]),
            ("import-step-and-export-stl", ["import_step", "export_stl"]),
            ("export-stl-and-import-step", ["export_stl", "import_step"]),
            (
                "delete-sketch-geometry-and-inspect-object",
                ["delete_sketch_geometry", "inspect_object"],
            ),
            ("import-step-and-export-DXF", []),
            ("body-pad-pocket", ["pad_sketch", "pocket_sketch"]),
        ):
            result = await _read(client, "/search/" + query)
            assert [hit["name"] for hit in result["matches"]] == expected, query
        broad = await _read(client, "/search/cam-and-zoom-out")
        assert broad["truncated"]
        assert broad["matches"][1]["name"] == "zoom_out"
        for query in ("cam-and-body-pad-pocket", "body-pad-pocket-and-cam"):
            result = await _read(client, "/search/" + query)
            assert result["truncated"]
            assert {"pad_sketch", "pocket_sketch"} <= {
                hit["name"] for hit in result["matches"][:3]
            }
        for tool in (await client.list_tools()).tools:
            title = TOOLS[tool.name].title
            if " and " in title.casefold():
                query = title.replace(" ", "-")
                for suffix, expected in (
                    ("", [tool.name]),
                    ("-and-export-stl", [tool.name, "export_stl"]),
                ):
                    result = await _read(client, "/search/" + query + suffix)
                    assert [hit["name"] for hit in result["matches"]] == expected


def test_trailing_commands() -> None:
    """Every canonical command, even an excluded one, is distinct from a name."""
    for name in TOOLS:
        assert _contains_action("Stock-" + name), name
    for identifier in ("Cut", "Part", "Pad", "Pocket", "Fillet", "Chamfer"):
        assert not _contains_action("Stock-" + identifier)


@pytest.mark.asyncio
async def test_search_recovery() -> None:
    """Incomplete operations can suggest keywords without claiming a match."""
    bridge = AsyncMock()
    async with Client(_server(bridge)) as client:
        miss = await _read(client, "/search/sketch-xyzunknown")
        assert not miss["matches"] and miss["total"] == 0
        assert len(miss["refinements"]) == 3
        assert "fewer keywords" in miss["hint"]
        assert miss == await _read(client, "/search/sketch-xyzunknown")
        for query in (
            "create-box-export-DXF",
            "delete-object-export-DXF",
            "remove-body",
            "delete-body",
            "delete-objects-export_DXF-in-Bench",
            "delete-object-Stock-create_box",
            "delete-object-Stock-undo",
            "delete-object-Stock-set_placement",
            "delete-object-Stock-inspect_objects",
            "edit-object-run_macro",
        ):
            partial = await _read(client, "/search/" + query)
            assert not partial["matches"], query
        denied = await _read(client, "/search/delete-object-and-run-macro")
        assert not denied["matches"]
        assert "No direct Python or macro execution" in denied["hint"]
        bridge.assert_not_awaited()
        for query, expected in (
            ("remove-sketch", "delete_object"),
            ("delete-sketch", "delete_object"),
            ("remove-the-sketch", "delete_object"),
            ("remove-geometry-from-sketch", "delete_sketch_geometry"),
            ("delete-sketch-constraint", "delete_sketch_constraint"),
        ):
            hits = (await _read(client, "/search/" + query))["matches"]
            assert [hit["name"] for hit in hits] == [expected], query
        for query, name in (
            ("Part-extrusion", "extrude_shape"),
            ("PartDesign-additive-extrusion", "pad_sketch"),
            ("remove-object-Stock", "delete_object"),
            ("delete-object-Stock-Bench", "delete_object"),
            ("inspect-object-Frame-Other", "inspect_object"),
            ("inspect-object-Stock-in-Bench", "inspect_object"),
            ("inspect-object-Part", "inspect_object"),
            ("inspect-object-Pad", "inspect_object"),
            ("inspect-object-Stock-in-Pad", "inspect_object"),
            ("delete-object-Pocket", "delete_object"),
            ("delete-object-Pad-Pocket", "delete_object"),
            ("edit-object-Fillet", "edit_object"),
            ("edit-object-Chamfer-in-Part", "edit_object"),
            ("delete-objects-Stock-Bench", "delete_object"),
            ("delete-object-Stock_001-Bench", "delete_object"),
            ("inspect_object-Stock_001-in-My_Bench", "inspect_object"),
            ("chamf", "chamfer_edges"),
        ):
            hits = (await _read(client, "/search/" + query))["matches"]
            assert hits[0]["name"] == name
