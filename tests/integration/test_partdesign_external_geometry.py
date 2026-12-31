"""Live FreeCAD compatibility tests for sketch geometry."""

from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.tools.partdesign import register_partdesign_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


def _register_tools(
    bridge: XmlRpcBridge,
) -> dict[str, Callable[..., Awaitable[dict[str, Any]]]]:
    """Register Part Design tools against a live XML-RPC bridge."""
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

    async def get_bridge() -> XmlRpcBridge:
        return bridge

    register_partdesign_tools(mcp, get_bridge)
    return registered_tools


@pytest.mark.asyncio
async def test_live_rotated_elliptical_arc() -> None:
    """Check the actual endpoints of a translated and rotated quarter ellipse."""
    name = f"McpArc_{uuid4().hex}"
    bridge = XmlRpcBridge(**integration_credentials())
    await bridge.connect()
    try:
        setup = await bridge.execute_python(
            f"doc = FreeCAD.newDocument({name!r})\n"
            'sketch = doc.addObject("Sketcher::SketchObject", "Sketch")\n'
            "_result_ = sketch.Name"
        )
        assert setup.success, setup.error_traceback or setup.stderr
        result = await _register_tools(bridge)["add_sketch_arc_ellipse"](
            sketch_name=setup.result,
            doc_name=name,
            center_x=3,
            center_y=4,
            major_angle=90,
            major_radius=20,
            minor_radius=10,
            start_angle=0,
            end_angle=90,
        )
        assert result == {"geometry_index": 0, "geometry_count": 1}
        actual = await bridge.execute_python(
            f"arc = FreeCAD.getDocument({name!r}).Sketch.Geometry[0]\n"
            "_result_ = [arc.StartPoint.x, arc.StartPoint.y, arc.EndPoint.x, arc.EndPoint.y]"
        )
        assert actual.success, actual.error_traceback or actual.stderr
        assert actual.result == pytest.approx([3, 24, -7, 4])
    finally:
        try:
            await bridge.execute_python(
                f"if {name!r} in FreeCAD.listDocuments(): FreeCAD.closeDocument({name!r})"
            )
        finally:
            await bridge.disconnect()


@pytest.mark.asyncio
async def test_live_sketch_info_reports_degrees_of_freedom() -> None:
    """Report real degrees of freedom before and after constraining a line."""
    doc_name = f"McpSketchDof_{uuid4().hex}"
    bridge = XmlRpcBridge(**integration_credentials())
    await bridge.connect()
    try:
        setup = await bridge.execute_python(
            f"""
import FreeCAD
import Part
import Sketcher
doc = FreeCAD.newDocument({doc_name!r})
sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0),
                                    FreeCAD.Vector(10, 0, 0)), False)
doc.recompute()
_result_ = {{"dof": sketch.DoF, "solve_status": sketch.solve()}}
"""
        )
        assert setup.success, setup.error_traceback or setup.stderr
        assert setup.result["dof"] > 0
        assert setup.result["solve_status"] == 0

        tool = _register_tools(bridge)["get_sketch_info"]
        info = await tool(sketch_name="Sketch", doc_name=doc_name)
        assert info["dof"] == setup.result["dof"]

        constrained = await bridge.execute_python(
            f"""
import Sketcher
doc = FreeCAD.getDocument({doc_name!r})
sketch = doc.getObject("Sketch")
sketch.addConstraint(Sketcher.Constraint("Block", 0))
doc.recompute()
_result_ = sketch.DoF
"""
        )
        assert constrained.success, constrained.error_traceback or constrained.stderr
        assert constrained.result == 0
        info = await tool(sketch_name="Sketch", doc_name=doc_name)
        assert info["dof"] == 0
    finally:
        try:
            await bridge.execute_python(
                f"""
if {doc_name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({doc_name!r})
_result_ = True
"""
            )
        finally:
            await bridge.disconnect()


@pytest.mark.asyncio
async def test_live_external_geometry_count_uses_subelements() -> None:
    """Count each referenced edge when FreeCAD groups them under one object."""
    doc_name = f"McpExternalGeometry_{uuid4().hex}"
    bridge = XmlRpcBridge(**integration_credentials())
    await bridge.connect()

    try:
        setup = await bridge.execute_python(
            f"""
import FreeCAD
import Part

doc_name = {doc_name!r}
if doc_name in FreeCAD.listDocuments():
    FreeCAD.closeDocument(doc_name)
doc = FreeCAD.newDocument(doc_name)
body = doc.addObject("PartDesign::Body", "Body")
base = body.newObject("PartDesign::Feature", "BaseFeature")
base.Shape = Part.makeBox(10, 10, 10)
sketch = body.newObject("Sketcher::SketchObject", "Sketch")
doc.recompute()
_result_ = {{"document": doc.Name, "sketch": sketch.Name, "base": base.Name}}
"""
        )
        assert setup.success, setup.error_traceback or setup.stderr

        tools = _register_tools(bridge)
        for expected_count, edge_name in enumerate(
            ("Edge1", "Edge2", "Edge3"), start=1
        ):
            result = await tools["add_external_geometry"](
                sketch_name="Sketch",
                object_name="BaseFeature",
                element=edge_name,
                doc_name=doc_name,
            )
            assert result["external_geometry_count"] == expected_count

        sketch_info = await tools["get_sketch_info"](
            sketch_name="Sketch",
            doc_name=doc_name,
        )
        assert sketch_info["external_geometry_count"] == 3

        inspection = await bridge.execute_python(
            f"""
sketch = FreeCAD.getDocument({doc_name!r}).getObject("Sketch")
_result_ = {{
    "linked_object_count": len(sketch.ExternalGeometry),
    "references": [
        [linked_object.Name, list(subelements)]
        for linked_object, subelements in sketch.ExternalGeometry
    ],
}}
"""
        )
        assert inspection.success, inspection.error_traceback or inspection.stderr
        assert inspection.result == {
            "linked_object_count": 1,
            "references": [["BaseFeature", ["Edge1", "Edge2", "Edge3"]]],
        }
    finally:
        try:
            await bridge.execute_python(
                f"""
if {doc_name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({doc_name!r})
_result_ = True
"""
            )
        finally:
            await bridge.disconnect()
