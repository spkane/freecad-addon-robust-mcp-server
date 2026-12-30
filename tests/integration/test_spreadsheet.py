"""Exercise spreadsheet tools through the workbench's real result serializers."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools.spreadsheet import register_spreadsheet_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
async def test_spreadsheet_round_trip(
    bridge_type: type[SocketBridge] | type[XmlRpcBridge],
) -> None:
    """Read back aliases, computed units and a dependent formula over both RPCs."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    await bridge.connect()
    doc = f"McpSheet_{uuid4().hex}"
    try:
        setup = await bridge.execute_python(
            f"doc = FreeCAD.newDocument({doc!r})\ndoc.UndoMode = 1\n"
            "doc.addObject('Part::Box', 'Box')\n_result_ = doc.Name"
        )
        assert setup.success and setup.result == doc
        tools: dict[str, Any] = {}

        def register(function: Any) -> Any:
            """Capture the same handlers exposed to MCP clients."""
            tools[function.__name__] = function
            return function

        mcp = MagicMock()
        mcp.tool.return_value = register
        register_spreadsheet_tools(mcp, AsyncMock(return_value=bridge))
        sheet = (await tools["spreadsheet_create"]("Params", doc))["name"]
        write = tools["spreadsheet_set_cell"]
        read = tools["spreadsheet_get_cell"]
        alias = tools["spreadsheet_set_alias"]
        listing = tools["spreadsheet_get_aliases"]
        assert (await listing(sheet, doc))["aliases"] == {}
        length = {"value": 25.0, "unit": "mm"}
        angle = {"value": 12.5, "unit": "deg"}
        double = {"value": 50.0, "unit": "mm"}
        assert (await write(sheet, "A1", "25 mm", doc))["computed"] == length
        await alias(sheet, "$A$1", "BoxLength", doc)
        assert (await write(sheet, "A2", "12.5 deg", doc))["computed"] == angle
        await alias(sheet, "A2", "BoxAngle", doc)
        assert (await listing(sheet, doc))["aliases"] == {
            "BoxLength": "A1",
            "BoxAngle": "A2",
        }
        assert (await read(sheet, "A1", doc))["alias"] == "BoxLength"
        assert (await read(sheet, "BoxAngle", doc))["computed"] == angle
        assert (await write(sheet, "B1", "=BoxLength * 2", doc))["computed"] == double
        formula = await read(sheet, "B1", doc)
        assert "BoxLength" in formula["value"] and formula["computed"] == double
        assert formula["alias"] is None
        data = await tools["spreadsheet_get_cell_range"](sheet, "A1", "B2", doc)
        assert data["cells"] == {"A1": length, "A2": angle, "B1": double, "B2": None}
        await tools["spreadsheet_bind_property"](
            sheet, "BoxLength", "Box", "Length", doc
        )
        assert (await write(sheet, "B2", "=<<steel>>", doc))["computed"] == "steel"
        assert (await write(sheet, "BoxLength", "3 cm", doc))["computed"] == {
            "value": 30.0,
            "unit": "mm",
        }
        assert (await read(sheet, "B1", doc))["computed"] == {
            "value": 60.0,
            "unit": "mm",
        }
        box = await bridge.execute_python(
            f"_result_ = FreeCAD.getDocument({doc!r}).getObject('Box').Length.Value"
        )
        assert box.success and box.result == 30.0
        with pytest.raises(ToolFailure):
            await read(sheet, "MissingAlias", doc)
        await tools["spreadsheet_clear_cell"](sheet, "A2", doc)
        assert (await listing(sheet, doc))["aliases"] == {"BoxLength": "A1"}
        assert (await read(sheet, "A2", doc))["computed"] is None
    finally:
        try:
            await bridge.execute_python(
                f"FreeCAD.closeDocument({doc!r})\n_result_ = True"
            )
        finally:
            await bridge.disconnect()
