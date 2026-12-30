"""Measure Boolean and dress-up geometry in real FreeCAD over both RPCs."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools.objects import register_object_tools
from freecad_mcp.tools.partdesign import register_partdesign_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration
Model = tuple[str, dict[str, Any], Callable[[str], Awaitable[Any]]]


@pytest.fixture(params=[SocketBridge, XmlRpcBridge])
async def model(request: pytest.FixtureRequest) -> AsyncIterator[Model]:
    """Give each case its own document and registered production tools."""
    config = get_config()
    port = config.socket_port if request.param is SocketBridge else config.xmlrpc_port
    bridge = request.param(
        host=config.socket_host, port=port, **integration_credentials()
    )
    doc = "FeatureTest_" + uuid4().hex
    tools: dict[str, Any] = {}

    def register(func: Any) -> Any:
        tools[func.__name__] = func
        return func

    async def run(code: str) -> Any:
        result = await bridge.execute_python(
            f"d = FreeCAD.getDocument({doc!r})\n" + code
        )
        assert result.success, result.error_traceback
        return result.result

    await bridge.connect()
    try:
        mcp = MagicMock()
        mcp.tool.return_value = register
        register_object_tools(mcp, AsyncMock(return_value=bridge))
        register_partdesign_tools(mcp, AsyncMock(return_value=bridge))
        await bridge.create_document(doc)
        await run("""
import Part
if not FreeCAD.GuiUp:
    d.UndoMode = 0
for name, x in [("Block", 0), ("Overlap", 4), ("Far", 30), ("Cover", 0)]:
    box = d.addObject("Part::Box", name)
    box.Placement = FreeCAD.Placement(FreeCAD.Vector(x,0,0), FreeCAD.Rotation())
body = d.addObject("PartDesign::Body", "Body")
base = body.newObject("PartDesign::Feature", "BaseSolid")
base.Shape = Part.makeBox(10,10,10)
d.recompute()
_result_ = True
""")
        yield doc, tools, run
    finally:
        try:
            await bridge.execute_python(
                f"FreeCAD.closeDocument({doc!r})\n_result_ = True"
            )
        finally:
            await bridge.disconnect()


_STATE = """
_result_ = [sorted(o.Name for o in d.Objects), d.Body.Tip.Name,
            d.UndoCount, d.UndoMode, d.HasPendingTransaction,
            FreeCAD.getActiveTransaction() is not None,
            [[o.State, o.Shape.isValid(), o.Shape.Volume, o.Visibility]
             for o in [d.Block, d.Far, d.Cover, d.Body, d.BaseSolid]]]
"""


async def test_verified_booleans(model: Model) -> None:
    """Empty intersections, complete removal and missed cuts must not persist."""
    doc, tools, run = model
    boolean = tools["boolean_operation"]
    before = await run(_STATE)
    for operation, second in [("common", "Far"), ("cut", "Cover"), ("cut", "Far")]:
        with pytest.raises(ToolFailure):
            await boolean(operation, "Block", second, doc_name=doc)
        assert await run(_STATE) == before
    with pytest.raises(ToolFailure):
        await tools["common_all"](["Block", "Overlap", "Far"], doc_name=doc)
    assert await run(_STATE) == before
    # Pending changes must be included in the baseline.
    await run("d.Block.Length = 12\n_result_ = True")
    cut = await boolean("cut", "Block", "Overlap", doc_name=doc)
    assert cut["committed"] and cut["solid_count"] == 1
    assert cut["volume_before"] == pytest.approx(1200)
    assert cut["volume"] == pytest.approx(400)
    assert cut["volume_removed"] == pytest.approx(800)
    stored = await run(f"_result_ = d.getObject({cut['name']!r}).Shape.Volume")
    assert stored == pytest.approx(400)
    union = await boolean("fuse", "Block", "Far", doc_name=doc)
    assert union["solid_count"] == 2 and union["volume"] == pytest.approx(2200)
    common = await boolean("common", "Block", "Overlap", doc_name=doc)
    assert common["volume"] == pytest.approx(800)
    for tool, expected in [("fuse_all", 1400), ("common_all", 600)]:
        result = await tools[tool](["Block", "Overlap", "Cover"], doc_name=doc)
        assert result["volume"] == pytest.approx(expected)


async def test_small_contained_cut(model: Model) -> None:
    """A small internal cavity must survive volume subtraction on a large solid."""
    doc, tools, run = model
    await run("""
d.Block.Length = d.Block.Width = d.Block.Height = 1000
d.Overlap.Length = 10.1
d.Overlap.Width = d.Overlap.Height = 1
d.Overlap.Placement = FreeCAD.Placement(FreeCAD.Vector(2,2,2), FreeCAD.Rotation())
_result_ = True
""")
    cut = await tools["boolean_operation"]("cut", "Block", "Overlap", doc_name=doc)
    assert cut["volume_removed"] == pytest.approx(10.1)
    assert cut["committed"] and cut["solid_count"] == 1


@pytest.mark.parametrize("tool", ["fillet_edges", "chamfer_edges"])
async def test_verified_edges(model: Model, tool: str) -> None:
    """A kernel failure restores the base and tip before the next valid edit."""
    doc, tools, run = model
    edit = tools[tool]
    before = await run(_STATE)
    for obj in ["Block", "BaseSolid"]:
        with pytest.raises(ToolFailure):
            await edit(obj, 30.0, ["Edge1"], doc_name=doc)
        assert await run(_STATE) == before
        with pytest.raises(ToolFailure, match="Edge"):
            await edit(obj, 1.0, ["Edge99"], doc_name=doc)
        assert await run(_STATE) == before
    single = await edit("Block", 1.0, ["Edge1"], doc_name=doc)
    assert single["committed"] and 0 < single["volume"] < 1000
    result = await edit("BaseSolid", 1.0, doc_name=doc)
    assert result["committed"] and result["solid_count"] == 1
    assert 0 < result["volume"] < single["volume"]
    actual = await run("_result_ = [d.Body.Tip.Name, d.Body.Shape.Volume]")
    assert actual[0] == result["name"]
    assert actual[1] == pytest.approx(result["volume"])
    committed = await run(_STATE)
    with pytest.raises(ToolFailure, match="Tip"):
        await edit("BaseSolid", 1.0, ["Edge1"], doc_name=doc)
    assert await run(_STATE) == committed
