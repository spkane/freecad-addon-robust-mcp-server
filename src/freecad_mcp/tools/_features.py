"""Build verified Boolean, fillet and chamfer edits for the FreeCAD process."""

import math

from freecad_mcp.bridge.transactions import TRANSACTION_PROGRAM
from freecad_mcp.errors import ToolFailure

_FEATURE = r"""
import math
import re

def _measure(obj):
    if {"Touched", "Invalid", "Error"} & set(obj.State):
        raise ValueError(obj.Name + " failed verification: " + obj.getStatusString())
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        raise ValueError(obj.Name + " has no shape")
    # OCC can represent an empty intersection with a valid, non-null compound.
    if not shape.Vertexes and not shape.Edges and not shape.Faces:
        raise ValueError(obj.Name + ": the result is empty")
    if not shape.isValid():
        raise ValueError(obj.Name + " has an invalid shape")
    count = len(shape.Solids)
    volume = shape.Volume if count else None
    if count and (not math.isfinite(volume) or volume <= 0):
        raise ValueError(obj.Name + " has invalid solid volume")
    return count, volume

def _same(a, b):
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)

def _verify(inputs, output):
    count, volume = output
    volumes = [v for _, v in inputs]
    if _op == "cut" and volumes[0] is not None:
        if not count:
            raise ValueError("Cut left no solid material")
        removed = volumes[0] - volume
        # Subtraction loses precision at the base scale, even for tiny cutters.
        rounding = max(1e-9, 8 * math.ulp(volumes[0]))
        if removed <= rounding:
            raise ValueError("Cut removed no material. Check the cutter placement")
        if (volumes[1] is not None and removed > volumes[1]
                and not math.isclose(removed, volumes[1], rel_tol=1e-9, abs_tol=rounding)):
            raise ValueError("Cut removed more material than the cutter volume")
    if None in volumes:
        return
    if not count:
        raise ValueError("Expected a solid result")
    if _op in ("common", "common_all"):
        if volume > min(volumes) and not _same(volume, min(volumes)):
            raise ValueError("Intersection exceeds the smallest input volume")
    if _op in ("fuse", "fuse_all"):
        if ((volume < max(volumes) and not _same(volume, max(volumes)))
                or (volume > sum(volumes) and not _same(volume, sum(volumes)))):
            raise ValueError("Fusion volume outside input bounds")

def _edges(obj):
    count = len(obj.Shape.Edges)
    if _selected is None:
        if not count:
            raise ValueError("Object has no edges")
        return list(range(1, count + 1))
    indices = []
    for edge in _selected:
        if not re.fullmatch("Edge[1-9][0-9]*", edge) or int(edge[4:]) > count:
            raise ValueError("Expected an existing EdgeN, got " + repr(edge))
        indices.append(int(edge[4:]))
    if not indices or len(set(indices)) != len(indices):
        raise ValueError("Supply distinct EdgeN references or omit edges for all")
    return indices

def _configure(feature, objects, body, indices, check_owner):
    base = objects[0]
    if indices:
        if body is not None:
            feature.Base = (base, ["Edge" + str(i) for i in indices])
            check_owner()
            if _op == "fillet":
                feature.Radius = _size
            else:
                feature.Size = _size
        else:
            feature.Base = base
            check_owner()
            feature.Edges = [(i, _size, _size) for i in indices]
    elif _op == "cut":
        feature.Base = base
        check_owner()
        feature.Tool = objects[1]
    elif _op in ("common", "fuse"):
        feature.Shapes = objects
    else:
        # Preserve the multi-input tools' existing static Part::Feature result.
        shape = base.Shape
        for other in objects[1:]:
            shape = shape.fuse(other.Shape) if _op == "fuse_all" else shape.common(other.Shape)
        check_owner()
        feature.Shape = shape

def _run(doc, objects):
    base = objects[0]
    body = None
    kind = "Part::Feature"
    if _op in ("fillet", "chamfer"):
        body = next((obj for obj in doc.Objects
                     if obj.TypeId == "PartDesign::Body" and base in obj.Group), None)
        if body is not None and body.Tip != base:
            raise ValueError("Select the current Body Tip for " + _op)
        kind = ("PartDesign::" if body is not None else "Part::") + _op.capitalize()
    elif _op in ("fuse", "common", "cut"):
        kind = {"fuse": "Part::MultiFuse", "common": "Part::MultiCommon", "cut": "Part::Cut"}[_op]

    created = None
    def verify_rollback(error):
        if created is None:
            return
        if doc.getObject(created) is not None:
            raise RuntimeError("Feature remains after rollback. Inspect the document") from error
        if body is not None:
            # Aborting a failed dress-up can leave the restored Body touched.
            if "Touched" in body.State and not _busy():
                doc.recompute([body])
            solids, volume = _measure(body)
            if body.Tip != base or solids != 1 or not _same(volume, baseline[1]):
                raise RuntimeError("Could not verify rollback. Inspect the Body") from error

    with _transaction(doc, _op.replace("_", " ").title(), verify_rollback) as check_owner:
        if doc.recompute() is False:
            raise ValueError("Baseline recompute failed")
        check_owner()
        inputs = [_measure(obj) for obj in objects]
        if body is not None:
            baseline = _measure(body)
            if (body.Tip != base or baseline[0] != 1 or inputs[0][0] != 1
                    or not _same(baseline[1], inputs[0][1])):
                raise ValueError("Expected a single solid matching the current Body Tip")
        indices = _edges(base) if _op in ("fillet", "chamfer") else None
        check_owner()
        feature = body.newObject(kind, _name) if body is not None else doc.addObject(kind, _name)
        created = feature.Name
        check_owner()
        _configure(feature, objects, body, indices, check_owner)
        check_owner()
        if doc.recompute() is False:
            raise ValueError(_op + " recompute failed")
        check_owner()
        output = _measure(feature)
        count, volume = output
        _verify(inputs, output)
        if indices and feature.Shape.isSame(base.Shape):
            raise ValueError(_op + " did not change the selected shape")
        if body is not None:
            solids, actual = _measure(body)
            if body.Tip != feature or count != 1 or solids != 1 or not _same(actual, volume):
                raise ValueError("Body Tip or volume does not match " + created)
        result = {"name": created, "label": feature.Label, "type_id": feature.TypeId,
                  "volume": volume, "solid_count": count, "committed": True}
        if _op in ("cut", "fillet", "chamfer"):
            before = inputs[0][1]
            result.update(volume_before=before, volume_after=volume)
            if before is not None and volume is not None:
                result["volume_change"] = volume - before
                if _op == "cut":
                    result["volume_removed"] = before - volume
        return result

doc = FreeCAD.ActiveDocument if _doc is None else FreeCAD.getDocument(_doc)
if doc is None:
    raise ValueError("No document found")
objects = []
for name in _names:
    obj = doc.getObject(name)
    if obj is None:
        raise ValueError("Object not found: " + repr(name))
    objects.append(obj)
_result_ = _run(doc, objects)
"""


def build_feature_code(
    operation: str,
    names: list[str],
    name: str,
    doc_name: str | None,
    *,
    size: float | None = None,
    edges: list[str] | None = None,
) -> str:
    """Send the operation, its validation and its commit as one bridge request."""
    if operation in {"fillet", "chamfer"}:
        if size is None or not math.isfinite(size) or size <= 0:
            raise ToolFailure("Specify a finite positive radius or size")
    elif len(names) < 2:
        raise ToolFailure("Need at least 2 objects for a Boolean operation")
    return (
        TRANSACTION_PROGRAM
        + f"_op = {operation!r}\n_names = {names!r}\n_name = {name!r}\n"
        + f"_doc = {doc_name!r}\n_size = {size!r}\n_selected = {edges!r}\n"
        + _FEATURE
    )
