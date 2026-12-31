"""Build benchmark plates through registered tools and inspect only final shapes."""

from math import pi
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.tools.objects import register_object_tools
from tests.integration.auth_support import integration_credentials
from tests.integration.plate_geometry import MEASURE_PLATE, assert_plate

pytestmark = pytest.mark.integration


async def build_plate(
    tools: dict[str, Any],
    doc: str,
    *,
    right_x: float = 85,
    radius: float = 4,
    bottom: float = -1,
    missing: bool = False,
    width: float = 50,
) -> str:
    """Cut one or two bores in translated stock and return the final object name."""
    plate = await tools["create_box"](100, width, 6, doc_name=doc)
    await tools["set_placement"](plate["name"], [10, -5, 2], doc_name=doc)
    for x, r, z in [(15, 4, -1), (right_x, radius, bottom)]:
        cutter = await tools["create_cylinder"](r, 8, doc_name=doc)
        await tools["set_placement"](cutter["name"], [10 + x, 20, 2 + z], doc_name=doc)
        plate = await tools["boolean_operation"](
            "cut", plate["name"], cutter["name"], doc_name=doc
        )
        if missing:
            break
    return str(plate["name"])


@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
@pytest.mark.parametrize(
    ("changes", "failure"),
    [
        pytest.param({}, None, id="nominal"),
        pytest.param({"right_x": 85.04}, None, id="within-tolerance"),
        pytest.param({"right_x": 85.06}, "hole center", id="outside-tolerance"),
        pytest.param({"right_x": 87}, "hole center", id="shifted-2mm"),
        pytest.param({"missing": True}, "hole count", id="missing"),
        pytest.param({"bottom": 0.01}, "through-hole openings", id="blind"),
        pytest.param({"radius": 3.96}, "hole diameter", id="undersized"),
        pytest.param({"width": 50.1}, "plate dimensions", id="wrong-width"),
    ],
)
async def test_plate_geometry(
    bridge_type: type[SocketBridge] | type[XmlRpcBridge],
    changes: dict[str, Any],
    failure: str | None,
) -> None:
    """Require a valid solid even for each deliberately incorrect plate."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    doc = "PlateTest_" + uuid4().hex
    tools: dict[str, Any] = {}

    def register(func: Any) -> Any:
        tools[func.__name__] = func
        return func

    mcp = MagicMock()
    mcp.tool.return_value = register
    register_object_tools(mcp, AsyncMock(return_value=bridge))
    await bridge.connect()
    try:
        await bridge.create_document(doc)
        try:
            name = await build_plate(tools, doc, **changes)
            result = await bridge.execute_python(
                f"shape = FreeCAD.getDocument({doc!r}).getObject({name!r}).Shape\n"
                + MEASURE_PLATE
            )
            assert result.success, result.error_traceback
            measured = result.result
            assert measured["valid"] and measured["solids"] == 1
            if changes.get("right_x") == 87:
                assert measured["volume"] == pytest.approx(
                    (100 * 50 - 2 * pi * 4**2) * 6
                )
            if failure is None:
                assert_plate(measured)
            else:
                with pytest.raises(AssertionError, match=failure):
                    assert_plate(measured)
        finally:
            closed = await bridge.execute_python(f"FreeCAD.closeDocument({doc!r})")
            assert closed.success, closed.error_traceback
    finally:
        await bridge.disconnect()
