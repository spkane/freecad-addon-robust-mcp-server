"""Measure the axis-aligned benchmark plate independently of its construction."""

from typing import Any

import pytest

# Supply only the final TopoShape as 'shape' in FreeCAD. An opening must share
# its rim with the cylindrical wall, even for a blind floor thinner than 0.05 mm.
MEASURE_PLATE = """
import Part

def measure_plate(s):
    bounds = s.BoundBox
    rims = []
    for face in s.Faces:
        if not isinstance(face.Surface, Part.Plane):
            continue
        for wire in face.Wires:
            if not wire.isSame(face.OuterWire):
                rims.extend(wire.Edges)

    holes = []
    for face in s.Faces:
        wall = face.Surface
        if not isinstance(wall, Part.Cylinder):
            continue
        ends = sorted(edge.Curve.Center.z for edge in face.Edges
                      if isinstance(edge.Curve, Part.Circle) and edge.isClosed()
                      and any(edge.isSame(rim) for rim in rims))
        holes.append({
            "x": wall.Center.x - bounds.XMin,
            "y": wall.Center.y - bounds.YMin,
            "diameter": 2 * wall.Radius,
            "vertical": abs(wall.Axis.z) > 1 - 1e-12,
            "ends": [z - bounds.ZMin for z in ends],
        })
    return {
        "valid": s.isValid(),
        "solids": len(s.Solids),
        "size": [bounds.XLength, bounds.YLength, bounds.ZLength],
        "volume": s.Volume,
        "holes": holes,
    }

_result_ = measure_plate(shape)
"""

_TOLERANCE_MM = 0.05


def assert_plate(measured: dict[str, Any]) -> None:
    """Check the finished solid in millimetres relative to its lower corner."""
    assert measured["valid"] and measured["solids"] == 1, measured
    assert measured["size"] == pytest.approx([100, 50, 6], abs=_TOLERANCE_MM), (
        f"plate dimensions: {measured['size']}"
    )
    holes = sorted(measured["holes"], key=lambda h: h["x"])
    assert len(holes) == 2, f"hole count: {holes}"
    for hole, x in zip(holes, (15, 85), strict=True):
        assert [hole["x"], hole["y"]] == pytest.approx([x, 25], abs=_TOLERANCE_MM), (
            f"hole center: {hole}"
        )
        assert hole["diameter"] == pytest.approx(8, abs=_TOLERANCE_MM), (
            f"hole diameter: {hole}"
        )
        assert hole["vertical"] and hole["ends"] == pytest.approx(
            [0, measured["size"][2]], abs=_TOLERANCE_MM
        ), f"through-hole openings: {hole}"
