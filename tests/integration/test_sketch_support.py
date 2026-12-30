"""Check world-space sketch frames and rejection against live FreeCAD."""

from math import sqrt
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.errors import ToolFailure
from tests.integration.auth_support import integration_credentials
from tests.integration.test_partdesign_symmetry import _register_tools

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
async def test_sketch_support(
    bridge_type: type[SocketBridge] | type[XmlRpcBridge],
) -> None:
    """Resolve the second body's own references and never leave a failed sketch."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    await bridge.connect()
    name = "SketchSupport" + uuid4().hex
    try:
        setup = await bridge.execute_python(f"""
import Part
d = FreeCAD.newDocument({name!r})
d.UndoMode = 1
first = d.addObject("PartDesign::Body", "First")
first.newObject("PartDesign::Plane", "Foreign")
curved = first.newObject("PartDesign::Feature", "Cylinder")
curved.Shape = Part.makeCylinder(3, 5)
b = d.addObject("PartDesign::Body", "Target")
V = FreeCAD.Vector
b.Placement = FreeCAD.Placement(V(10,20,30), FreeCAD.Rotation(V(0,0,1),90))
base = b.newObject("PartDesign::Feature", "BaseSolid")
base.Shape = Part.makeBox(7,9,11,V(3,4,5))
datum = b.newObject("PartDesign::Plane", "Tilt")
datum.Label = "Inclined plane"
datum.Placement = FreeCAD.Placement(V(2,3,4), FreeCAD.Rotation(V(1,0,0),30))
a = b.newObject("PartDesign::Plane", "One")
c = first.newObject("PartDesign::Plane", "Two")
converted = d.addObject("PartDesign::Body", "Converted")
spline = converted.newObject("PartDesign::Feature", "SplineSolid")
spline.Shape = Part.makeBox(4,5,6).toNurbs()
assert isinstance(spline.Shape.Faces[5].Surface, Part.BSplineSurface)
prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
old = prefs.GetBool("DuplicateLabels", False)
try:
    prefs.SetBool("DuplicateLabels", True)
    a.Label = c.Label = "Shared plane"
finally:
    prefs.SetBool("DuplicateLabels", old)
d.recompute()
_result_ = {{o.Role: o.Name for o in b.Origin.OriginFeatures if o.TypeId == "App::Plane"}}
""")
        assert setup.success, setup.error_traceback
        planes = setup.result
        assert planes["XZ_Plane"] != "XZ_Plane"
        tools = _register_tools(bridge)
        create = tools["create_sketch"]
        for role, normal in [
            ("XZ_Plane", [1, 0, 0]),
            ("XY_Plane", [0, 0, 1]),
            ("YZ_Plane", [0, 1, 0]),
        ]:
            result = await create("Target", role, doc_name=name)
            observed = await bridge.execute_python(f"""
sk = FreeCAD.getDocument({name!r}).getObject({result["name"]!r})
links = sk.AttachmentSupport if hasattr(sk, "AttachmentSupport") else sk.Support
_result_ = [sk.MapMode, [link[0].Name for link in links if link[0]]]
""")
            assert observed.result == ["FlatFace", [planes[role]]], (
                observed.error_traceback
            )
            assert result["attached_to"]["name"] == planes[role]
            assert result["map_mode"] == "FlatFace"
            assert result["origin"] == pytest.approx([10, 20, 30])
            assert result["normal"] == pytest.approx(normal)
        numbered = await create("Target", planes["XZ_Plane"], doc_name=name)
        assert numbered["attached_to"]["name"] == planes["XZ_Plane"]
        for ref in ("Tilt", "Inclined plane"):
            result = await create("Target", ref, doc_name=name)
            assert result["attached_to"]["name"] == "Tilt"
            assert result["origin"] == pytest.approx([7, 22, 34])
            assert result["normal"] == pytest.approx([0.5, 0, sqrt(3) / 2])
        datum = await tools["create_datum_plane"](
            "Target", 6, "XZ_Plane", doc_name=name
        )
        offset = await create("Target", datum["name"], doc_name=name)
        assert offset["origin"] == pytest.approx([16, 20, 30])
        assert offset["normal"] == pytest.approx([1, 0, 0])
        face = await create("Target", "Face1", doc_name=name)
        assert face["attached_to"]["name"] == "BaseSolid"
        assert face["attached_to"]["sub_element"] == "Face1"
        assert face["origin"] == pytest.approx([10, 23, 30])
        assert face["normal"] == pytest.approx([0, -1, 0])
        converted = await create("Converted", "Face6", doc_name=name)
        assert converted["attached_to"]["name"] == "SplineSolid"
        assert converted["origin"] == pytest.approx([0, 0, 6])
        assert converted["normal"] == pytest.approx([0, 0, 1])
        standalone = await create(plane="XZ", doc_name=name)
        assert standalone["attached_to"] is None
        assert standalone["normal"] == pytest.approx([0, -1, 0])
        by_name = await create("Target", "One", doc_name=name)
        assert by_name["attached_to"]["label"] == "Shared plane"
        snapshot = f"_result_ = [o.Name for o in FreeCAD.getDocument({name!r}).Objects]"
        before = await bridge.execute_python(snapshot)
        with pytest.raises(ToolFailure, match="planar face"):
            await create("First", "Face1", doc_name=name)
        with pytest.raises(ToolFailure, match="ambiguous"):
            await create("Target", "Shared plane", doc_name=name)
        for body, ref in [
            ("Target", "Foreign"),
            ("Target", "BaseSolid"),
            ("Target", "Face999"),
            ("Target", "Unknown"),
            (None, "Face1"),
            (None, "Unknown"),
        ]:
            with pytest.raises(ToolFailure):
                await create(body, ref, doc_name=name)
        after = await bridge.execute_python(snapshot)
        assert before.success and after.success and after.result == before.result
    finally:
        try:
            await bridge.execute_python(
                f"FreeCAD.closeDocument({name!r})\n_result_ = True"
            )
        finally:
            await bridge.disconnect()
