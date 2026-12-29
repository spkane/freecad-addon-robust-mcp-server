"""Live ShapeString and recompute regression tests against FreeCAD."""

from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
import pytest_asyncio

from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.tools.documents import register_document_tools
from freecad_mcp.tools.draft import register_draft_tools
from freecad_mcp.tools.partdesign import register_partdesign_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


def _tools(bridge: XmlRpcBridge) -> dict[str, Callable[..., Awaitable[Any]]]:
    """Register the production tools against the live bridge."""

    class Registry:
        def __init__(self) -> None:
            self.tools: dict[str, Callable[..., Awaitable[Any]]] = {}

        def tool(self, **_kwargs: Any) -> Callable[..., Any]:
            def register(
                func: Callable[..., Awaitable[Any]],
            ) -> Callable[..., Awaitable[Any]]:
                self.tools[func.__name__] = func
                return func

            return register

    registry = Registry()

    async def get_bridge() -> XmlRpcBridge:
        return bridge

    register_draft_tools(registry, get_bridge)
    register_document_tools(registry, get_bridge)
    register_partdesign_tools(registry, get_bridge)
    return registry.tools


@pytest_asyncio.fixture
async def regression_document() -> AsyncIterator[tuple[XmlRpcBridge, str]]:
    """Connect a bridge and clean up a unique temporary document."""
    name = f"ShapeStringRegression_{uuid4().hex}"
    bridge = XmlRpcBridge(**integration_credentials())
    await bridge.connect()
    try:
        yield bridge, name
    finally:
        try:
            await bridge.execute_python(
                f"if {name!r} in FreeCAD.listDocuments(): "
                f"FreeCAD.closeDocument({name!r})\n_result_ = True"
            )
        finally:
            await bridge.disconnect()


@pytest.mark.asyncio
async def test_save_and_close_document_in_one_dispatch(
    regression_document: tuple[XmlRpcBridge, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Save-and-close persists pending edits through the XML-RPC override."""
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    bridge, name = regression_document
    path = tmp_path / f"{name}.FCStd"
    setup = await bridge.execute_python(
        f"""
doc = FreeCAD.newDocument({name!r})
box = doc.addObject("Part::Box", "Box")
box.Length = 10
doc.recompute()
doc.saveAs({str(path)!r})
box.Length = 23
doc.recompute()
_result_ = True
"""
    )
    assert setup.success, setup.error_traceback
    result = await _tools(bridge)["close_document"](name, save_changes=True)
    assert result == {"success": True, "saved": True}
    assert path.is_file()
    remaining = await bridge.execute_python(
        f"_result_ = {name!r} in FreeCAD.listDocuments()"
    )
    assert remaining.success and remaining.result is False
    persisted = await bridge.execute_python(
        f"""
doc = FreeCAD.openDocument({str(path)!r})
try:
    _result_ = doc.getObject("Box").Length.Value
finally:
    FreeCAD.closeDocument(doc.Name)
"""
    )
    assert persisted.success, persisted.error_traceback or persisted.stderr
    assert persisted.result == pytest.approx(23.0)


@pytest.mark.asyncio
async def test_save_and_close_refuses_partial_document(
    regression_document: tuple[XmlRpcBridge, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An externally linked document can be partial and must stay open."""
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    bridge, name = regression_document
    path = tmp_path / f"{name}.FCStd"
    parent_name = f"{name}Link"
    parent_path = tmp_path / f"{parent_name}.FCStd"
    try:
        setup = await bridge.execute_python(
            f"""
source = FreeCAD.newDocument({name!r})
linked = source.addObject("Part::Box", "Linked")
source.addObject("Part::Box", "Unlinked")
source.recompute()
source.saveAs({str(path)!r})
parent = FreeCAD.newDocument({parent_name!r})
parent.saveAs({str(parent_path)!r})
parent.addObject("App::Link", "ExternalBox").setLink(linked)
parent.recompute()
parent.save()
FreeCAD.closeDocument(parent.Name)
FreeCAD.closeDocument(source.Name)
preferences = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
previous = preferences.GetBool("NoPartialLoading", False)
preferences.SetBool("NoPartialLoading", False)
try:
    FreeCAD.openDocument({str(parent_path)!r})
finally:
    preferences.SetBool("NoPartialLoading", previous)
_result_ = FreeCAD.getDocument({name!r}).Partial
"""
        )
        assert setup.success and setup.result is True, setup.error_traceback
        original = path.read_bytes()
        with pytest.raises(ValueError, match="partially loaded"):
            await _tools(bridge)["close_document"](name, save_changes=True)
        remaining = await bridge.execute_python(
            f"_result_ = FreeCAD.getDocument({name!r}).Partial"
        )
        assert remaining.success and remaining.result is True
        assert path.read_bytes() == original
    finally:
        await bridge.execute_python(
            f"if {parent_name!r} in FreeCAD.listDocuments(): "
            f"FreeCAD.closeDocument({parent_name!r})\n_result_ = True"
        )


@pytest.mark.asyncio
async def test_document_wrapper_identity_changes_after_name_reuse(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """Real FreeCAD preserves wrapper identity for a live document, not a replacement."""
    bridge, name = regression_document
    result = await bridge.execute_python(
        f"""
original = FreeCAD.newDocument({name!r})
same = FreeCAD.getDocument({name!r}) is original
FreeCAD.closeDocument({name!r})
replacement = FreeCAD.newDocument({name!r})
_result_ = {{"same": same, "replacement_name": replacement.Name,
            "different": replacement is not original}}
"""
    )
    assert result.success, result.error_traceback
    assert result.result == {"same": True, "replacement_name": name, "different": True}


@pytest.mark.asyncio
async def test_shapestring_review_preserves_new_document_choice(
    regression_document: tuple[XmlRpcBridge, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A document activated after selection cannot receive a reviewed ShapeString."""
    bridge, name = regression_document
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    setup = await bridge.execute_python(
        f"""
import os
FreeCAD.newDocument({name!r})
FreeCAD.setActiveDocument("")
FreeCAD.ActiveDocument = None
fonts = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arial.ttf"]
_result_ = {{"font": next((f for f in fonts if os.path.exists(f)), None), "before": list(FreeCAD.listDocuments())}}
"""
    )
    assert setup.success, setup.error_traceback
    assert setup.result["font"], "No integration-test font available"
    before = set(setup.result["before"])

    async def execute_after_switch(code: str):
        switch = await bridge.execute_python(
            f"FreeCAD.setActiveDocument({name!r})\n_result_ = True"
        )
        assert switch.success, switch.error_traceback
        return await bridge.execute_python(code)

    proxy = SimpleNamespace(
        get_active_document=bridge.get_active_document,
        execute_python=execute_after_switch,
    )
    try:
        result = await _tools(cast("XmlRpcBridge", proxy))["draft_shapestring"](
            text="O", font_path=setup.result["font"]
        )
        check = await bridge.execute_python(
            f"""
docs = FreeCAD.listDocuments()
created = [d for n, d in docs.items() if n not in {sorted(before)!r}]
_result_ = {{"created": len(created), "object_in_created": bool(created and created[0].getObject({result["name"]!r})), "selected": FreeCAD.activeDocument().Name}}
"""
        )
        assert check.success, check.error_traceback
        assert check.result == {
            "created": 1,
            "object_in_created": True,
            "selected": name,
        }
    finally:
        await bridge.execute_python(
            f"for n in list(FreeCAD.listDocuments()):\n    if n not in {sorted(before)!r}: FreeCAD.closeDocument(n)\n_result_ = True"
        )


@pytest.mark.asyncio
async def test_shapestring_missing_font_restores_later_selection(
    regression_document: tuple[XmlRpcBridge, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed font check restores the document selected during review."""
    bridge, name = regression_document
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    setup = await bridge.execute_python(
        f'FreeCAD.newDocument({name!r})\nFreeCAD.setActiveDocument("")\n'
        "FreeCAD.ActiveDocument = None\n_result_ = list(FreeCAD.listDocuments())"
    )
    assert setup.success, setup.error_traceback
    before = set(setup.result)

    async def execute_after_switch(code: str):
        switch = await bridge.execute_python(
            f"FreeCAD.setActiveDocument({name!r})\n_result_ = True"
        )
        assert switch.success, switch.error_traceback
        return await bridge.execute_python(code)

    proxy = SimpleNamespace(
        get_active_document=bridge.get_active_document,
        execute_python=execute_after_switch,
    )
    try:
        with pytest.raises(ValueError):
            await _tools(cast("XmlRpcBridge", proxy))["draft_shapestring"](
                text="O", font_path="/nonexistent/freecad-review-font.ttf"
            )
        check = await bridge.execute_python("_result_ = FreeCAD.ActiveDocument.Name")
        assert check.success, check.error_traceback
        assert check.result == name
    finally:
        await bridge.execute_python(
            f"for n in list(FreeCAD.listDocuments()):\n    if n not in {sorted(before)!r}: FreeCAD.closeDocument(n)\n_result_ = True"
        )


@pytest.mark.asyncio
async def test_shapestring_new_document_remains_active_for_conversion(
    regression_document: tuple[XmlRpcBridge, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new ShapeString document remains usable by implicit-document tools."""
    bridge, _ = regression_document
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    setup = await bridge.execute_python(
        """
import os
FreeCAD.setActiveDocument("")
FreeCAD.ActiveDocument = None
fonts = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arial.ttf"]
_result_ = {"font": next((f for f in fonts if os.path.exists(f)), None), "before": list(FreeCAD.listDocuments())}
"""
    )
    assert setup.success, setup.error_traceback
    assert setup.result["font"], "No integration-test font available"
    before = set(setup.result["before"])
    try:
        tools = _tools(bridge)
        shape = await tools["draft_shapestring"](
            text="O", font_path=setup.result["font"]
        )
        solid = await tools["draft_extrude_shapestring"](shapestring_name=shape["name"])
        assert solid["volume"] > 0
        idle = await bridge.execute_python(
            "_result_ = FreeCAD.getActiveTransaction() is None"
        )
        assert idle.success and idle.result is True
        face = await tools["draft_shapestring_to_face"](shapestring_name=shape["name"])
        assert face["source"] == shape["name"]
        assert face["face_count"] > 0
    finally:
        await bridge.execute_python(
            f"for n in list(FreeCAD.listDocuments()):\n    if n not in {sorted(before)!r}: FreeCAD.closeDocument(n)\n_result_ = True"
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("has_previous", [False, True])
async def test_text_on_surface_uses_named_document_and_restores_selection(
    regression_document: tuple[XmlRpcBridge, str], has_previous: bool
) -> None:
    """A real Draft ShapeString is created in the named document, not the active one."""
    bridge, name = regression_document
    other = f"Other_{uuid4().hex}"
    setup = await bridge.execute_python(
        f"""
import Part
doc = FreeCAD.newDocument({name!r})
box = doc.addObject("Part::Feature", "Box")
box.Shape = Part.makeBox(100, 100, 10)
doc.recompute()
FreeCAD.newDocument({other!r})
if not {has_previous!r}:
    FreeCAD.setActiveDocument("")
    FreeCAD.ActiveDocument = None
_result_ = True
"""
    )
    assert setup.success, setup.error_traceback
    try:
        result = await _tools(bridge)["draft_text_on_surface"](
            text="O", target_face="Face6", target_object="Box", doc_name=name
        )
        check = await bridge.execute_python(
            f"""
_result_ = {{
    "selected": FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None,
    "internal": FreeCAD.activeDocument().Name if FreeCAD.activeDocument() else None,
    "target_result": bool(FreeCAD.getDocument({name!r}).getObject({result["name"]!r})),
    "other_objects": len(FreeCAD.getDocument({other!r}).Objects),
    "target_selected": bool(FreeCAD.GuiUp and any(
        obj.Document.Name == {name!r} for obj in FreeCADGui.Selection.getCompleteSelection()
    )),
}}
"""
        )
        assert check.success, check.error_traceback
        assert check.result == {
            "selected": other if has_previous else None,
            "internal": other if has_previous else None,
            "target_result": True,
            "other_objects": 0,
            "target_selected": False,
        }
    finally:
        await bridge.execute_python(
            f"if {other!r} in FreeCAD.listDocuments(): FreeCAD.closeDocument({other!r})\n_result_ = True"
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("rotate_body", [False, True])
@pytest.mark.parametrize(("text", "contours"), [("O", 2), ("B", 3), ("BOLT", 7)])
async def test_shapestring_conversion_preserves_name_contours_and_placement(
    rotate_body: bool,
    text: str,
    contours: int,
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """A named letter with a counter converts on the target body's own plane."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
import FreeCAD
doc = FreeCAD.newDocument({name!r})
doc.addObject("PartDesign::Body", "FirstBody")
target = doc.addObject("PartDesign::Body", "TargetBody")
if {rotate_body!r}:
    target.Placement = FreeCAD.Placement(FreeCAD.Vector(7, -5, 2),
    FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 30))
doc.recompute()
_result_ = doc.Name
"""
    )
    assert setup.success, setup.error_traceback
    tools = _tools(bridge)
    source = await tools["draft_shapestring"](
        text=text, size=8, name="LetterO", position=[10, 15, 3], doc_name=name
    )
    assert source["name"] != source["label"]
    if rotate_body:
        rotate = await bridge.execute_python(
            f"""
source = FreeCAD.getDocument({name!r}).getObject({source["name"]!r})
source.Placement = FreeCAD.Placement(FreeCAD.Vector(10, 15, 3),
FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 20))
source.Document.recompute()
_result_ = True
"""
        )
        assert rotate.success, rotate.error_traceback
    result = await tools["draft_shapestring_to_sketch"](
        shapestring_name=source["name"], body_name="TargetBody", doc_name=name
    )
    assert result["source"] == source["name"]
    assert result["wire_count"] == contours
    check = await bridge.execute_python(
        f"""
doc = FreeCAD.getDocument({name!r})
import Part
source = doc.getObject({source["name"]!r})
sketch = doc.getObject({result["name"]!r})
a = source.Shape.BoundBox
world_shape = sketch.Shape.copy()
world_shape.Placement = doc.getObject("TargetBody").getGlobalPlacement().multiply(world_shape.Placement)
b = world_shape.BoundBox
_result_ = {{
"source_edges": len(source.Shape.Edges),
"sketch_edges": len(sketch.Shape.Edges),
"wires": len(sketch.Shape.Wires),
"closed": all(wire.isClosed() for wire in sketch.Shape.Wires),
"state": list(sketch.State),
"null": sketch.Shape.isNull(),
"support_role": sketch.AttachmentSupport[0][0].Role,
"bbox_error": max(abs(getattr(a, key) - getattr(b, key))
                  for key in ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax")),
"length_error": abs(source.Shape.Length - world_shape.Length),
"sample_error": max(
    Part.Vertex(edge.valueAt(edge.FirstParameter + fraction *
                             (edge.LastParameter - edge.FirstParameter)))
    .distToShape(world_shape)[0]
    for edge in source.Shape.Edges for fraction in (0.0, 0.25, 0.5, 0.75, 1.0)
),
}}
"""
    )
    assert check.success, check.error_traceback
    assert check.result["source_edges"] == check.result["sketch_edges"]
    assert check.result["wires"] == contours
    assert check.result["closed"] and not check.result["null"]
    assert not {"Invalid", "Error"} & set(check.result["state"])
    assert check.result["support_role"] == "XY_Plane"
    if not rotate_body:
        assert check.result["bbox_error"] < 1e-6
    assert check.result["length_error"] < 1e-6
    assert check.result["sample_error"] < 1e-6
    assert (await tools["recompute_document"](doc_name=name))["success"]
    by_label = await tools["draft_shapestring_to_sketch"](
        shapestring_name="LetterO", sketch_name="StandaloneText", doc_name=name
    )
    assert by_label["source"] == source["name"]
    assert by_label["wire_count"] == contours
    with pytest.raises(ValueError, match="Invalid plane"):
        await tools["draft_shapestring_to_sketch"](
            shapestring_name=source["name"],
            body_name="TargetBody",
            plane="invalid",
            sketch_name="MustRollback",
            doc_name=name,
        )
    rollback = await bridge.execute_python(
        f"_result_ = FreeCAD.getDocument({name!r}).getObject('MustRollback') is None"
    )
    assert rollback.success and rollback.result is True


@pytest.mark.asyncio
async def test_invalid_attachment_is_reported_by_recompute(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """Recompute reports FreeCAD object failures even if the RPC succeeds."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
doc = FreeCAD.newDocument({name!r})
body = doc.addObject("PartDesign::Body", "Body")
sketch = doc.addObject("Sketcher::SketchObject", "InvalidSketch")
body.addObject(sketch)
sketch.AttachmentSupport = [(body.Origin.OriginFeatures[0], "")]
sketch.MapMode = "FlatFace"
doc.recompute()
_result_ = list(sketch.State)
"""
    )
    assert setup.success, setup.error_traceback
    assert "Invalid" in setup.result or "Error" in setup.result
    result = await _tools(bridge)["recompute_document"](doc_name=name)
    assert result["success"] is False
    assert any(obj["name"] == "InvalidSketch" for obj in result["invalid_objects"])


@pytest.mark.asyncio
async def test_trimmed_circle_edges_keep_boundaries(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """Two trimmed semicircles remain a single closed circular profile."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
import math
import Part
doc = FreeCAD.newDocument({name!r})
obj = doc.addObject("Part::Feature", "TrimmedCircle")
circle = Part.Circle(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 0, 1), 4)
obj.Shape = Part.Wire([Part.ArcOfCircle(circle, 0, math.pi).toShape(),
                   Part.ArcOfCircle(circle, math.pi, 2 * math.pi).toShape()])
doc.recompute()
_result_ = {{"edges": len(obj.Shape.Edges), "length": obj.Shape.Length}}
"""
    )
    assert setup.success, setup.error_traceback
    assert setup.result["edges"] == 2
    result = await _tools(bridge)["draft_shapestring_to_sketch"](
        shapestring_name="TrimmedCircle", doc_name=name
    )
    check = await bridge.execute_python(
        f"""
obj = FreeCAD.getDocument({name!r}).getObject({result["name"]!r})
_result_ = {{"wires": len(obj.Shape.Wires), "closed": all(w.isClosed() for w in obj.Shape.Wires),
        "edges": len(obj.Shape.Edges), "length": obj.Shape.Length}}
"""
    )
    assert check.success, check.error_traceback
    assert check.result["wires"] == 1 and check.result["closed"]
    assert check.result["edges"] == 2
    assert check.result["length"] == pytest.approx(setup.result["length"], abs=1e-6)


@pytest.mark.asyncio
async def test_converted_text_can_cut_a_partdesign_pocket(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """The converted text profile removes material and retains its counter."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
import FreeCAD
import Part
doc = FreeCAD.newDocument({name!r})
body = doc.addObject("PartDesign::Body", "Body")
base = body.newObject("PartDesign::Feature", "Base")
base.Shape = Part.makeBox(40, 30, 10)
doc.recompute()
_result_ = True
"""
    )
    assert setup.success, setup.error_traceback
    tools = _tools(bridge)
    source = await tools["draft_shapestring"](
        text="O", size=5, position=[5, 5, 10], doc_name=name
    )
    sketch = await tools["draft_shapestring_to_sketch"](
        shapestring_name=source["name"], body_name="Body", doc_name=name
    )
    pocket = await tools["pocket_sketch"](
        sketch_name=sketch["name"], length=2, doc_name=name
    )
    assert pocket["volume_removed"] > 0
    check = await bridge.execute_python(
        f"""
doc = FreeCAD.getDocument({name!r})
pocket = doc.getObject({pocket["name"]!r})
source = doc.getObject({source["name"]!r})
inner = min(source.Shape.Wires, key=lambda wire: wire.BoundBox.XLength * wire.BoundBox.YLength)
bounds = inner.BoundBox
counter = FreeCAD.Vector((bounds.XMin + bounds.XMax) / 2, (bounds.YMin + bounds.YMax) / 2, 9)
_result_ = {{"valid": pocket.Shape.isValid(), "null": pocket.Shape.isNull(),
         "state": list(pocket.State), "solids": len(pocket.Shape.Solids),
         "counter_inside": pocket.Shape.isInside(counter, 1e-7, True)}}
"""
    )
    assert check.success, check.error_traceback
    assert check.result["valid"] and not check.result["null"]
    assert not {"Invalid", "Error"} & set(check.result["state"])
    assert check.result["solids"] == 1
    assert check.result["counter_inside"]


@pytest.mark.asyncio
async def test_linked_shapestring_pocket_updates_after_edit(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """An editable source can drive a Part Design pocket through a binder."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
import FreeCAD
import Part
doc = FreeCAD.newDocument({name!r})
body = doc.addObject("PartDesign::Body", "Body")
base = body.newObject("PartDesign::Feature", "Base")
base.Shape = Part.makeBox(40, 30, 10)
doc.recompute()
_result_ = True
"""
    )
    assert setup.success, setup.error_traceback
    source = await _tools(bridge)["draft_shapestring"](
        text="O", size=5, position=[5, 5, 10], doc_name=name
    )
    result = await bridge.execute_python(
        f"""
import os
import time
def stage(label):
    os.write(2, (f"ShapeString regression: {{label}} ({{time.monotonic():.3f}})\\n").encode())
doc = FreeCAD.getDocument({name!r})
body = doc.getObject("Body")
source = doc.getObject({source["name"]!r})
stage("create binder")
binder = body.newObject("PartDesign::SubShapeBinder", "TextBinder")
binder.Support = [(source, [""])]
stage("recompute binder")
doc.recompute()
stage("create pocket")
pocket = body.newObject("PartDesign::Pocket", "Pocket")
pocket.Profile = binder
pocket.Length = 2
stage("recompute pocket")
doc.recompute()
stage("read initial shape")
first = {{"volume": pocket.Shape.Volume, "null": pocket.Shape.isNull(), "state": list(pocket.State)}}
source.String = "OO"
stage("recompute edited source")
doc.recompute()
stage("read updated shape")
_result_ = {{"before": first, "after": {{"volume": pocket.Shape.Volume,
         "null": pocket.Shape.isNull(), "state": list(pocket.State)}}}}
""",
        # Both text recomputes can exceed the default call timeout on shared CI.
        timeout_ms=90_000,
    )
    assert result.success, result.error_traceback or result.stderr
    before, after = result.result["before"], result.result["after"]
    assert not before["null"] and not after["null"]
    assert not {"Invalid", "Error"} & set(before["state"])
    assert not {"Invalid", "Error"} & set(after["state"])
    assert after["volume"] < before["volume"] < 40 * 30 * 10


@pytest.mark.asyncio
async def test_conversion_rejects_loose_edges_without_changing_document(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """A shape with extra edges is rejected rather than silently truncated."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
import Part
doc = FreeCAD.newDocument({name!r})
obj = doc.addObject("Part::Feature", "Source")
circle = Part.Wire([Part.makeCircle(4)])
loose = Part.makeLine(FreeCAD.Vector(10, 0, 0), FreeCAD.Vector(11, 0, 0))
obj.Shape = Part.makeCompound([circle, loose])
doc.recompute()
_result_ = {{"wires": len(obj.Shape.Wires), "edges": len(obj.Shape.Edges)}}
"""
    )
    assert setup.success, setup.error_traceback
    assert setup.result == {"wires": 1, "edges": 2}
    with pytest.raises(ValueError, match="edges outside"):
        await _tools(bridge)["draft_shapestring_to_sketch"](
            shapestring_name="Source", sketch_name="MustNotExist", doc_name=name
        )
    result = await bridge.execute_python(
        f"_result_ = FreeCAD.getDocument({name!r}).getObject('MustNotExist') is None"
    )
    assert result.success and result.result is True


@pytest.mark.asyncio
@pytest.mark.parametrize("plane", ["XY_Plane", "XZ_Plane", "YZ_Plane"])
async def test_conversion_uses_requested_body_plane(
    plane: str, regression_document: tuple[XmlRpcBridge, str]
) -> None:
    """A body sketch attaches to the origin plane requested by its role."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
doc = FreeCAD.newDocument({name!r})
doc.addObject("PartDesign::Body", "FirstBody")
doc.addObject("PartDesign::Body", "TargetBody")
doc.recompute()
_result_ = True
"""
    )
    assert setup.success, setup.error_traceback
    tools = _tools(bridge)
    source = await tools["draft_shapestring"](text="O", size=5, doc_name=name)
    sketch = await tools["draft_shapestring_to_sketch"](
        shapestring_name=source["name"],
        body_name="TargetBody",
        plane=plane,
        doc_name=name,
    )
    check = await bridge.execute_python(
        f"""
doc = FreeCAD.getDocument({name!r})
sketch = doc.getObject({sketch["name"]!r})
normal = sketch.getGlobalPlacement().Rotation.multVec(FreeCAD.Vector(0, 0, 1))
_result_ = {{"role": sketch.AttachmentSupport[0][0].Role,
        "normal": [normal.x, normal.y, normal.z], "null": sketch.Shape.isNull()}}
"""
    )
    assert check.success, check.error_traceback
    assert check.result["role"] == plane
    assert not check.result["null"]
    expected = {
        "XY_Plane": [0, 0, 1],
        "XZ_Plane": [0, -1, 0],
        "YZ_Plane": [1, 0, 0],
    }
    assert check.result["normal"] == pytest.approx(expected[plane], abs=1e-6)


@pytest.mark.asyncio
async def test_ambiguous_and_quoted_labels_are_handled(
    regression_document: tuple[XmlRpcBridge, str],
) -> None:
    """Ambiguous labels and quoted missing names return useful errors."""
    bridge, name = regression_document
    setup = await bridge.execute_python(
        f"""
import FreeCAD
doc = FreeCAD.newDocument({name!r})
a = doc.addObject('Part::Feature', 'First')
b = doc.addObject('Part::Feature', 'Second')
prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
previous = prefs.GetBool("DuplicateLabels", False)
try:
    prefs.SetBool("DuplicateLabels", True)
    a.Label = "Duplicate label"
    b.Label = "Duplicate label"
finally:
    prefs.SetBool("DuplicateLabels", previous)
_result_ = True
"""
    )
    assert setup.success, setup.error_traceback
    convert = _tools(bridge)["draft_shapestring_to_sketch"]
    with pytest.raises(ValueError, match="ambiguous"):
        await convert(shapestring_name="Duplicate label", doc_name=name)
    with pytest.raises(ValueError, match="ShapeString not found"):
        await convert(shapestring_name="Missing 'quoted' label", doc_name=name)
    check = await bridge.execute_python(
        f"_result_ = len(FreeCAD.getDocument({name!r}).Objects)"
    )
    assert check.success and check.result == 2


@pytest.mark.asyncio
async def test_recompute_reports_invalid_cross_document_dependency(
    tmp_path: Any,
) -> None:
    """Recompute includes invalid dependencies owned by another document."""
    suffix = uuid4().hex
    source_name = f"ExternalSource_{suffix}"
    target_name = f"ExternalTarget_{suffix}"
    bridge = XmlRpcBridge(**integration_credentials())
    await bridge.connect()
    try:
        setup = await bridge.execute_python(
            f"""
import FreeCAD
source = FreeCAD.newDocument({source_name!r})
body = source.addObject('PartDesign::Body', 'Body')
sketch = source.addObject('Sketcher::SketchObject', 'InvalidSketch')
body.addObject(sketch)
sketch.AttachmentSupport = [(body.Origin.OriginFeatures[0], '')]
sketch.MapMode = 'FlatFace'
source.recompute()
source.saveAs({str(tmp_path / "source.FCStd")!r})
target = FreeCAD.newDocument({target_name!r})
link = target.addObject('App::FeaturePython', 'ExternalLink')
link.addProperty('App::PropertyXLink', 'Source')
target.saveAs({str(tmp_path / "target.FCStd")!r})
link.Source = sketch
_result_ = list(sketch.State)
"""
        )
        assert setup.success, setup.error_traceback
        assert {"Invalid", "Error"} & set(setup.result)
        result = await _tools(bridge)["recompute_document"](doc_name=target_name)
        assert result["success"] is False
        assert any(
            obj["document"] == source_name and obj["name"] == "InvalidSketch"
            for obj in result["invalid_objects"]
        )
    finally:
        try:
            await bridge.execute_python(
                f"FreeCAD.closeDocument({target_name!r})\n"
                f"FreeCAD.closeDocument({source_name!r})\n_result_ = True"
            )
        finally:
            await bridge.disconnect()
