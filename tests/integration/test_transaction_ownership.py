"""Exercise edit ownership on an idle, disposable FreeCAD instance."""

import os
from typing import Any
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.errors import BridgeFailure
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
async def test_edit_ownership(bridge_type: type[SocketBridge | XmlRpcBridge]) -> None:
    """Compare real values, pending edits and history across separate requests."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    await bridge.connect()
    a, b = (f"McpEdit_{uuid4().hex}" for _ in range(2))

    async def run(code: str) -> Any:
        result = await bridge.execute_python(code)
        assert result.success, result.error_traceback or result.stderr
        return result.result

    docs = f"a, b = FreeCAD.getDocument({a!r}), FreeCAD.getDocument({b!r})\n"

    async def state() -> Any:
        return await run(
            docs
            + """
_result_ = [FreeCAD.getActiveTransaction(), [
    [d.Box.Length.Value, list(d.UndoNames), list(d.RedoNames),
     d.HasPendingTransaction, getattr(d, 'getBookedTransactionID', lambda: 0)(),
     d.UndoMode] for d in (a, b)]]
"""
        )

    try:
        if await run(
            "_result_ = bool(FreeCAD.listDocuments() or FreeCAD.getActiveTransaction())"
        ):
            if os.getenv("FREECAD_REQUIRE_IDLE") == "1":
                pytest.fail("Expected an idle instance before transaction tests")
            pytest.skip("Requires an idle instance without open documents")
        try:
            await run(f"""
for name in ({a!r}, {b!r}):
    d = FreeCAD.newDocument(name)
    d.addObject('Part::Box', 'Box')
    d.recompute()
FreeCAD.setActiveDocument({a!r})
_result_ = True
""")
            initial = await state()
            bad = {"Length": 25, "Width": [1, 2]}
            with pytest.raises(BridgeFailure, match=r"restored.*Width"):
                await bridge.edit_object("Box", bad, a)
            assert await state() == initial
            if initial[1][0][-1] == 0:
                await bridge.edit_object("Box", {"Length": 15}, a)
                assert (await state())[1][0] == [15, [], [], False, 0, 0]

            await run(docs + "a.UndoMode = b.UndoMode = 1\n_result_ = True")
            for length in (11, 12):
                await bridge.edit_object("Box", {"Length": length}, a)
            edited = await state()
            assert edited[0] is None
            assert edited[1][0][:3] == [12, ["Edit Object"] * 2, []]
            await bridge.edit_object("Box", {}, a)
            with pytest.raises(BridgeFailure, match=r"restored.*Width"):
                await bridge.edit_object("Box", bad, a)
            assert await state() == edited
            await run(docs + "a.undo()\n_result_ = True")
            assert (await state())[1][0][:3] == [11, ["Edit Object"], ["Edit Object"]]
            undone = await state()
            with pytest.raises(BridgeFailure):
                await bridge.edit_object("Box", bad, b)
            assert await state() == undone
            assert await run("_result_ = FreeCAD.ActiveDocument.Name") == a
            await bridge.edit_object("Box", {"Length": 18}, b)
            _, (first, second) = await state()
            assert first == undone[1][0]
            assert second[:2] == [18, ["Edit Object"]]
            assert await run("_result_ = FreeCAD.ActiveDocument.Name") == a
            await run(docs + "a.redo()\n_result_ = True")
            _, (first, second) = await state()
            assert first == edited[1][0] and second[0] == 18
            await run(docs + "b.undo()\n_result_ = True")
            assert (await state())[1][1][0] == 10

            # FreeCAD can record a setter even when the dimension is unchanged.
            await bridge.edit_object("Box", {"Length": 12}, a)
            active, (first, _) = await state()
            assert active is None and first[0] == 12
            assert first[1] in (["Edit Object"] * 2, ["Edit Object"] * 3)
            if len(first[1]) == 3:
                await run(docs + "a.undo()\n_result_ = True")
                assert (await state())[1][0][0] == 12

            for owner in ("a", "b"):
                await run(docs + f"{owner}.openTransaction('User')\n_result_ = True")
                for change in ("", f"{owner}.Box.Length = 19"):
                    await run(docs + change + "\n_result_ = True")
                    pending = await state()
                    for target in (a, b):
                        for props in ({"Length": 13}, {"Length": 14}, {}, bad):
                            with pytest.raises(
                                BridgeFailure, match="active FreeCAD transaction"
                            ):
                                await bridge.edit_object("Box", props, target)
                            assert await state() == pending
                await run(docs + f"{owner}.abortTransaction()\n_result_ = True")
                assert [row[0] for row in (await state())[1]] == [12, 10]

            # The first recorded write can consume the target's own redo entry
            # even when abort restores the property and the undo stack.
            await run(docs + "a.undo()\n_result_ = True")
            before = await state()
            assert before[1][0][2]
            with pytest.raises(BridgeFailure, match=r"restored.*Width"):
                await bridge.edit_object("Box", bad, a)
            after = await state()
            assert after[1][0][2] in ([], before[1][0][2])
            assert after[1][0][:2] == before[1][0][:2]
            assert after[1][0][3:] == before[1][0][3:]
            assert after[0] is None and after[1][1] == before[1][1]
        finally:
            await run(f"""
for name in ({a!r}, {b!r}):
    if name in FreeCAD.listDocuments():
        FreeCAD.closeDocument(name)
_result_ = True
""")
    finally:
        await bridge.disconnect()


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
async def test_atomic_properties(
    bridge_type: type[SocketBridge | XmlRpcBridge],
) -> None:
    """Verify Pad preflight, typed read-back and rollback of compound edits."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    name = f"McpProperties_{uuid4().hex}"
    await bridge.connect()

    async def run(code: str) -> Any:
        result = await bridge.execute_python(code)
        assert result.success, result.error_traceback or result.stderr
        return result.result

    async def snapshot() -> Any:
        return await run(f"""
d = FreeCAD.getDocument({name!r})
x = d.Box
_result_ = [d.Pad.Length.Value, d.Pad.Shape.Volume, x.Length.Value,
            x.Width.Value, x.ExpressionEngine, list(x.Placement.Base),
            list(x.Placement.Rotation.Q), x.Reference.Name if x.Reference else None,
            [item.Name for item in x.Related],
            [x.SupportRef[0].Name, x.SupportRef[1]] if x.SupportRef else None,
            [[target.Name, subs] for target, subs in x.FaceRefs],
            list(d.UndoNames), list(d.RedoNames), FreeCAD.getActiveTransaction()]
""")

    try:
        if await run(
            "_result_ = bool(FreeCAD.listDocuments() or FreeCAD.getActiveTransaction())"
        ):
            if os.getenv("FREECAD_REQUIRE_IDLE") == "1":
                pytest.fail("Expected an idle instance before property tests")
            pytest.skip("Requires an idle instance without open documents")
        await run(f"""
import Part, Sketcher
d = FreeCAD.newDocument({name!r})
d.UndoMode = 1
body = d.addObject("PartDesign::Body", "Body")
sk = body.newObject("Sketcher::SketchObject", "Sketch")
pts = [FreeCAD.Vector(x,y,0) for x,y in [(0,0),(10,0),(10,10),(0,10),(0,0)]]
for p,q in zip(pts,pts[1:]):
    sk.addGeometry(Part.LineSegment(p,q),False)
pad = body.newObject("PartDesign::Pad","Pad")
pad.Profile = sk
pad.Length = 10
x = d.addObject("Part::Box", "Box")
x.addProperty("App::PropertyLink","Reference")
x.addProperty("App::PropertyLinkList","Related")
x.addProperty("App::PropertyLinkSub","SupportRef")
x.addProperty("App::PropertyLinkSubList","FaceRefs")
x.addProperty("App::PropertyMap","Attributes")
x.setExpression("Length", "Width * 2")
x.setExpression("Placement.Base.x", "Width")
d.recompute()
_result_ = True
""")
        initial = await snapshot()
        assert initial[:4] == pytest.approx([10, 1000, 20, 10])
        with pytest.raises(BridgeFailure, match="ReversedX"):
            await bridge.edit_object("Pad", {"Length": 25, "ReversedX": True}, name)
        assert await snapshot() == initial
        pad = await bridge.edit_object(
            "Pad", {"Length": "2.5 cm", "Reversed": True}, name
        )
        assert pad.properties == {"Length": 25, "Reversed": True}
        assert (await snapshot())[:2] == pytest.approx([25, 2500])

        placement = {"position": [4, 5, 6], "rotation": [30, 0, 0]}
        before = await snapshot()
        for changes in (
            {"Width": 17, "Length": 30},
            {"Width": 17, "Placement": placement},
            {"Width": 17, "Reference": "Missing"},
            {"Width": 17, "Reference": {"name": "Pad", "document": "Elsewhere"}},
        ):
            with pytest.raises(BridgeFailure):
                await bridge.edit_object("Box", changes, name)
            assert await snapshot() == before

        replace = {"value": 31, "replace_expression": True}
        compound = {
            "Length": replace,
            "Reference": "Pad",
            "Related": ["Sketch", "Pad"],
            "SupportRef": ["Pad", ["Face1"]],
            "FaceRefs": [["Pad", ["Face2"]]],
            "Placement": {"value": placement, "replace_expression": True},
        }
        with pytest.raises(BridgeFailure, match=r"restored.*Width: .+"):
            await bridge.edit_object("Box", {**compound, "Width": [1, 2]}, name)
        assert await snapshot() == before
        changed = await bridge.edit_object("Box", compound, name)
        stored = changed.properties
        assert stored["Length"] == 31
        assert stored["Reference"] == {"name": "Pad", "document": name}
        assert [item["name"] for item in stored["Related"]] == ["Sketch", "Pad"]
        assert stored["SupportRef"] == [stored["Reference"], ["Face1"]]
        assert stored["FaceRefs"] == [[stored["Reference"], ["Face2"]]]
        assert stored["Placement"]["position"] == [4, 5, 6]
        assert stored["Placement"]["rotation"] == pytest.approx([30, 0, 0])
        after = await snapshot()
        assert after[2:6] == [31, 10, [], [4, 5, 6]]
        assert after[7:11] == [
            "Pad",
            ["Sketch", "Pad"],
            ["Pad", ["Face1"]],
            [["Pad", ["Face2"]]],
        ]
        assert len(after[-3]) == len(before[-3]) + 1
        await run(
            f"d = FreeCAD.getDocument({name!r})\nd.undo()\nd.recompute()\n_result_ = True"
        )
        assert (await snapshot())[:-2] == before[:-2]
        literal = {"replace_expression": "true", "value": "literal"}
        mapped = await bridge.edit_object("Box", {"Attributes": literal}, name)
        assert mapped.properties == {"Attributes": literal}
        assert await run(f"""
import math
x = FreeCAD.getDocument({name!r}).Box
x.addProperty("App::PropertyFloat", "Measurement")
x.Measurement = float("nan")
_result_ = math.isnan(x.Measurement)
""")
        repaired = await bridge.edit_object("Box", {"Measurement": 25}, name)
        assert repaired.properties == {"Measurement": 25.0}
    finally:
        try:
            await run(f"""
if {name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({name!r})
_result_ = True
""")
        finally:
            await bridge.disconnect()
