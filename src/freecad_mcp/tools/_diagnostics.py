"""Shared FreeCAD-side diagnostics for recompute and read-only validation.

Run the baseline, optional recompute and result inspection in one bridge request.
FreeCAD's Python environment does not need the MCP package installed.
"""

from typing import Any, Literal

from freecad_mcp.errors import failure_reason, public_message

_PROGRAM = r"""
import math
import re
from collections import deque
from typing import Any

def _text(value: Any) -> str:
    # Keep FreeCAD status messages usable on XML-RPC as well as JSON.
    return re.sub(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]",
                  "\ufffd", str(value)[:2048])

def _key(obj: Any) -> tuple[str, str]:
    return obj.Document.Name, obj.Name

def _identity(obj: Any) -> dict:
    return {"document": obj.Document.Name, "name": obj.Name}

def _dependents(obj: Any, limit: int) -> tuple[list, bool]:
    # InList points to consumers. Group membership can introduce duplicate edges.
    seen = {_key(obj)}
    queue = deque(obj.InList)
    result = []
    while queue:
        child = queue.popleft()
        key = _key(child)
        if key in seen:
            continue
        if len(result) == limit:
            return result, True
        seen.add(key)
        result.append(_identity(child))
        queue.extend(child.InList)
    return result, False

_required = {
    "Part::Cut": ("Base", "Tool"), "Part::Fuse": ("Base", "Tool"),
    "Part::Common": ("Base", "Tool"), "PartDesign::Pad": ("Profile",),
    "PartDesign::Pocket": ("Profile",),
}
_shape_expected = set(_required) | {
    "Part::Box", "Part::Cylinder", "Part::Sphere", "Part::Cone", "Part::Torus",
}

def _references(obj: Any, failed: bool) -> list:
    broken = []
    for prop in obj.PropertiesList:
        kind = obj.getTypeIdOfProperty(prop)
        required = failed and prop in _required.get(obj.TypeId, ())
        if not required and kind not in (
            "App::PropertyLinkSub", "App::PropertyLinkSubList",
            "App::PropertyXLinkSub", "App::PropertyXLinkSubList",
        ):
            continue
        try:
            value = getattr(obj, prop)
        except Exception:
            broken.append({"property": prop, "reason": "Cannot read link"})
            continue
        if value is None:
            # Unset optional links (BaseFeature, UpToFace, etc.) are normal.
            if required:
                broken.append({"property": prop, "reason": "Missing input"})
            continue
        if "LinkSub" not in kind:
            continue
        for target, names in (value if kind.endswith("List") else [value]):
            if target is None:
                broken.append({"property": prop, "reason": "Missing target"})
                continue
            for name in ([names] if isinstance(names, str) else names):
                # Empty subnames refer to the whole object. Named datums and
                # mapped paths are not necessarily indexed shape elements.
                if not re.fullmatch(r"(Face|Edge|Vertex)[0-9]+", name):
                    continue
                try:
                    element = target.getSubObject(name)
                    missing = element is None or element.isNull()
                except Exception:
                    missing = True
                if missing:
                    broken.append({"property": prop, "target": _identity(target),
                                   "subelement": name, "reason": "Unresolved subelement"})
    return broken

def _inspect(obj: Any, measures: bool = False) -> dict:
    state = list(obj.State)
    failed = "Invalid" in state or "Error" in state
    try:
        status = _text(obj.getStatusString())
    except Exception:
        status = ""
    errors = [status or "FreeCAD reported an error"] if failed else []
    warnings = []
    refs = _references(obj, failed)
    for ref in refs:
        errors.append(ref["property"] + ": " + ref["reason"] +
                      (" " + ref["subelement"] if "subelement" in ref else ""))
    volume = area = None
    shape_valid = True
    has_shape = False
    try:
        shape = getattr(obj, "Shape", None)
        has_shape = shape is not None and not shape.isNull()
        if not has_shape:
            # Sketch construction geometry and containers need no output solid.
            if obj.TypeId in _shape_expected:
                shape_valid = False
                errors.append("Expected a non-null output shape")
            elif obj.TypeId.startswith("Sketcher::"):
                warnings.append("Sketch has no output geometry")
        else:
            shape_valid = shape.isValid()
            if not shape_valid:
                errors.append("Shape geometry is invalid")
    except Exception as exc:
        shape_valid = False
        errors.append("Error checking shape: " + _text(exc))
    if measures and shape_valid and has_shape:
        try:
            volume, area = shape.Volume, shape.Area
            if not math.isfinite(volume) or not math.isfinite(area):
                volume = area = None
                warnings.append("Shape measurements are non-finite")
            elif volume <= 0 and not obj.TypeId.startswith("Sketcher::"):
                warnings.append("Shape has non-positive volume: " + str(volume))
        except Exception:
            warnings.append("Shape measurements unavailable")
    if measures and hasattr(obj, "BaseFeature") and obj.BaseFeature is None:
        if obj.TypeId not in ("PartDesign::Body", "Sketcher::SketchObject"):
            warnings.append("PartDesign feature has no base feature")
    return {
        **_identity(obj), "label": _text(obj.Label), "type_id": obj.TypeId,
        "valid": not errors, "state": state, "status_text": status,
        "has_errors": failed, "shape_valid": shape_valid,
        "recompute_needed": "Touched" in state, "volume": volume, "area": area,
        "broken_references": refs, "error_messages": errors, "warnings": warnings,
    }

def _objects(doc: Any) -> list:
    # Include upstream dependencies in other documents, as recompute_document did.
    local = doc.Objects
    objects = {_key(obj): obj for obj in local}
    if local:
        for obj in FreeCAD.getDependentObjects(local):
            objects[_key(obj)] = obj
    return list(objects.values())

def _diagnose(obj: Any, record: dict, before: dict | None, remaining: int = 128) -> None:
    children, truncated = _dependents(obj, min(remaining, 128))
    record["affected_dependents"] = children
    record["dependents_truncated"] = truncated
    change = "current"
    if before is not None:
        old = before.get(_key(obj))
        if old is None or old["valid"] or (record["has_errors"] and not old["has_errors"]):
            change = "new"
        elif ({"Invalid", "Error"}.intersection(old["state"]) !=
              {"Invalid", "Error"}.intersection(record["state"]) or
              any(old[k] != record[k] for k in ("error_messages", "broken_references"))):
            change = "changed"
        else:
            change = "pre_existing"
    record["change"] = change

def _document(doc: Any, mode: str) -> dict:
    before = None
    touched = 0
    error = None
    if mode != "validate":
        before = {_key(obj): _inspect(obj) for obj in _objects(doc)}
        if mode == "force":
            for obj in doc.Objects:
                if hasattr(obj, "touch"):
                    obj.touch()
                    touched += 1
        try:
            if doc.recompute() is False:
                error = "FreeCAD reported recompute failure"
        except Exception as exc:
            error = "FreeCAD recompute failed: " + _text(exc)
    diagnostics = []
    # Repeated downstream paths can otherwise exhaust the bridge result budget.
    remaining = 1024
    needing = []
    for obj in _objects(doc):
        record = _inspect(obj)
        if obj.Document.Name == doc.Name and record["recompute_needed"]:
            needing.append(obj.Name)
        if not record["valid"]:
            _diagnose(obj, record, before, remaining)
            remaining -= len(record["affected_dependents"])
            diagnostics.append(record)
    if mode != "validate":
        if diagnostics and error is None:
            error = "Document contains objects with recompute errors"
        return {"success": error is None, "error": error, "touch_count": touched,
                "invalid_objects": [
                    {k: r[k] for k in ("document", "name", "label", "state")}
                    for r in diagnostics
                ], "diagnostics": diagnostics}

    local = [r for r in diagnostics if r["document"] == doc.Name]
    count = len(doc.Objects)
    summary = "Document '" + doc.Name + "'"
    if diagnostics:
        summary += " has issues: " + str(len(diagnostics)) + " failing objects including dependencies"
    elif needing:
        summary += " needs recompute"
    else:
        summary += " is healthy: all " + str(count) + " objects are valid"
    return {
        "valid": not diagnostics, "doc_name": doc.Name, "total_objects": count,
        "valid_objects": count - len(local),
        "invalid_objects": [r["name"] for r in local if not r["shape_valid"]],
        "objects_with_errors": [r["name"] for r in local if r["has_errors"]],
        "objects_needing_recompute": needing, "recompute_needed": bool(needing),
        "summary": summary, "diagnostics": diagnostics,
    }

doc = FreeCAD.ActiveDocument if _doc_name is None else FreeCAD.getDocument(_doc_name)
if doc is None:
    raise ValueError("No active document found")
if _mode == "object":
    obj = doc.getObject(_object_name)
    if obj is None:
        raise ValueError("Object not found: " + _object_name)
    record = _inspect(obj, True)
    _diagnose(obj, record, None)
    _result_ = {**record, "object_name": obj.Name,
                "diagnostics": [] if record["valid"] else [record]}
else:
    _result_ = _document(doc, _mode)
"""


def build_diagnostics_code(
    doc_name: str | None,
    mode: Literal["validate", "object", "force", "recompute"],
    object_name: str | None = None,
) -> str:
    """Build one inspection request with optional recompute or object selection."""
    return (
        f"_doc_name = {doc_name!r}\n_mode = {mode!r}\n_object_name = {object_name!r}\n"
        + _PROGRAM
    )


async def recompute_result(
    bridge: Any, doc_name: str | None, *, force: bool
) -> dict[str, Any]:
    """Keep the two recompute entry points consistent, including bridge errors."""
    code = build_diagnostics_code(doc_name, "force" if force else "recompute")
    result = await bridge.execute_python(code)
    if (
        result.success
        and isinstance(result.result, dict)
        and "success" in result.result
    ):
        data = result.result
        error = data.get("error")
        if error:
            error = public_message(error, "FreeCAD recompute failed")
        elif not data["success"]:
            error = "Document contains objects with recompute errors"
        return {**data, "error": error}
    return {
        "success": False,
        "error": failure_reason(result, "Failed to verify recompute result"),
        "touch_count": 0,
        "invalid_objects": [],
        "diagnostics": [],
    }
