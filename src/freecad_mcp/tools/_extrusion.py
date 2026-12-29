"""Build one FreeCAD request to create, verify and finalize a Pad or Pocket."""

from freecad_mcp.bridge.transactions import TRANSACTION_PROGRAM

_EXTRUSION = r"""
import math

class _NoCut(Exception):
    "A valid Pocket with negligible volume change must still roll back."

def _check_state(obj: Any) -> None:
    if {"Invalid", "Error", "Touched"} & set(obj.State):
        raise ValueError(obj.Name + " failed verification: " + obj.getStatusString())

def _volume(obj: Any) -> float:
    shape = obj.Shape
    if shape.isNull() or not shape.isValid():
        raise ValueError(obj.Name + " has a null or invalid shape")
    count = len(shape.Solids)
    if count != 1:
        raise ValueError(obj.Name + " expected one solid, found " + str(count))
    volume = shape.Volume
    if not math.isfinite(volume) or volume <= 0:
        raise ValueError(obj.Name + " has invalid solid volume")
    return volume

def _extrude(doc: Any, body: Any, sketch: Any) -> dict:
    original_tip = body.Tip
    created = None

    def apply(check_owner: Callable) -> dict:
        nonlocal created
        if doc.recompute() is False:
            raise ValueError("Baseline recompute failed")
        check_owner()
        _check_state(sketch)
        _check_state(body)
        if body.Tip is not None:
            _check_state(body.Tip)
        if _kind == "Pad" and body.Tip is None and body.Shape.isNull():
            before = 0.0
        else:
            before = _volume(body)

        check_owner()
        feature = body.newObject("PartDesign::" + _kind, _name or _kind)
        created = feature.Name
        check_owner()
        _configure(feature, sketch, check_owner)
        check_owner()
        if doc.recompute() is False:
            raise ValueError(_kind + " recompute failed")
        check_owner()
        _check_state(feature)
        _check_state(sketch)
        _check_state(body)
        if body.Tip != feature:
            raise ValueError("Expected Body Tip to be " + created)
        output = _volume(feature)
        after = _volume(body)
        if not math.isclose(after, output, rel_tol=1e-12, abs_tol=1e-9):
            raise ValueError("Body and feature volumes disagree")
        delta = after - before
        result = {
            "name": created, "label": feature.Label, "type_id": feature.TypeId,
            "volume_before": before, "volume_after": after, "volume_change": delta,
            "solid_count": 1, "committed": True,
        }
        if _kind == "Pad":
            if delta <= 0:
                raise ValueError("Pad did not add material")
        else:
            result["volume_removed"] = -delta
            if abs(delta) < 1e-6:
                result["committed"] = False
                result["warning"] = (
                    "Pocket removed no material. Rolled back the Pocket. "
                    "Check sketch placement and reverse the cut direction if needed."
                )
                raise _NoCut(result)
            if delta >= 0:
                raise ValueError("Pocket increased the Body volume")
        return result

    def verify_rollback(error: BaseException) -> None:
        if body.Tip != original_tip or (created and doc.getObject(created) is not None):
            raise RuntimeError("Could not verify rollback. Inspect the Body") from error

    try:
        with _transaction(doc, _kind + " Sketch", verify_rollback) as check_owner:
            return apply(check_owner)
    except _NoCut as warning:
        return warning.args[0]

doc = FreeCAD.ActiveDocument if _doc_name is None else FreeCAD.getDocument(_doc_name)
if doc is None:
    raise ValueError("No document found")
sketch = doc.getObject(_sketch_name)
if sketch is None:
    raise ValueError("Sketch not found: " + repr(_sketch_name))
body = next((obj for obj in doc.Objects
             if obj.TypeId == "PartDesign::Body" and sketch in obj.Group), None)
if body is None:
    raise ValueError("Sketch must be inside a PartDesign Body for " + _kind + " operation")
_result_ = _extrude(doc, body, sketch)
"""


def build_extrusion_code(
    kind: str, sketch_name: str, name: str | None, doc_name: str | None, configure: str
) -> str:
    """Combine the common ownership and verification code with feature setters."""
    return (
        TRANSACTION_PROGRAM
        + f"_kind = {kind!r}\n_sketch_name = {sketch_name!r}\n"
        + f"_doc_name = {doc_name!r}\n_name = {name!r}\n"
        + configure
        + _EXTRUSION
    )
