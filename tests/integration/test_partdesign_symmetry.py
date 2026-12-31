"""Live FreeCAD compatibility tests for Part Design extrusions and symmetry."""

import math
from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools.partdesign import register_partdesign_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


def _register_tools(
    bridge: SocketBridge | XmlRpcBridge,
) -> dict[str, Callable[..., Awaitable[dict[str, Any]]]]:
    """Register Part Design tools against a live bridge."""
    mcp = MagicMock()
    registered_tools: dict[str, Callable[..., Awaitable[dict[str, Any]]]] = {}

    def tool_decorator(
        **_kwargs: object,
    ) -> Callable[
        [Callable[..., Awaitable[dict[str, Any]]]],
        Callable[..., Awaitable[dict[str, Any]]],
    ]:
        def wrapper(
            func: Callable[..., Awaitable[dict[str, Any]]],
        ) -> Callable[..., Awaitable[dict[str, Any]]]:
            registered_tools[func.__name__] = func
            return func

        return wrapper

    mcp.tool = tool_decorator

    async def get_bridge() -> SocketBridge | XmlRpcBridge:
        return bridge

    register_partdesign_tools(mcp, get_bridge)
    return registered_tools


def _setup_code(doc_name: str, include_base_solid: bool) -> str:
    """Create a target body whose origin object names require role lookup."""
    return f"""
import FreeCAD
import Part

doc_name = {doc_name!r}
if doc_name in FreeCAD.listDocuments():
    FreeCAD.closeDocument(doc_name)
doc = FreeCAD.newDocument(doc_name)
# Legacy Revolution and Groove use document transactions and need recording.
doc.UndoMode = 1
# Force the target body's origin objects to receive numeric name suffixes.
doc.addObject("PartDesign::Body", "AxisNameOwner")
body = doc.addObject("PartDesign::Body", "Body")

if {include_base_solid!r}:
    base = body.newObject("PartDesign::Feature", "BaseFeature")
    base.Shape = Part.makeCylinder(
        12,
        20,
        FreeCAD.Vector(-10, 0, 0),
        FreeCAD.Vector(1, 0, 0),
    )

sketch = body.newObject("Sketcher::SketchObject", "Sketch")
points = [
    FreeCAD.Vector(-5, 5, 0),
    FreeCAD.Vector(5, 5, 0),
    FreeCAD.Vector(5, 8, 0),
    FreeCAD.Vector(-5, 8, 0),
]
for index, start in enumerate(points):
    sketch.addGeometry(Part.LineSegment(start, points[(index + 1) % 4]), False)
doc.recompute()
_result_ = {{"document": doc.Name, "sketch": sketch.Name}}
"""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool_name", "feature_type", "operation_argument", "include_base_solid"),
    [
        ("pad_sketch", "PartDesign::Pad", {"length": 10.0}, False),
        ("pocket_sketch", "PartDesign::Pocket", {"length": 10.0}, True),
        (
            "revolution_sketch",
            "PartDesign::Revolution",
            {"angle": 180.0},
            False,
        ),
        ("groove_sketch", "PartDesign::Groove", {"angle": 180.0}, True),
    ],
)
@pytest.mark.parametrize("symmetric", [True, False])
async def test_live_symmetric_property_selection(
    tool_name: str,
    feature_type: str,
    operation_argument: dict[str, float],
    include_base_solid: bool,
    symmetric: bool,
) -> None:
    """Invoke each production tool against the running FreeCAD release."""
    doc_name = f"McpSymmetry_{tool_name}_{uuid4().hex}"
    bridge = XmlRpcBridge(port=get_config().xmlrpc_port, **integration_credentials())
    await bridge.connect()

    try:
        setup = await bridge.execute_python(
            _setup_code(doc_name, include_base_solid),
        )
        assert setup.success, setup.error_traceback or setup.stderr

        tools = _register_tools(bridge)
        result = await tools[tool_name](
            sketch_name="Sketch",
            doc_name=doc_name,
            symmetric=symmetric,
            **operation_argument,
        )
        assert result["type_id"] == feature_type

        # Pocket cuts into the base solid, so its Shape keeps the base
        # bounding box; measure the cut tool (AddSubShape) instead.
        shape_expression = (
            "feature.AddSubShape" if tool_name == "pocket_sketch" else "feature.Shape"
        )
        inspection = await bridge.execute_python(
            f"""
doc = FreeCAD.getDocument({doc_name!r})
feature = doc.getObject({result["name"]!r})
properties = feature.PropertiesList
if "SideType" in properties:
    property_name = "SideType"
    value = str(feature.SideType)
elif "Midplane" in properties:
    property_name = "Midplane"
    value = bool(feature.Midplane)
elif "Symmetric" in properties:
    property_name = "Symmetric"
    value = bool(feature.Symmetric)
else:
    raise AssertionError("Feature exposes no supported symmetric property")
shape = {shape_expression}
_result_ = {{
    "property_name": property_name,
    "value": value,
    "shape_valid": bool(feature.Shape and feature.Shape.isValid()),
    "z_min": float(shape.BoundBox.ZMin),
    "z_max": float(shape.BoundBox.ZMax),
}}
"""
        )
        assert inspection.success, inspection.error_traceback or inspection.stderr
        expected_value: str | bool
        if inspection.result["property_name"] == "SideType":
            expected_value = "Symmetric" if symmetric else "One side"
        else:
            expected_value = symmetric
        assert inspection.result["value"] == expected_value
        assert inspection.result["shape_valid"] is True
        if tool_name == "pad_sketch":
            expected_z_min, expected_z_max = (-5.0, 5.0) if symmetric else (0.0, 10.0)
            assert inspection.result["z_min"] == pytest.approx(expected_z_min)
            assert inspection.result["z_max"] == pytest.approx(expected_z_max)
        elif tool_name == "pocket_sketch":
            assert result["volume_removed"] > 0.0
            # Pocket cuts opposite the sketch normal (-Z) by default.
            expected_z_min, expected_z_max = (-5.0, 5.0) if symmetric else (-10.0, 0.0)
            assert inspection.result["z_min"] == pytest.approx(expected_z_min)
            assert inspection.result["z_max"] == pytest.approx(expected_z_max)
    finally:
        await bridge.execute_python(
            f"""
if {doc_name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({doc_name!r})
_result_ = True
"""
        )
        await bridge.disconnect()


@pytest.mark.asyncio
async def test_live_pocket_symmetric_through_all() -> None:
    """Symmetric ThroughAll cuts must extend to both sides of the sketch plane.

    FreeCAD 1.1+ honours ``SideType="Symmetric"``, and FreeCAD 1.0.x applies
    ``Midplane`` for ``ThroughAll`` (unlike the UpTo* modes), so both property
    branches are supported: the mirrored prism must reach both sides of z=0
    whichever property the running release selects.
    """
    doc_name = f"McpSymmetry_pocket_through_{uuid4().hex}"
    bridge = XmlRpcBridge(port=get_config().xmlrpc_port, **integration_credentials())
    await bridge.connect()

    try:
        setup = await bridge.execute_python(_setup_code(doc_name, True))
        assert setup.success, setup.error_traceback or setup.stderr

        tools = _register_tools(bridge)
        result = await tools["pocket_sketch"](
            sketch_name="Sketch",
            doc_name=doc_name,
            length=10.0,
            type="ThroughAll",
            symmetric=True,
        )
        assert result["type_id"] == "PartDesign::Pocket"
        assert result["volume_removed"] > 0.0

        inspection = await bridge.execute_python(
            f"""
doc = FreeCAD.getDocument({doc_name!r})
feature = doc.getObject({result["name"]!r})
properties = feature.PropertiesList
if "SideType" in properties:
    property_name = "SideType"
    is_symmetric = str(feature.SideType) == "Symmetric"
elif "Midplane" in properties:
    property_name = "Midplane"
    is_symmetric = bool(feature.Midplane)
elif "Symmetric" in properties:
    property_name = "Symmetric"
    is_symmetric = bool(feature.Symmetric)
else:
    raise AssertionError("Feature exposes no supported symmetric property")
box = feature.AddSubShape.BoundBox
_result_ = {{
    "property_name": property_name,
    "is_symmetric": is_symmetric,
    "shape_valid": bool(feature.Shape.isValid()),
    "z_min": float(box.ZMin),
    "z_max": float(box.ZMax),
}}
"""
        )
        assert inspection.success, inspection.error_traceback or inspection.stderr
        assert inspection.result["is_symmetric"] is True
        assert inspection.result["shape_valid"] is True
        assert inspection.result["z_min"] < 0.0 < inspection.result["z_max"]
    finally:
        await bridge.execute_python(
            f"""
if {doc_name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({doc_name!r})
_result_ = True
"""
        )
        await bridge.disconnect()


@pytest.mark.asyncio
async def test_live_pocket_symmetric_up_to_first() -> None:
    """Legacy FreeCAD must reject this mode; modern FreeCAD cuts both sides."""
    doc_name = f"McpSymmetry_pocket_first_{uuid4().hex}"
    probe_name = f"{doc_name}_probe"
    bridge = XmlRpcBridge(port=get_config().xmlrpc_port, **integration_credentials())
    await bridge.connect()
    try:
        probe = await bridge.execute_python(
            f"""
doc = FreeCAD.newDocument({probe_name!r})
try:
    feature = doc.addObject("PartDesign::Pocket", "Probe")
    _result_ = {{"side_type": "SideType" in feature.PropertiesList}}
finally:
    FreeCAD.closeDocument({probe_name!r})
"""
        )
        assert probe.success, probe.error_traceback or probe.stderr
        setup = await bridge.execute_python(_setup_code(doc_name, True))
        assert setup.success, setup.error_traceback or setup.stderr
        tools = _register_tools(bridge)
        arguments = {
            "sketch_name": "Sketch",
            "doc_name": doc_name,
            "length": 10.0,
            "type": "UpToFirst",
            "symmetric": True,
        }
        if not probe.result["side_type"]:
            with pytest.raises(ValueError, match="Midplane fallback"):
                await tools["pocket_sketch"](**arguments)
            inspection = await bridge.execute_python(
                f"""
doc = FreeCAD.getDocument({doc_name!r})
_result_ = {{"pockets": [obj.Name for obj in doc.Objects
                        if obj.TypeId == "PartDesign::Pocket"]}}
"""
            )
            assert inspection.success, inspection.error_traceback or inspection.stderr
            assert inspection.result["pockets"] == []
        else:
            result = await tools["pocket_sketch"](**arguments)
            inspection = await bridge.execute_python(
                f"""
feature = FreeCAD.getDocument({doc_name!r}).getObject({result["name"]!r})
box = feature.AddSubShape.BoundBox
_result_ = {{"valid": bool(feature.Shape.isValid()),
            "z_min": float(box.ZMin), "z_max": float(box.ZMax)}}
"""
            )
            assert inspection.success, inspection.error_traceback or inspection.stderr
            assert inspection.result["valid"] is True
            assert result["volume_removed"] > 0.0
            assert inspection.result["z_min"] < 0.0 < inspection.result["z_max"]
    finally:
        await bridge.execute_python(
            f"""
for name in ({doc_name!r}, {probe_name!r}):
    if name in FreeCAD.listDocuments():
        FreeCAD.closeDocument(name)
_result_ = True
"""
        )
        await bridge.disconnect()


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
async def test_verified_extrusions(
    bridge_type: type[SocketBridge | XmlRpcBridge],
) -> None:
    """Inspect actual history, Tip and geometry after failure, no cut and success."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    await bridge.connect()
    name = "Verified_" + uuid4().hex
    tools = _register_tools(bridge)

    async def run(code: str) -> Any:
        result = await bridge.execute_python(code)
        assert result.success, result.error_traceback or result.stderr
        return result.result

    async def state() -> Any:
        return await run(f"""
doc = FreeCAD.getDocument({name!r})
body = doc.getObject("Body")
shape = body.Shape
_result_ = [body.Tip.Name if body.Tip else None,
            sorted(obj.Name for obj in doc.Objects), doc.UndoCount, doc.UndoMode,
            doc.HasPendingTransaction, FreeCAD.getActiveTransaction() is not None,
            0 if shape.isNull() else shape.Volume]
""")

    try:
        await bridge.create_document(name)
        recording = await run(f"""
doc = FreeCAD.getDocument({name!r})
if not FreeCAD.GuiUp:
    doc.UndoMode = 0
_result_ = doc.UndoMode
""")
        await tools["create_partdesign_body"](name="Body", doc_name=name)
        await tools["create_sketch"]("Body", name="OpenProfile", doc_name=name)
        await tools["add_sketch_line"]("OpenProfile", 0, 0, 4, 0, doc_name=name)
        empty = await state()
        assert empty[3:6] == [recording, False, False]
        with pytest.raises(ToolFailure, match="Pad"):
            await tools["pad_sketch"]("OpenProfile", 10, name="BadPad", doc_name=name)
        assert await state() == empty
        await tools["create_sketch"]("Body", name="Disc", doc_name=name)
        await tools["add_sketch_circle"]("Disc", 0, 0, 10, doc_name=name)
        pad = await tools["pad_sketch"]("Disc", 10, doc_name=name)
        assert pad["committed"] and pad["solid_count"] == 1
        assert pad["volume_before"] == 0
        assert pad["volume_change"] == pytest.approx(1000 * math.pi)
        await run(f"""
import Part
doc = FreeCAD.getDocument({name!r})
sketch = doc.Body.newObject("Sketcher::SketchObject", "Bore")
sketch.addGeometry(Part.Circle(FreeCAD.Vector(),FreeCAD.Vector(0,0,1),3), False)
sketch.Placement = FreeCAD.Placement(FreeCAD.Vector(0,0,10),FreeCAD.Rotation())
doc.recompute()
_result_ = True
""")
        before = await state()
        assert before[0] == pad["name"]
        pocket = tools["pocket_sketch"]
        miss = await pocket("Bore", 5, reversed=True, doc_name=name)
        assert not miss["committed"] and "no material" in miss["warning"]
        assert miss["volume_removed"] == pytest.approx(0, abs=1e-6)
        assert await state() == before
        cut = await pocket("Bore", 5, doc_name=name)
        assert cut["committed"] and "warning" not in cut
        assert cut["solid_count"] == 1
        assert cut["volume_removed"] == pytest.approx(45 * math.pi)
        assert cut["volume_change"] == -cut["volume_removed"]
        after = await state()
        assert after[0] == cut["name"] and after[0] in after[1]
        assert after[2] == before[2] + int(before[3] == 1)
        assert after[3:6] == before[3:6] == [empty[3], False, False]
        assert after[6] == pytest.approx(955 * math.pi)
        assert after[6] == cut["volume_after"]
        assert before[6] == cut["volume_before"]
    finally:
        try:
            await run(f"""
if {name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({name!r})
_result_ = True
""")
        finally:
            await bridge.disconnect()
