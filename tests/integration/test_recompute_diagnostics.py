"""Exercise the registered recompute and validation tools on real FreeCAD."""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.tools.documents import register_document_tools
from freecad_mcp.tools.validation import register_validation_tools
from freecad_mcp.tools.view import register_view_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


def _tools(
    bridge: SocketBridge | XmlRpcBridge,
) -> dict[str, Callable[..., Awaitable[Any]]]:
    """Register the real handlers against the configured test transport."""
    tools: dict[str, Callable[..., Awaitable[Any]]] = {}

    class Registry:
        def tool(self, **_kwargs: Any) -> Callable[..., Any]:
            def register(
                func: Callable[..., Awaitable[Any]],
            ) -> Callable[..., Awaitable[Any]]:
                tools[func.__name__] = func
                return func

            return register

    async def get_bridge() -> SocketBridge | XmlRpcBridge:
        return bridge

    for register in (
        register_document_tools,
        register_validation_tools,
        register_view_tools,
    ):
        register(Registry(), get_bridge)
    return tools


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_type", [SocketBridge, XmlRpcBridge])
@pytest.mark.parametrize("tool", ["recompute", "recompute_document"])
async def test_recompute_diagnostics(
    bridge_type: type[SocketBridge | XmlRpcBridge], tool: str
) -> None:
    """Separate a new Pad error from an older Cut error and a broken face."""
    config = get_config()
    port = config.socket_port if bridge_type is SocketBridge else config.xmlrpc_port
    bridge = bridge_type(
        host=config.socket_host, port=port, **integration_credentials()
    )
    await bridge.connect()
    name = "Diagnostics_" + uuid4().hex
    tools = _tools(bridge)
    try:
        setup = await bridge.execute_python(f"""
import Part, Sketcher
doc = FreeCAD.newDocument({name!r})
box = doc.addObject("Part::Box", "Box")
cut = doc.addObject("Part::Cut", "BrokenCut")
cut.Base = box
owner = doc.addObject("App::FeaturePython", "LinkOwner")
owner.addProperty("App::PropertyLinkSub", "FaceRef")
owner.FaceRef = (box, ["Face999"])
doc.recompute()
body = doc.addObject("PartDesign::Body", "Body")
sketch = body.newObject("Sketcher::SketchObject", "Reference")
sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(), FreeCAD.Vector(10,0,0)), True)
pad = body.newObject("PartDesign::Pad", "FailedPad")
pad.Profile = sketch
pad.Length = 5
consumer = doc.addObject("App::FeaturePython", "Consumer")
consumer.addProperty("App::PropertyLink", "Source")
consumer.Source = pad
_result_ = [list(cut.State), list(pad.State)]
""")
        assert setup.success, setup.error_traceback
        assert "Invalid" in setup.result[0] and "Invalid" not in setup.result[1]
        result = await tools[tool](doc_name=name)
        assert result["success"] is False
        assert (result["touch_count"] > 0) == (tool == "recompute")
        failures = {item["name"]: item for item in result["diagnostics"]}
        assert failures["BrokenCut"]["change"] == "pre_existing"
        assert {"property": "Tool", "reason": "Missing input"} in failures["BrokenCut"][
            "broken_references"
        ]
        pad = failures["FailedPad"]
        assert pad["change"] == "new"
        assert pad["status_text"] and pad["status_text"] in pad["error_messages"]
        assert {"document": name, "name": "Consumer"} in pad["affected_dependents"]
        assert failures["LinkOwner"]["broken_references"][0]["subelement"] == "Face999"
        assert "Reference" not in failures
        assert "Consumer" not in failures
        assert "Box" not in failures
        doc = await tools["validate_document"](doc_name=name)
        assert not doc["valid"]
        assert "FailedPad" in doc["objects_with_errors"]
        assert "Reference" not in doc["invalid_objects"]
        sketch = await tools["validate_object"]("Reference", doc_name=name)
        assert sketch["valid"] and not sketch["diagnostics"]
        obj = await tools["validate_object"]("FailedPad", doc_name=name)
        assert not obj["valid"] and not obj["shape_valid"]
        entry = next(row for row in doc["diagnostics"] if row["name"] == "FailedPad")
        for key in (
            "document",
            "name",
            "status_text",
            "state",
            "error_messages",
            "affected_dependents",
        ):
            assert obj[key] == entry[key] == pad[key]
    finally:
        try:
            await bridge.execute_python(f"""
if {name!r} in FreeCAD.listDocuments():
    FreeCAD.closeDocument({name!r})
_result_ = True
""")
        finally:
            await bridge.disconnect()
