"""Exercise the catalog benchmark's independent shape check without inference."""

from uuid import uuid4

import pytest

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.run_catalog import CHECK, execute, score
from tests.integration.auth_support import integration_proxy


@pytest.mark.integration
def test_null_shape_fails_without_stopping_next_trial() -> None:
    """A failed construction must not prevent scoring a later valid solid."""
    with integration_proxy() as proxy:
        failures = [
            score(
                "part",
                ["create_box"],
                "DONE",
                "DONE",
                execute(proxy, CHECK + f"\n_result_=matches({shape},16,12,3)"),
            )
            for shape in ("Part.Shape()", "Part.makeBox(16,12,3)")
        ]
    assert failures == ["incorrect artifact or document state", ""]


@pytest.mark.integration
@pytest.mark.parametrize("xz", [False, True])
def test_sketch_plane_matters_for_identical_solids(xz: bool) -> None:
    """A reversed 10 mm pad from XZ has the right volume and the wrong design."""
    name = "PlaneTest_" + uuid4().hex
    with integration_proxy() as proxy:
        result = execute(
            proxy,
            CHECK
            + f"""
import Sketcher
d = FreeCAD.newDocument({name!r})
try:
    b = d.addObject("PartDesign::Body", "Body")
    s = b.newObject("Sketcher::SketchObject", "Sketch")
    if {xz}:
        s.Placement=FreeCAD.Placement(FreeCAD.Vector(), FreeCAD.Rotation(FreeCAD.Vector(1,0,0),90))
    h = {4 if xz else 10}
    points = [FreeCAD.Vector(x,y,0) for x,y in [(0,0),(20,0),(20,h),(0,h)]]
    for i in range(4):
        s.addGeometry(Part.LineSegment(points[i-1],points[i]),False)
    pad = b.newObject("PartDesign::Pad","Pad")
    pad.Profile=s
    pad.Length = {10 if xz else 4}
    pad.Reversed = {xz}
    d.recompute()
    # Isolate the design check from STEP IO.
    def exported():
        return True
    _result_ = [matches(b.Shape,20,10,4), bool({TASKS["sketch-export"].check})]
finally:
    FreeCAD.closeDocument(d.Name)
""",
        )
    assert result == [True, not xz]
