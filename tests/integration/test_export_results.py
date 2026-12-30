"""Verify file publication and Body selection in real FreeCAD over both RPCs."""

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools.export import register_export_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration
Model = tuple[str, str, dict[str, Any], Callable[[str], Awaitable[Any]]]


@pytest.fixture(params=[SocketBridge, XmlRpcBridge])
async def model(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Model]:
    """Give each case its own document and registered production tools."""
    # Exercise the writers unattended. Review binding has separate tests.
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    config = get_config()
    port = config.socket_port if request.param is SocketBridge else config.xmlrpc_port
    bridge = request.param(
        host=config.socket_host, port=port, **integration_credentials()
    )
    doc = "ExportTest_" + uuid4().hex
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

    folder = None
    await bridge.connect()
    try:
        mcp = MagicMock()
        mcp.tool.return_value = register
        register_export_tools(mcp, AsyncMock(return_value=bridge))
        await bridge.create_document(doc)
        folder = await run("""
import Part, tempfile
body = d.addObject("PartDesign::Body","Body")
tip = body.newObject("PartDesign::Feature","BaseSolid")
tip.Shape = Part.makeBox(10,10,10)
d.recompute()
if FreeCAD.GuiUp:
    body.ViewObject.Visibility = tip.ViewObject.Visibility = True
_result_ = tempfile.mkdtemp(prefix="export-test-")
""")
        yield doc, folder, tools, run
    finally:
        try:
            cleanup = await bridge.execute_python(
                f"import shutil\nFreeCAD.closeDocument({doc!r})\n"
                f"folder = {folder!r}\nif folder: shutil.rmtree(folder)\n_result_ = True"
            )
            assert cleanup.success, cleanup.error_traceback
        finally:
            await bridge.disconnect()


async def test_body_exports(model: Model) -> None:
    """A visible Body and child must produce one solid or one box mesh."""
    doc, folder, tools, run = model
    for ext in ("step", "iges", "stl", "obj", "3mf"):
        path = f"{folder}/part.{ext}"
        await run(
            f"from pathlib import Path\n_result_ = Path({path!r}).write_bytes(b'stale')"
        )
        result = await tools["export_" + ext](path, doc_name=doc)
        assert result["success"] and result["object_count"] == 1
        size = await run(f"import os\n_result_ = os.stat({path!r}).st_size")
        assert size == result["size_bytes"] and size > 5
        if ext == "step":
            assert (
                await run(f"import Part\n_result_ = len(Part.read({path!r}).Solids)")
                == 1
            )
        if ext == "stl":
            assert (
                await run(f"import Mesh\n_result_ = Mesh.Mesh({path!r}).CountFacets")
                == 12
            )
    assert len(await run(f"import os\n_result_ = os.listdir({folder!r})")) == 5


async def test_preserve_destination(model: Model) -> None:
    """Empty geometry and inaccessible targets must leave prior bytes intact."""
    doc, folder, tools, run = model
    path = f"{folder}/prior.step"
    await run(f"""
from pathlib import Path
import Part
empty = d.addObject("Part::Feature", "Empty")
empty.Shape = d.Body.Shape.common(Part.makeBox(1,1,1,FreeCAD.Vector(30,0,0)))
d.recompute()
_result_ = Path({path!r}).write_bytes(b'prior')
""")
    export = tools["export_step"]
    with pytest.raises(ToolFailure):
        await export(path, ["Empty"], doc)
    with pytest.raises(ToolFailure):
        await export(path + "/blocked.step", ["Body"], doc)
    await run(f"import os\nos.chmod({path!r}, 0o400)\n_result_ = True")
    try:
        with pytest.raises(ToolFailure):
            await export(path, ["Body"], doc)
    finally:
        await run(f"import os\nos.chmod({path!r}, 0o600)\n_result_ = True")
    assert (
        await run(f"from pathlib import Path\n_result_ = Path({path!r}).read_text()")
        == "prior"
    )
    assert await run(f"import os\n_result_ = os.listdir({folder!r})") == ["prior.step"]


async def test_failed_tip_preserves_export(model: Model) -> None:
    """A failed child must block publishing a cached Body shape."""
    doc, folder, tools, run = model
    path = f"{folder}/part.step"
    await run(f"""
from pathlib import Path
fillet = d.Body.newObject("PartDesign::Fillet", "Round")
fillet.Base = (d.BaseSolid, ["Edge1"])
fillet.Radius = 1
d.recompute()
assert fillet.Shape.isValid()
fillet.Radius = 40
_result_ = Path({path!r}).write_bytes(b"prior")
""")
    with pytest.raises(ToolFailure, match="recompute failed"):
        await tools["export_step"](path, ["Body"], doc)
    assert (
        await run(f"from pathlib import Path\n_result_ = Path({path!r}).read_text()")
        == "prior"
    )
