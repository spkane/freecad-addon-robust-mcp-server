"""Live tests for the CAM tools against the running FreeCAD.

Everything is built from scratch on a plain test part (a block with a pocket
and two through holes) and FreeCAD's built-in tool shapes, so the tests need
no tool library, job template, machine or material of a particular setup.
Features that only newer FreeCAD versions have are checked through
``cam_get_capabilities`` and skipped where FreeCAD lacks them.
"""

import json
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.tools.cam import register_cam_tools
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration

Tools = dict[str, Callable[..., Awaitable[Any]]]

# Block 60 x 40 x 10 mm, top at Z0; pocket 20 x 15 x 4 mm; two 5 mm holes.
_MODEL_CODE = """
import FreeCAD
import Part

doc_name = {doc_name!r}
if doc_name in FreeCAD.listDocuments():
    FreeCAD.closeDocument(doc_name)
doc = FreeCAD.newDocument(doc_name)
block = Part.makeBox(60, 40, 10, FreeCAD.Vector(0, 0, -10))
pocket = Part.makeBox(20, 15, 4, FreeCAD.Vector(10, 12.5, -4))
holes = [
    Part.makeCylinder(2.5, 10, FreeCAD.Vector(x, 20, -10)) for x in (42, 52)
]
shape = block.cut(pocket)
for hole in holes:
    shape = shape.cut(hole)
part = doc.addObject("Part::Feature", "Part")
part.Shape = shape.removeSplitter()
doc.recompute()
if FreeCAD.GuiUp:
    import FreeCADGui
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.viewIsometric()
    view.fitAll()
    FreeCADGui.updateGui()
_result_ = {{"document": doc.Name, "valid": part.Shape.isValid()}}
"""

_ENDMILL = {
    "shape": "endmill",
    "name": "Test endmill 4 mm",
    "parameters": {
        "Diameter": "4 mm",
        "Flutes": 2,
        "CuttingEdgeHeight": "12 mm",
        "Length": "40 mm",
        "ShankDiameter": "4 mm",
    },
}
_DRILL = {
    "shape": "drill",
    "name": "Test drill 5 mm",
    "parameters": {
        "Diameter": "5 mm",
        "Length": "50 mm",
        "TipAngle": "118 deg",
    },
}


def _register(bridge: XmlRpcBridge) -> Tools:
    """Register the CAM tools against a live bridge, keyed by tool name."""
    mcp = MagicMock()
    tools: Tools = {}

    def tool_decorator(**_kwargs: Any) -> Callable[[Any], Any]:
        def wrapper(func: Any) -> Any:
            tools[func.__name__] = func
            return func

        return wrapper

    mcp.tool = tool_decorator

    async def get_bridge() -> XmlRpcBridge:
        return bridge

    register_cam_tools(mcp, get_bridge)
    return tools


@pytest.fixture
async def bridge() -> AsyncIterator[XmlRpcBridge]:
    """A connected XML-RPC bridge."""
    config = get_config()
    b = XmlRpcBridge(
        host=config.socket_host,
        port=config.xmlrpc_port,
        **integration_credentials(),
    )
    await b.connect()
    try:
        yield b
    finally:
        await b.disconnect()


@pytest.fixture
async def tools(bridge: XmlRpcBridge, monkeypatch: pytest.MonkeyPatch) -> Tools:
    """Run unattended CAM coverage with the explicit XML-RPC automation override.

    Default-deny and reviewed socket behavior have separate tests; this suite
    exercises CAM itself and cannot interact with a GUI review dialog.
    """
    monkeypatch.setenv("FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS", "true")
    return _register(bridge)


@pytest.fixture
async def caps(tools: Tools) -> dict[str, Any]:
    """What the connected FreeCAD's CAM workbench offers."""
    result: dict[str, Any] = await tools["cam_get_capabilities"]()
    return result


@pytest.fixture
async def doc(bridge: XmlRpcBridge) -> AsyncIterator[str]:
    """A new document holding the test part; closed afterwards."""
    name = f"McpCam_{uuid4().hex[:12]}"
    result = await bridge.execute_python(_MODEL_CODE.format(doc_name=name))
    assert result.success, result.error_traceback or result.stderr
    assert result.result["valid"] is True
    try:
        yield name
    finally:
        await bridge.execute_python(
            f"if {name!r} in FreeCAD.listDocuments():\n"
            f"    FreeCAD.closeDocument({name!r})\n"
            "_result_ = True\n"
        )


def _version(caps: dict[str, Any]) -> tuple[int, ...]:
    """The connected FreeCAD's version as a tuple, e.g. (1, 1, 4)."""
    return tuple(int(p) for p in caps["freecad_version"].split("."))


@pytest.mark.asyncio
async def test_legacy_empty_tool_shape_cleanup(
    bridge: XmlRpcBridge, doc: str, caps: dict[str, Any]
) -> None:
    """FreeCAD 1.0 must not retain the factory's partial ToolBit or source."""
    if _version(caps) >= (1, 1):
        pytest.skip("The legacy tool factory is used by FreeCAD 1.0")
    result = await bridge.execute_python(
        f"""
import importlib
import os
import tempfile

package = _robust_mcp_cam_dispatch.__globals__.get('__package__')
runtime = importlib.import_module((package + '.' if package else '') + 'cam_runtime')
target = FreeCAD.getDocument({doc!r})
before = [item.Name for item in target.Objects]
with tempfile.TemporaryDirectory(prefix='cam-empty-shape-') as folder:
    shape = os.path.join(folder, 'empty.fcstd')
    source = FreeCAD.newDocument('EmptyCamShape')
    source.saveAs(shape)
    FreeCAD.closeDocument(source.Name)
    FreeCAD.setActiveDocument(target.Name)
    try:
        runtime._legacy_tool_bit(target, {{'shape': shape}}, reviewed_shape=True)
    except runtime._ReviewedLegacyToolError:
        after = [item.Name for item in target.Objects]
        sources = [name for name, item in FreeCAD.listDocuments().items()
                   if item.FileName and os.path.realpath(item.FileName) == os.path.realpath(shape)]
        _result_ = {{'before': before, 'after': after, 'source_documents': sources}}
    else:
        raise AssertionError('The empty shape unexpectedly created a tool')
"""
    )
    assert result.success, result.error_traceback or result.stderr
    assert result.result["after"] == result.result["before"]
    assert result.result["source_documents"] == []


def _mm(value: Any) -> float:
    """A length as returned by the tools (number or "5.0 mm") in mm."""
    return float(str(value).split()[0])


def _legacy_post(caps: dict[str, Any]) -> str:
    """The LinuxCNC post processor a job without a machine can use."""
    posts = caps["post_processors"]
    name = next((n for n in ("linuxcnc_legacy", "linuxcnc") if n in posts), None)
    if name is None:
        pytest.skip("no LinuxCNC post processor enabled in this FreeCAD")
    assert name is not None  # pytest.skip() does not return
    return name


async def _job_with_tools(
    tools: Tools, doc: str, drill: bool = False
) -> dict[str, Any]:
    """Create a job without template, an end mill and optionally a drill."""
    job = await tools["cam_create_job"](
        model_objects=["Part"],
        doc_name=doc,
        template="",
        default_tool_controller=False,
        stock={"kind": "from_base", "extent_neg": [2, 2, 0], "extent_pos": [2, 2, 1]},
    )
    endmill = await tools["cam_add_tool_controller"](
        tool=_ENDMILL,
        doc_name=doc,
        tool_number=1,
        spindle_speed=10000,
        horiz_feed="600 mm/min",
        vert_feed="150 mm/min",
        feeds_speeds="none",
    )
    if not drill:
        return {"job": job, "endmill": endmill}
    drill_tc = await tools["cam_add_tool_controller"](
        tool=_DRILL,
        doc_name=doc,
        tool_number=2,
        spindle_speed=3000,
        horiz_feed="100 mm/min",
        vert_feed="100 mm/min",
        feeds_speeds="none",
    )
    return {"job": job, "endmill": endmill, "drill": drill_tc}


async def test_capabilities(caps: dict[str, Any]) -> None:
    """The capability report lists the basic operations and post processors."""
    assert caps["freecad_version"]
    ops = {op["type"]: op["available"] for op in caps["operations"]}
    for op_type in ("Profile", "Pocket", "PocketShape", "Drilling", "MillFace"):
        assert ops.get(op_type) is True, op_type
    dressups = {d["type"] for d in caps["dressups"]}
    assert {"Tags", "Boundary", "Dogbone"} <= dressups
    assert caps["post_processors"]
    assert "known_freecad_issues" in caps


async def test_tool_shapes(tools: Tools) -> None:
    """FreeCAD's built-in tool shapes are listed."""
    result = await tools["cam_list_tool_library"]()
    shapes = {str(s).lower() for s in result["shapes"]}
    assert any("endmill" in s for s in shapes), shapes
    assert any("drill" in s for s in shapes), shapes


async def test_analyze_model(tools: Tools, doc: str) -> None:
    """The model analysis finds the two 5 mm holes and the pocket floor."""
    result = await tools["cam_analyze_model"](object_name="Part", doc_name=doc)
    assert result["valid"] is True
    diameters = sorted(round(h["diameter"], 3) for h in result["drillable_holes"])
    assert diameters == [5.0, 5.0]
    floors = [
        f
        for f in result["faces"]
        if f["surface"] == "Plane" and f["z"] == pytest.approx([-4, -4])
    ]
    assert len(floors) == 1


async def test_job_releases_transaction(
    tools: Tools, bridge: XmlRpcBridge, doc: str
) -> None:
    """A closed CAM job must not block the next verified modeling operation."""
    before = await bridge.execute_python(
        f"_result_ = FreeCAD.getDocument({doc!r}).UndoMode"
    )
    assert before.success
    await tools["cam_create_job"](
        model_objects=["Part"], doc_name=doc, template="", default_tool_controller=False
    )
    after = await bridge.execute_python(f"""
doc = FreeCAD.getDocument({doc!r})
mode = doc.UndoMode
FreeCAD.closeDocument(doc.Name)
_result_ = [mode, FreeCAD.getActiveTransaction()]
""")
    assert after.success and after.result == [before.result, None]
    followup = f"McpAfterCam_{uuid4().hex[:12]}"
    await bridge.create_document(followup)
    try:
        body = await bridge.create_object("PartDesign::Body", "Body", doc_name=followup)
        assert body.name == "Body"
    finally:
        await bridge.close_document(followup)


async def test_job_operations_and_gcode(
    tools: Tools, doc: str, caps: dict[str, Any], tmp_path: Path
) -> None:
    """Job, tool controllers, profile, pocket and drilling post to G-code."""
    setup = await _job_with_tools(tools, doc, drill=True)
    assert setup["endmill"]["tool_number"] == 1
    assert _mm(setup["drill"]["diameter"]) == pytest.approx(5.0)

    analysis = await tools["cam_analyze_model"](object_name="Part", doc_name=doc)
    floor = next(
        f["face"]
        for f in analysis["faces"]
        if f["surface"] == "Plane" and f["z"] == pytest.approx([-4, -4])
    )
    holes = [h["element"] for h in analysis["drillable_holes"]]

    try:
        profile = await tools["cam_add_operation"](
            op_type="Profile",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Side": "Outside", "StepDown": "2 mm", "FinalDepth": -10},
        )
    except ValueError as exc:
        # FreeCAD < 26.3 without GUI cannot pick one of several tool
        # controllers; the tool must say so instead of failing obscurely.
        if not caps["gui"] and _version(caps) < (26, 3):
            assert caps["known_freecad_issues"]["tc-console-mode"] in str(exc)
            pytest.skip("FreeCAD bug tc-console-mode, fixed in FreeCAD 26.3")
        raise
    assert profile["path"]["commands"] > 0
    assert not profile["path"]["warnings"], profile["path"]["warnings"]

    pocket = await tools["cam_add_operation"](
        op_type="PocketShape",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        base=[{"object": "Part", "subelements": [floor]}],
        properties={"StepDown": "2 mm"},
    )
    pocket_box = pocket["path"]["cut_bound_box"]
    assert pocket_box[4] == pytest.approx(-4, abs=1e-6)  # z min: pocket floor

    try:
        drilling = await tools["cam_add_operation"](
            op_type="Drilling",
            doc_name=doc,
            tool_controller=setup["drill"]["name"],
            base=[{"object": "Part", "subelements": holes}],
        )
    except ValueError as exc:
        # FreeCAD 1.0 cannot create hole operations from a script.
        if _version(caps) < (1, 1):
            assert caps["known_freecad_issues"]["hole-op-create"] in str(exc)
            pytest.skip("FreeCAD bug hole-op-create, fixed in FreeCAD 1.1")
        raise
    assert drilling["path"]["commands"] > 0

    with pytest.raises(ValueError, match="repeated"):
        await tools["cam_set_operation_order"](
            order=[drilling["name"], pocket["name"], profile["name"], pocket["name"]],
            doc_name=doc,
        )
    order = await tools["cam_set_operation_order"](
        order=[drilling["name"], pocket["name"], profile["name"]], doc_name=doc
    )
    assert order["order"][0] == drilling["label"]

    job = await tools["cam_inspect_job"](doc_name=doc)
    assert [tc["tool_number"] for tc in job["tool_controllers"]] == [1, 2]
    assert len(job["operations"]) == 3

    out = tmp_path / "test.ngc"
    post = await tools["cam_post_process"](
        doc_name=doc,
        post_processor=_legacy_post(caps),
        output_file=str(out),
        split_files=False,
        return_lines=10000,
    )
    gcode = (
        "\n".join(post["gcode"]) if isinstance(post["gcode"], list) else post["gcode"]
    )
    assert "T1" in gcode
    assert "T2" in gcode
    assert any(c in gcode for c in ("G81", "G83", "G73")), "no drill cycle"
    assert out.exists()
    assert out.read_text().strip()


async def test_single_tool_gcode(
    tools: Tools, doc: str, caps: dict[str, Any], tmp_path: Path
) -> None:
    """A one-tool job (profile and pocket) posts to G-code on every version."""
    setup = await _job_with_tools(tools, doc)
    analysis = await tools["cam_analyze_model"](object_name="Part", doc_name=doc)
    floor = next(
        f["face"]
        for f in analysis["faces"]
        if f["surface"] == "Plane" and f["z"] == pytest.approx([-4, -4])
    )
    await tools["cam_add_operation"](
        op_type="PocketShape",
        base=[{"object": "Part", "subelements": [floor]}],
        properties={"StepDown": "2 mm"},
        doc_name=doc,
    )
    profile = await tools["cam_add_operation"](
        op_type="Profile",
        properties={"Side": "Outside", "StepDown": "2 mm", "FinalDepth": -10},
        doc_name=doc,
    )
    assert profile["path"]["cut_bound_box"][4] == pytest.approx(-10, abs=1e-6)

    out = tmp_path / "one_tool.ngc"
    post = await tools["cam_post_process"](
        doc_name=doc,
        post_processor=_legacy_post(caps),
        output_file=str(out),
        split_files=False,
        return_lines=10000,
    )
    gcode = "\n".join(post["gcode"])
    assert setup["endmill"]["tool_number"] == 1
    assert "T1" in gcode
    assert "S10000" in gcode
    assert any(line.startswith(("G1", "G01")) for line in post["gcode"])
    assert out.read_text().strip()


async def test_properties_are_validated(tools: Tools, doc: str) -> None:
    """Enumeration values are checked; describe/get/set round-trip."""
    setup = await _job_with_tools(tools, doc)
    profile = await tools["cam_add_operation"](
        op_type="Profile", doc_name=doc, tool_controller=setup["endmill"]["name"]
    )
    # FreeCAD hides Side until the operation has a Base; ask for all.
    described = await tools["cam_describe_type"](
        type_name="Profile", include_hidden=True
    )
    side = next(p for p in described["properties"] if p["name"] == "Side")
    assert "Outside" in side["enum"]

    with pytest.raises(ValueError, match="Side"):
        await tools["cam_set_properties"](
            object_name=profile["name"], values={"Side": "Sideways"}, doc_name=doc
        )
    await tools["cam_set_properties"](
        object_name=profile["name"], values={"Side": "Inside"}, doc_name=doc
    )
    props = await tools["cam_get_properties"](
        object_name=profile["name"], include_hidden=True, doc_name=doc
    )
    assert next(p for p in props["properties"] if p["name"] == "Side")["value"] == (
        "Inside"
    )


async def test_tags_dressup(tools: Tools, doc: str, caps: dict[str, Any]) -> None:
    """A Tags dressup replaces its profile in the job, or is refused clearly."""
    setup = await _job_with_tools(tools, doc)
    profile = await tools["cam_add_operation"](
        op_type="Profile",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Side": "Outside", "FinalDepth": -10},
    )
    try:
        tags = await tools["cam_add_dressup"](
            dressup_type="Tags",
            base_operation=profile["name"],
            tag_count=4,
            doc_name=doc,
        )
    except ValueError as exc:
        # FreeCAD versions without the dressup fix keep the base operation in
        # the job; the tool refuses (and undoes) instead of cutting twice.
        assert caps["known_freecad_issues"]["dressup-base-op"] in str(exc)
        return
    job = await tools["cam_inspect_job"](doc_name=doc)
    top_level = [op["name"] for op in job["operations"]]
    assert tags["name"] in top_level
    assert profile["name"] not in top_level


async def test_place_model(tools: Tools, doc: str) -> None:
    """Placing the part puts its top at Z0 and its corner at the origin."""
    await _job_with_tools(tools, doc)
    result = await tools["cam_place_model"](
        doc_name=doc,
        rotate={"axis": "x", "angle": 180},
        origin={"x": "min", "y": "min", "z": "top"},
    )
    bb = result["model_bound_box"]
    x_min, x_max, y_min, y_max, z_min, z_max = bb
    assert (x_min, y_min, z_max) == pytest.approx((0, 0, 0), abs=1e-6)
    assert (x_max, y_max, z_min) == pytest.approx((60, 40, -10), abs=1e-6)


async def test_check_job(tools: Tools, doc: str, tmp_path: Path) -> None:
    """FreeCAD's job check runs and returns its findings."""
    setup = await _job_with_tools(tools, doc)
    await tools["cam_add_operation"](
        op_type="Profile", doc_name=doc, tool_controller=setup["endmill"]["name"]
    )
    result = await tools["cam_check_job"](doc_name=doc)
    assert isinstance(result["findings"], list)
    assert "ok" in result
    report = tmp_path / "report.html"
    thumbnail = tmp_path / "T1.png"
    thumbnail.write_bytes(b"existing")
    result = await tools["cam_check_job"](doc_name=doc, report_file=str(report))
    assert result["report_file"] == str(report)
    assert report.is_file()
    assert thumbnail.read_bytes() == b"existing"


async def test_simulate(tools: Tools, doc: str) -> None:
    """The simulation removes material and finds no gouge in a clean job."""
    setup = await _job_with_tools(tools, doc)
    analysis = await tools["cam_analyze_model"](object_name="Part", doc_name=doc)
    floor = next(
        f["face"]
        for f in analysis["faces"]
        if f["surface"] == "Plane" and f["z"] == pytest.approx([-4, -4])
    )
    await tools["cam_add_operation"](
        op_type="PocketShape",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        base=[{"object": "Part", "subelements": [floor]}],
        properties={"StepDown": "2 mm"},
    )
    result = await tools["cam_simulate"](doc_name=doc, resolution=0.5)
    assert result["removed_volume"] > 0
    assert result["model_check"]["gouge"]["found"] is False


@pytest.mark.parametrize("bare", [False, True], ids=["xyz", "bare"])
async def test_simulate_full_circles(tools: Tools, doc: str, bare: bool) -> None:
    """A G3 that ends where it starts cuts a full circle.

    After a move to X49.453 Y19.47 PathSim hands back a position rounded to
    single precision; the circles must not depend on the sign of that error.
    A "bare" arc names no X, Y or Z at all (it stays where it is).
    """
    setup = await _job_with_tools(tools, doc)
    circles = (
        ["G3 X49.453 Y19.47 Z-1 I-2.5 J0 F600", "G3 Z-2 I-2.5 J0", "G3 I-2.5 J0"]
        if bare
        else [
            "G3 X49.453 Y19.47 Z-1 I-2.5 J0 F600",
            "G3 X49.453 Y19.47 Z-2 I-2.5 J0",
            "G3 X49.453 Y19.47 Z-2 I-2.5 J0",
        ]
    )
    gcode = ["G0 Z5", "G0 X49.453 Y19.47", "G1 Z0 F150", *circles, "G0 Z5"]
    await tools["cam_add_operation"](
        op_type="Custom",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Gcode": gcode},
    )
    result = await tools["cam_simulate"](
        doc_name=doc, resolution=0.25, compare_with_model=False
    )
    # 4 mm cutter on a 2.5 mm radius: a ring from r 0.5 to 4.5, 3 mm deep from
    # the stock top (Z1) is about 188 mm3 (a little of it in a hole); only the
    # plunge (the bug) would be about 38 mm3
    assert result["removed_volume"] > 150


_SLOT = ["G0 Z5", "G0 X5 Y5", "G1 Z0 F150", "G1 X25 F600", "G0 Z5"]
_HALF_CIRCLE = ["G0 Z5", "G0 X5 Y5", "G1 Z0 F150", "G2 X25 Y5 I10 J0 F600", "G0 Z5"]
_PECK = ["G0 Z5", "G81 X8 Y8 Z-3 R2 F150", "G80", "G0 Z5"]


@pytest.mark.parametrize(
    ("reference", "variant"),
    [
        (_SLOT, ["G00 Z5", "G00 X5 Y5", "G01 Z0 F150", "G01 X25 F600", "G00 Z5"]),
        (_HALF_CIRCLE, ["G0 Z5", "G0 X5 Y5", "G1 Z0 F150", "G2 X25 Y5 R10", "G0 Z5"]),
        (_HALF_CIRCLE, ["G0 Z5", "G0 X5 Y5", "G1 Z0 F150", "G02 X25 I10", "G0 Z5"]),
        (_PECK, ["G0 Z5", "G0 X8 Y8", "G0 Z2", "G81 Z-3 F150", "G80", "G0 Z5"]),
    ],
    ids=["leading-zero", "arc-R", "arc-modal-Y", "drill-modal-XYR"],
)
async def test_simulate_gcode_spellings(
    tools: Tools, doc: str, reference: list[str], variant: list[str]
) -> None:
    """The same cut written in another valid way removes the same material."""
    setup = await _job_with_tools(tools, doc)
    removed = []
    for gcode in (reference, variant):
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": gcode},
        )
        result = await tools["cam_simulate"](
            doc_name=doc,
            operations=[op["name"]],
            resolution=0.25,
            compare_with_model=False,
        )
        removed.append(result["removed_volume"])
    assert removed[0] > 10
    assert removed[1] == pytest.approx(removed[0], rel=0.02)


async def test_simulate_drill_retract_plane(tools: Tools, doc: str) -> None:
    """After a G98 drill cycle the tool is back at the height before it."""
    setup = await _job_with_tools(tools, doc)
    removed = {}
    for mode in ("G98", "G99"):
        gcode = [mode, "G0 Z5", "G0 X8 Y8", "G81 Z-3 R-1 F150", "G80", "G1 X28 F600"]
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": gcode},
        )
        result = await tools["cam_simulate"](
            doc_name=doc,
            operations=[op["name"]],
            resolution=0.25,
            compare_with_model=False,
        )
        removed[mode] = result["removed_volume"]
    # G99 stays at R (Z-1) and the feed move cuts a 20 mm slot; G98 is at Z5
    assert removed["G99"] > removed["G98"] + 100


async def test_path_summary_rapid_heights(tools: Tools, doc: str) -> None:
    """A first rapid is judged by the Z it names, not by an unknown start."""
    setup = await _job_with_tools(tools, doc)
    warnings = {}
    for z in (5, -2):
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": [f"G0 X10 Y10 Z{z}", "G1 X20 F600"]},
        )
        warnings[z] = [w for w in op["path"]["warnings"] if "rapid" in w]
    assert warnings[5] == []
    assert len(warnings[-2]) == 1


@pytest.mark.parametrize(
    ("gcode", "expected"),
    [
        # G98 and no Z named before: the height after the cycle is unknown
        (["G98", "G81 X8 Y8 Z-3 R-1 F150", "G80", "G0 X20"], 0),
        # G99: the cycle ends at R, below the stock top
        (["G99", "G81 X8 Y8 Z-3 R-1 F150", "G80", "G0 X20"], 1),
        # R is modal: the G99 cycle without an R word ends at R-1 too
        (
            ["G98", "G81 X8 Y8 Z-3 R-1 F150", "G99", "G81 X12 Y8 Z-3", "G80", "G0 X20"],
            1,
        ),
        # G98 goes back to the height before the series (Z-2), or R if higher
        (
            [
                "G98",
                "G0 Z-2",
                "G81 X8 Y8 Z-5 R5",
                "G81 X12 Y8 Z-5 R-1",
                "G80",
                "G0 X20",
            ],
            1,
        ),
        (["G98", "G0 Z5", "G81 X8 Y8 Z-5 R-1 F150", "G80", "G0 X20"], 0),
    ],
    ids=["g98-unknown", "g99", "modal-r", "series-initial", "g98-known"],
)
async def test_path_summary_rapid_after_drill(
    tools: Tools, doc: str, gcode: list[str], expected: int
) -> None:
    """The rapid after drill cycles is judged by the height they end at."""
    setup = await _job_with_tools(tools, doc)
    op = await tools["cam_add_operation"](
        op_type="Custom",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Gcode": gcode},
    )
    assert len([w for w in op["path"]["warnings"] if "rapid" in w]) == expected


async def test_simulate_full_circle_starts_operation(tools: Tools, doc: str) -> None:
    """A full circle as an operation's first move starts where the last ended."""
    setup = await _job_with_tools(tools, doc)
    for gcode in (
        ["G0 Z5", "G0 X49.453 Y19.47", "G1 Z0 F150"],
        ["G3 X49.453 Y19.47 Z-1 I-2.5 J0 F600", "G0 Z5"],
    ):
        await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": gcode},
        )
    result = await tools["cam_simulate"](
        doc_name=doc, resolution=0.25, compare_with_model=False
    )
    # the plunge alone is about 13 mm3, with the circle about 90
    assert result["removed_volume"] > 60


async def test_simulate_drill_mode_across_operations(tools: Tools, doc: str) -> None:
    """G99 set in one operation still holds for drill cycles in the next."""
    setup = await _job_with_tools(tools, doc)
    removed = {}
    for mode in ("G98", "G99"):
        names = []
        for gcode in (
            [mode, "G0 Z5", "G0 X8 Y8"],
            ["G81 X8 Y8 Z-3 R-1 F150", "G80", "G1 X28 F600"],
        ):
            op = await tools["cam_add_operation"](
                op_type="Custom",
                doc_name=doc,
                tool_controller=setup["endmill"]["name"],
                properties={"Gcode": gcode},
            )
            names.append(op["name"])
        result = await tools["cam_simulate"](
            doc_name=doc, operations=names, resolution=0.25, compare_with_model=False
        )
        removed[mode] = result["removed_volume"]
    # G99: the tool stays at R (Z-1) and the feed move cuts a slot
    assert removed["G99"] > removed["G98"] + 100


async def test_simulate_drill_series_across_operations(tools: Tools, doc: str) -> None:
    """A drill series left open by one operation goes on in the next.

    Under G98 the second cycle goes back to the height before the series
    (Z-0.5, below the stock top), not to the first cycle's retract (R2):
    the feed move after it cuts.
    """
    setup = await _job_with_tools(tools, doc)
    names = []
    for gcode in (
        ["G98", "G0 Z5", "G0 X8 Y8", "G0 Z-0.5", "G81 X8 Y8 Z-3 R2 F150"],
        ["G81 X12 Y8 Z-3 R-1", "G80", "G1 X32 F600"],
    ):
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": gcode},
        )
        names.append(op["name"])
    result = await tools["cam_simulate"](
        doc_name=doc, operations=names, resolution=0.25, compare_with_model=False
    )
    # two holes are about 100 mm3; the 20 mm slot at Z-0.5 adds about 120
    assert result["removed_volume"] > 170


@pytest.mark.parametrize(
    ("plane", "arc", "bounds"),
    [
        ("G18", "G2 X20 I5 F600", [10, 20, 10, 10, -5, 0]),
        ("G19", "G3 Y20 R5 F600", [10, 10, 10, 20, -5, 0]),
    ],
)
async def test_simulate_vertical_arc_across_operations(
    tools: Tools, doc: str, plane: str, arc: str, bounds: list[int]
) -> None:
    """The simulator and both inspectors share the plane and previous endpoint."""
    setup = await _job_with_tools(tools, doc)
    for gcode in (["G0 Z5", "G0 X10 Y10", "G1 Z0 F150", plane], [arc, "G0 Z5"]):
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": gcode},
        )
    path = await tools["cam_inspect_path"](object_name=op["name"], doc_name=doc)
    job = await tools["cam_inspect_job"](doc_name=doc)
    for summary in (op["path"], path, job["operations"][-1]["path"]):
        assert summary["cut_bound_box"] == pytest.approx(bounds)
    result = await tools["cam_simulate"](
        doc_name=doc, resolution=0.25, compare_with_model=False
    )
    assert result["removed_volume"] > 120  # a straight slot at Z0 removes about 53
    assert result["removed_volume"] + result["remaining_volume"] == pytest.approx(
        result["stock_volume"]
    )


@pytest.mark.parametrize("change_plane", [False, True])
async def test_simulate_repeated_drilling(
    tools: Tools, doc: str, change_plane: bool
) -> None:
    """Omitted depths and incremental L repeats give the same three holes."""
    setup = await _job_with_tools(tools, doc)
    volumes = []
    absolute = ["G81 X10 Z-3 R2 F150", "G81 X20", "G81 X30"]
    incremental = ["G91", "G81 X10 Z-5 R-3 L3 F150"]
    if change_plane:
        absolute[-1] = "G81 X30 Z-4 R1"
        incremental = ["G91", "G99", "G81 X10 Z-5 R-3 L2 F150", "G81 X10 R-4"]
    for holes in (absolute, incremental):
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": ["G0 Z5", "G0 X0 Y8", *holes, "G80", "G90"]},
        )
        depth = -4 if change_plane else -3
        assert op["path"]["cut_bound_box"] == pytest.approx([10, 30, 8, 8, depth, 2])
        result = await tools["cam_simulate"](
            doc_name=doc,
            operations=[op["name"]],
            resolution=0.25,
            compare_with_model=False,
        )
        volumes.append(result["removed_volume"])
    assert volumes[0] > 120
    assert volumes[1] == pytest.approx(volumes[0], rel=0.02)


@pytest.mark.parametrize("x", [30, 100])
async def test_simulate_cylindrical_stock(tools: Tools, doc: str, x: int) -> None:
    """Exclude empty cylinder corners and identify a completely untestable job."""
    setup = await _job_with_tools(tools, doc)
    await tools["cam_set_stock"](
        kind="cylinder",
        radius=15,
        height=12,
        placement={"base": [x, 20, -11]},
        doc_name=doc,
    )
    await tools["cam_add_operation"](
        op_type="Custom",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Gcode": ["G0 Z5", "G0 X5 Y5"]},
    )
    result = await tools["cam_simulate"](doc_name=doc, resolution=0.5)
    assert result["removed_volume"] == 0
    check = result["model_check"]
    assert not check["gouge"]["found"]
    # 9600 model grid cells less the circle (~2827) and two small holes.
    assert check["model_points_outside_stock"] > 6300
    if x == 30:
        assert check["status"] == "checked"
        assert check["checked_points"] > 500
    else:
        assert check["status"] == "inconclusive"
        assert check["checked_points"] == 0
        assert any("Inconclusive" in warning for warning in result["warnings"])


async def test_simulate_filtered_operations(tools: Tools, doc: str) -> None:
    """Restore skipped setup and intervening moves without cutting those paths."""
    setup = await _job_with_tools(tools, doc)
    names = []
    for gcode in (
        ["G0 Z5", "G0 X10 Y5", "G1 Z-1 F150", "G91"],
        ["G1 X10 F600"],
        ["G1 Y25", "G90", "G1 X30"],
        ["G1 X40"],
        [
            "G0 Z5",
            "G0 X10 Y5",
            "G0 Z-1",
            "G1 X20 F600",
            "G0 Z5",
            "G0 X30 Y30",
            "G0 Z-1",
            "G1 X40",
            "G0 Z5",
        ],
    ):
        op = await tools["cam_add_operation"](
            op_type="Custom",
            doc_name=doc,
            tool_controller=setup["endmill"]["name"],
            properties={"Gcode": gcode},
        )
        names.append(op["name"])
    cuts = []
    for selection in ([names[4]], [names[1], names[3]], [names[3], names[1]]):
        result = await tools["cam_simulate"](
            doc_name=doc, operations=selection, resolution=0.25
        )
        check = result["model_check"]["gouge"]
        cuts.append((result["removed_volume"], check["points"], check["max_depth"]))
    assert cuts[0][0] > 150
    assert cuts[1] == pytest.approx(cuts[0])
    assert cuts[2] == pytest.approx(cuts[0])


async def test_simulate_model_above_stock(tools: Tools, doc: str) -> None:
    """Model surfaces above the stock are counted, not reported as gouges."""
    setup = await _job_with_tools(tools, doc)
    await tools["cam_set_stock"](
        kind="box",
        size=[64, 44, 7],
        placement={"base": [-2, -2, -10]},
        doc_name=doc,
    )
    await tools["cam_add_operation"](
        op_type="Custom",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Gcode": ["G0 Z5", "G0 X5 Y5", "G0 Z5"]},
    )
    result = await tools["cam_simulate"](doc_name=doc, resolution=0.5)
    check = result["model_check"]
    # the block's top (Z0) is above the stock top (Z-3); the pocket floor
    # (Z-4) is inside the stock and still judged
    assert check["model_points_outside_stock"] > 1000
    assert check["checked_points"] > 100
    assert check["gouge"]["found"] is False


async def test_path_summary_arc_extent(tools: Tools, doc: str) -> None:
    """A full circle counts with its whole extent, not only its end point."""
    setup = await _job_with_tools(tools, doc)
    gcode = ["G0 Z5", "G0 X30 Y20", "G1 Z-1 F150", "G3 X30 Y20 I-5 J0 F600", "G0 Z5"]
    op = await tools["cam_add_operation"](
        op_type="Custom",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Gcode": gcode},
    )
    assert op["path"]["cut_bound_box"][:4] == pytest.approx([20, 30, 15, 25])


async def test_simulate_reports_gouge(tools: Tools, doc: str) -> None:
    """A cut into the part is reported with its worst locations."""
    setup = await _job_with_tools(tools, doc)
    gcode = ["G0 Z5", "G0 X30 Y5", "G1 Z-1 F150", "G1 X50 F600", "G0 Z5"]
    await tools["cam_add_operation"](
        op_type="Custom",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Gcode": gcode},
    )
    result = await tools["cam_simulate"](doc_name=doc, resolution=0.5)
    gouge = result["model_check"]["gouge"]
    assert gouge["found"] is True
    assert gouge["max_depth"] == pytest.approx(1, abs=0.3)
    assert all(isinstance(w["depth"], float) for w in gouge["worst"])


@pytest.mark.parametrize("dressup_type", ["LeadInOut", "RampEntry", "Dogbone"])
async def test_more_dressups(
    tools: Tools, doc: str, caps: dict[str, Any], dressup_type: str
) -> None:
    """Dressups work; the GUI-only ones say so clearly without the GUI."""
    setup = await _job_with_tools(tools, doc)
    profile = await tools["cam_add_operation"](
        op_type="Profile",
        doc_name=doc,
        tool_controller=setup["endmill"]["name"],
        properties={"Side": "Outside", "StepDown": "2 mm", "FinalDepth": -10},
    )
    gui_only = dressup_type in ("LeadInOut", "RampEntry")
    if gui_only and not caps["gui"]:
        with pytest.raises(ValueError, match="need the FreeCAD GUI"):
            await tools["cam_add_dressup"](
                dressup_type=dressup_type,
                base_operation=profile["name"],
                doc_name=doc,
            )
        return
    try:
        dressup = await tools["cam_add_dressup"](
            dressup_type=dressup_type, base_operation=profile["name"], doc_name=doc
        )
    except ValueError as exc:
        # FreeCAD without the dressup fix keeps the base operation in the job.
        assert caps["known_freecad_issues"]["dressup-base-op"] in str(exc)
        return
    assert dressup["base"] == profile["name"]
    assert dressup["path"]["commands"] > 0
    job = await tools["cam_inspect_job"](doc_name=doc)
    top_level = [op["name"] for op in job["operations"]]
    assert dressup["name"] in top_level
    assert profile["name"] not in top_level


async def test_stock_kinds(tools: Tools, doc: str) -> None:
    """Box and cylinder stock replace the default stock."""
    await _job_with_tools(tools, doc)
    box = await tools["cam_set_stock"](
        kind="box",
        size=[70, 50, 12],
        placement={"base": [-5, -5, -11]},
        doc_name=doc,
    )
    assert box["bound_box"] == pytest.approx([-5, 65, -5, 45, -11, 1], abs=1e-6)
    cylinder = await tools["cam_set_stock"](
        kind="cylinder", radius=40, height=12, doc_name=doc
    )
    bb = cylinder["bound_box"]
    # with the GUI, OpenCASCADE bounds the displayed (triangulated) cylinder
    assert bb[1] - bb[0] == pytest.approx(80, abs=0.1)
    assert bb[5] - bb[4] == pytest.approx(12, abs=1e-6)


async def test_tool_controller_management(tools: Tools, doc: str) -> None:
    """Feeds & speeds report, removal of an unused controller, path details."""
    setup = await _job_with_tools(tools, doc)
    spare = await tools["cam_add_tool_controller"](
        tool=_ENDMILL, doc_name=doc, label="Spare", feeds_speeds="none"
    )
    assert spare["tool_number"] == 2  # next free number

    report = await tools["cam_feeds_speeds"](doc_name=doc)
    labels = [tc["tool_controller"] for tc in report["tool_controllers"]]
    assert labels == [setup["endmill"]["label"], "Spare"]
    assert report["tool_controllers"][0]["current"]["spindle_speed"] == 10000

    removed = await tools["cam_remove_tool_controller"](
        tool_controller="Spare", doc_name=doc
    )
    assert removed["removed"] == "Spare"
    assert removed["remaining"] == [setup["endmill"]["label"]]

    profile = await tools["cam_add_operation"](
        op_type="Profile",
        properties={"Side": "Outside", "FinalDepth": -10},
        doc_name=doc,
    )
    path = await tools["cam_inspect_path"](
        object_name=profile["name"], gcode_lines=5, doc_name=doc
    )
    assert path["commands"] == profile["path"]["commands"]
    assert len(path["gcode"]) == 5
    assert path["feeds_mm_per_min"] == pytest.approx([150, 600])


async def test_special_operations(tools: Tools, doc: str) -> None:
    """Comment, Stop, Copy and Array operations are added to the job."""
    setup = await _job_with_tools(tools, doc)
    profile = await tools["cam_add_operation"](
        op_type="Profile",
        tool_controller=setup["endmill"]["name"],
        properties={"Side": "Outside", "FinalDepth": -2},
        doc_name=doc,
    )
    comment = await tools["cam_add_operation"](
        op_type="Comment", properties={"Comment": "second part"}, doc_name=doc
    )
    stop = await tools["cam_add_operation"](
        op_type="Stop", properties={"Stop": "Optional"}, doc_name=doc
    )
    copy = await tools["cam_add_operation"](
        op_type="Copy", source_operations=[profile["name"]], doc_name=doc
    )
    assert copy["sources"] == [profile["name"]]
    assert copy["path"]["commands"] == profile["path"]["commands"]
    array = await tools["cam_add_operation"](
        op_type="Array",
        source_operations=[profile["name"]],
        properties={"Type": "Linear1D", "Copies": 1, "Offset": [80, 0, 0]},
        doc_name=doc,
    )
    array_box = array["path"]["cut_bound_box"]
    assert array_box[1] > profile["path"]["cut_bound_box"][1] + 70  # x max

    job = await tools["cam_inspect_job"](doc_name=doc)
    names = [op["name"] for op in job["operations"]]
    assert names == [
        profile["name"],
        comment["name"],
        stop["name"],
        copy["name"],
        array["name"],
    ]


async def test_job_template_round_trip(tools: Tools, doc: str, tmp_path: Path) -> None:
    """A job saved as template creates a job with the same tool controller."""
    await _job_with_tools(tools, doc)
    template = tmp_path / "job_mcp_test.json"
    saved = await tools["cam_export_job_template"](
        file_path=str(template), doc_name=doc
    )
    assert template.exists()
    assert "ToolController" in saved["keys"]

    second = await tools["cam_create_job"](
        model_objects=["Part"], doc_name=doc, template=str(template), label="Again"
    )
    numbers = [tc["tool_number"] for tc in second["tool_controllers"]]
    assert numbers == [1]
    assert second["tool_controllers"][0]["spindle_speed"] == 10000


async def test_tool_library_import_export(
    bridge: XmlRpcBridge, tools: Tools, caps: dict[str, Any], tmp_path: Path
) -> None:
    """A .fctl library with its bit is imported and exported as a .tbl table."""
    root = tmp_path / "Tools"
    (root / "Bit").mkdir(parents=True)
    (root / "Library").mkdir()
    bit_id = f"mcp_test_em_{uuid4().hex[:8]}"
    (root / "Bit" / f"{bit_id}.fctb").write_text(
        json.dumps(
            {
                "version": 2,
                "name": "MCP test endmill 3 mm",
                "shape": "endmill.fcstd",
                "parameter": {
                    "Diameter": "3.0 mm",
                    "CuttingEdgeHeight": "10.0 mm",
                    "Length": "40.0 mm",
                    "ShankDiameter": "3.0 mm",
                    "Flutes": 2,
                },
                "attribute": {},
            }
        )
    )
    library = root / "Library" / "mcp_test.fctl"
    library.write_text(
        json.dumps(
            {
                "version": 1,
                "label": "MCP test",
                "tools": [{"nr": 7, "path": f"{bit_id}.fctb"}],
            }
        )
    )
    lib_id = f"mcp_test_{uuid4().hex[:8]}"
    if caps["tool_system"] != "assets":
        with pytest.raises(ValueError, match=r"FreeCAD 1\.1"):
            await tools["cam_import_tool_library"](
                file_path=str(library), library_id=lib_id
            )
        return

    # The import writes into the asset store of the FreeCAD under test,
    # usually the developer's own; remove both assets again.
    try:
        imported = await tools["cam_import_tool_library"](
            file_path=str(library), library_id=lib_id
        )
        assert [t["number"] for t in imported["tools"]] == [7]

        listed = await tools["cam_list_tool_library"](library=lib_id)
        bits = listed["libraries"][0]["bits"]
        assert [b["number"] for b in bits] == [7]

        table = tmp_path / "mcp_test.tbl"
        exported = await tools["cam_export_tool_library"](
            library=lib_id, file_path=str(table)
        )
        assert exported["tools"] == 1
        text = table.read_text()
        assert "T7" in text
        assert "D3" in text
    finally:
        cleanup = await bridge.execute_python(
            "from Path.Tool import cam_assets\n"
            f"_uris = ({f'toolbitlibrary://{lib_id}'!r}, {f'toolbit://{bit_id}'!r})\n"
            "for _uri in _uris:\n"
            "    if cam_assets.exists(_uri):\n"
            "        cam_assets.delete(_uri)\n"
            "_result_ = [cam_assets.exists(_uri) for _uri in _uris]\n"
        )
        assert cleanup.success, cleanup.error_traceback or cleanup.stderr
        assert cleanup.result == [False, False]
