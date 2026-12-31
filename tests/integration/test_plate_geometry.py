"""Build benchmark plates through registered tools and inspect only final shapes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from math import pi
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.base import FreecadBridge
from freecad_mcp.bridge.private_scratch import private_scratch_directory
from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.tools.export import register_export_tools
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


_DOCUMENT_STATE = """
active = FreeCAD.ActiveDocument
_result_ = [active.Name if active else None, sorted(FreeCAD.listDocuments())]
"""


async def _run(bridge: FreecadBridge, code: str) -> Any:
    result = await bridge.execute_python(code)
    assert result.success, result.error_traceback
    return result.result


@asynccontextmanager
async def _document(bridge: FreecadBridge) -> AsyncIterator[str]:
    """Close only the fixture document and restore the previous active selection."""
    before = await _run(bridge, _DOCUMENT_STATE)
    previous = before[0]
    doc = await bridge.create_document("PlateTest_" + uuid4().hex)
    try:
        yield doc.name
    finally:
        await bridge.close_document(doc.name)
        if previous:
            await _run(bridge, f"FreeCAD.setActiveDocument({previous!r})")
        else:
            await _run(
                bridge, 'FreeCAD.setActiveDocument("")\nFreeCAD.ActiveDocument = None'
            )
        assert await _run(bridge, _DOCUMENT_STATE) == before


async def _step_measurements(
    bridge: FreecadBridge, tools: dict[str, Any], changes: dict[str, Any]
) -> dict[str, Any]:
    """Read only the published STEP bytes with an unrelated document active."""
    with private_scratch_directory(".freecad-mcp-plate-") as folder:
        path = str(Path(folder) / "plate.step")
        async with _document(bridge) as active:
            before = await _run(bridge, _DOCUMENT_STATE)
            assert before[0] == active
            async with _document(bridge) as source:
                name = await build_plate(tools, source, **changes)
                await _run(bridge, f"FreeCAD.setActiveDocument({active!r})")
                exported = await tools["export_step"](path, [name], source)
                assert exported["success"] and exported["object_count"] == 1
                assert (
                    await _run(bridge, "_result_ = FreeCAD.ActiveDocument.Name")
                    == active
                )

            # The originating document is gone before the independent reader runs.
            measured = await _run(
                bridge, f"import Part\nshape = Part.read({path!r})\n" + MEASURE_PLATE
            )
            assert await _run(bridge, _DOCUMENT_STATE) == before
            return measured


@pytest.mark.parametrize("step", [False, True], ids=["native", "step"])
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
    step: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Require a valid solid even for each deliberately incorrect plate."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    tools: dict[str, Any] = {}

    def register(func: Any) -> Any:
        tools[func.__name__] = func
        return func

    mcp = MagicMock()
    mcp.tool.return_value = register
    register_object_tools(mcp, AsyncMock(return_value=bridge))
    if step:
        # File review is tested separately. Only write to private scratch space.
        monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
        register_export_tools(mcp, AsyncMock(return_value=bridge))
    await bridge.connect()
    try:
        if step:
            measured = await _step_measurements(bridge, tools, changes)
        else:
            async with _document(bridge) as doc:
                name = await build_plate(tools, doc, **changes)
                measured = await _run(
                    bridge,
                    f"shape = FreeCAD.getDocument({doc!r}).getObject({name!r}).Shape\n"
                    + MEASURE_PLATE,
                )
    finally:
        await bridge.disconnect()

    assert measured["valid"] and measured["solids"] == 1
    if changes.get("right_x") == 87:
        assert measured["volume"] == pytest.approx((100 * 50 - 2 * pi * 4**2) * 6)
    if failure is None:
        assert_plate(measured)
    else:
        with pytest.raises(AssertionError, match=failure):
            assert_plate(measured)
