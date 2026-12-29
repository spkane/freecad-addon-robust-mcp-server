"""Build the shared FreeCAD-side property edit, including pre-commit read-back."""

from typing import Any

_EDIT_PROGRAM = r"""
import math
from typing import Any, Callable

def _expressions(obj: Any, name: str) -> dict[str, str]:
    # Component expressions can start with a dot, e.g. .Placement.Base.x.
    return {path: expression for path, expression in obj.ExpressionEngine
            if path.lstrip(".").split(".")[0].split("[")[0] == name}

def _link(doc: Any, value: Any) -> Any:
    if isinstance(value, dict):
        if value.get("document", doc.Name) != doc.Name:
            raise ValueError("Links must refer to this document")
        value = value.get("name")
    target = doc.getObject(value) if isinstance(value, str) and value else None
    if target is None:
        raise ValueError("Unknown link target. Use an internal object name")
    return target

def _convert(doc: Any, kind: str, value: Any) -> Any:
    if kind == "App::PropertyLink":
        return None if value is None else _link(doc, value)
    if kind in ("App::PropertyLinkList", "App::PropertyLinkSubList"):
        if not isinstance(value, list):
            raise ValueError("Expected a list of object names")
        if kind == "App::PropertyLinkSubList":
            return [_convert(doc, "App::PropertyLinkSub", item) for item in value]
        return [_link(doc, item) for item in value]
    if kind == "App::PropertyLinkSub" and value is not None:
        if isinstance(value, (str, dict)):
            return (_link(doc, value), [])
        if (not isinstance(value, list) or len(value) != 2
                or not isinstance(value[1], list)
                or not all(isinstance(s, str) for s in value[1])):
            raise ValueError("Expected [object name, subelement names]")
        return (_link(doc, value[0]), value[1])
    if kind == "App::PropertyPlacement":
        if not isinstance(value, dict) or set(value) != {"position", "rotation"}:
            raise ValueError("Placement needs position and rotation")
        for triple in value.values():
            if (not isinstance(triple, list) or len(triple) != 3 or
                    any(type(n) not in (int, float) or not math.isfinite(n) for n in triple)):
                raise ValueError("Placement needs two finite numeric triples")
        return FreeCAD.Placement(FreeCAD.Vector(*value["position"]),
                                 FreeCAD.Rotation(*value["rotation"]))
    return value

# Keep snapshots independent of mutable FreeCAD wrappers and wire constraints.
# A single sentinel makes NaNs compare equal even inside nested properties.
_nan = object()

def _snapshot(value: Any) -> Any:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        return _nan if math.isnan(value) else value
    if isinstance(value, set) and all(type(v) is int for v in value):
        return [_snapshot(v) for v in sorted(value)]
    if isinstance(value, (tuple, list)):
        return [_snapshot(v) for v in value]
    if isinstance(value, dict):
        if not all(isinstance(k, str) for k in value):
            raise ValueError("Property mappings require text keys")
        return {_snapshot(k): _snapshot(v) for k, v in value.items()}
    if isinstance(value, FreeCAD.Units.Quantity):
        return _snapshot(value.Value)
    if isinstance(value, FreeCAD.Placement):
        return _snapshot({"position": list(value.Base), "rotation": value.Rotation.toEuler()})
    if isinstance(value, FreeCAD.Vector):
        return _snapshot(list(value))
    if hasattr(value, "isDerivedFrom") and value.isDerivedFrom("App::DocumentObject"):
        return {"name": value.Name, "document": value.Document.Name}
    raise ValueError("Unsupported property type for read-back: " + type(value).__name__)

def _wire(value: Any) -> Any:
    if value is _nan or (type(value) is float and not math.isfinite(value)):
        raise ValueError("Non-finite property value")
    if type(value) is int and not -(2**31) <= value < 2**31:
        return str(value)
    if type(value) is str:
        if any(c not in "\t\n\r" and not (32 <= ord(c) <= 0xD7FF or
                0xE000 <= ord(c) <= 0xFFFD or ord(c) >= 0x10000) for c in value):
            raise ValueError("Property text cannot be represented in XML-RPC")
    if isinstance(value, list):
        return [_wire(v) for v in value]
    if isinstance(value, dict):
        return {_wire(k): _wire(v) for k, v in value.items()}
    return value

def _prepare(doc: Any, obj: Any, properties: dict[str, Any]) -> dict:
    plan = {}
    for name, value in properties.items():
        if name not in obj.PropertiesList:
            raise ValueError("Unknown property: " + name)
        if name == "ExpressionEngine" or "ReadOnly" in obj.getEditorMode(name):
            raise ValueError("Read-only property: " + name)
        expressions = _expressions(obj, name)
        kind = obj.getTypeIdOfProperty(name)
        # A string map can use both wrapper keys as literal data.
        if (isinstance(value, dict) and set(value) == {"value", "replace_expression"}
                and value["replace_expression"] is True):
            value = value["value"]
        elif expressions:
            raise ValueError(name + " is expression-driven. Set replace_expression explicitly")
        elif kind != "App::PropertyMap" and isinstance(value, dict) and "replace_expression" in value:
            raise ValueError("Expected value and replace_expression=true for " + name)
        converted = _convert(doc, kind, value)
        plan[name] = (converted, expressions, _snapshot(getattr(obj, name)))
    return plan

def _result(obj: Any, names: dict) -> dict:
    return _wire({
        "name": obj.Name,
        "label": obj.Label,
        "type_id": obj.TypeId,
        "properties": {name: _snapshot(getattr(obj, name)) for name in names},
        "visibility": obj.ViewObject.Visibility if getattr(obj, "ViewObject", None) else True,
        "children": [c.Name for c in getattr(obj, "OutList", [])],
        "parents": [p.Name for p in getattr(obj, "InList", [])],
    })


def _booking(doc: Any) -> Callable[[], int] | None:
    # A document can expose a contained object under the same attribute name.
    method = getattr(doc, "getBookedTransactionID", None)
    return method if callable(method) else None

def _busy() -> bool:
    if FreeCAD.getActiveTransaction() is not None:
        return True
    for document in FreeCAD.listDocuments().values():
        booked = _booking(document)
        if document.HasPendingTransaction or document.Transacting or (booked and booked()):
            return True
    return False

def _edit(doc: Any, obj: Any, properties: dict[str, Any]) -> dict:
    if _busy():
        raise RuntimeError("Finish the active FreeCAD transaction before editing")
    if not properties:
        return _result(obj, {})
    plan = _prepare(doc, obj, properties)

    # Application-wide recording otherwise links the active document and
    # clears its redo history on the first write to an inactive document.
    previous = FreeCAD.ActiveDocument
    switch = previous is not None and previous is not doc and _booking(doc) is None
    try:
        if switch:
            FreeCAD.setActiveDocument(doc.Name)
            if FreeCAD.ActiveDocument is not doc or _busy():
                raise RuntimeError("Cannot isolate the edit transaction")
        return _apply(doc, obj, plan)
    finally:
        if switch and FreeCAD.ActiveDocument is doc:
            FreeCAD.setActiveDocument(previous.Name)

def _apply(doc: Any, obj: Any, plan: dict) -> dict:
    booked = _booking(doc)
    if booked is None:
        close_active = FreeCAD.closeActiveTransaction
        start = FreeCAD.setActiveTransaction
    else:
        commit, cancel = doc.commitTransaction, doc.abortTransaction

    def current_id() -> int:
        if booked is not None:
            return booked()
        active = FreeCAD.getActiveTransaction()
        return active[1] if active else 0

    def check_owner() -> None:
        if type(owned) is not int or owned <= 0 or current_id() != owned:
            raise RuntimeError("Edit transaction ownership lost. Inspect the document")

    def finish(abort: bool) -> None:
        check_owner()
        try:
            if booked is None:
                # On 1.1 a document close can leave an empty transaction active.
                close_active(abort, owned)
            elif abort:
                cancel()
            else:
                commit()
        except Exception as error:
            action = "abort" if abort else "commit"
            raise RuntimeError("Could not " + action + " edit. Inspect the document") from error
        if current_id() or doc.HasPendingTransaction:
            raise RuntimeError("Edit transaction still active. Inspect the document")
        if temporary and not _busy():
            doc.UndoMode = 0

    # FreeCADCmd defaults to no undo recording, which also disables rollback.
    temporary = doc.UndoMode == 0
    if temporary and (FreeCAD.GuiUp or doc.UndoCount or doc.RedoCount):
        raise RuntimeError("Enable undo recording before editing")
    try:
        if temporary:
            doc.UndoMode = 1
        if doc.UndoMode != 1:
            raise RuntimeError("Cannot record the edit transaction")
        if booked is None:
            owned = start("Edit Object", True)
        else:
            doc.openTransaction("Edit Object")
            owned = booked()
    except BaseException:
        if temporary and not _busy() and not doc.UndoCount and not doc.RedoCount:
            doc.UndoMode = 0
        raise
    check_owner()
    try:
        for name, (value, expressions, _) in plan.items():
            if _expressions(obj, name) != expressions:
                raise ValueError("Expression changed during edit of " + name)
            for path in expressions:
                check_owner()
                obj.setExpression(path, None)
            check_owner()
            try:
                setattr(obj, name, value)
            except (TypeError, ValueError, RuntimeError) as error:
                raise ValueError("FreeCAD rejected property " + name + ": " + str(error)) from error
        check_owner()
        doc.recompute()
        check_owner()
        if "Invalid" in obj.State or "Error" in obj.State:
            raise ValueError("Edited object is invalid after recompute")
        for name in plan:
            if _expressions(obj, name):
                raise ValueError("Unexpected expression after editing " + name)
        result = _result(obj, plan)
    except BaseException as error:
        finish(True)
        try:
            restored = all(_snapshot(getattr(obj, key)) == old and
                           _expressions(obj, key) == bindings
                           for key, (_, bindings, old) in plan.items())
        except Exception:
            restored = False
        if not restored:
            raise RuntimeError("Could not verify rollback. Inspect the document") from error
        if isinstance(error, ValueError):
            raise ValueError("Requested properties restored. " + str(error)) from error
        raise
    finish(False)
    return result

doc = FreeCAD.ActiveDocument if _doc_name is None else FreeCAD.getDocument(_doc_name)
if doc is None:
    raise ValueError("No document found")
obj = doc.getObject(_obj_name)
if obj is None:
    raise ValueError("Object not found: " + repr(_obj_name))
_result_ = _edit(doc, obj, _properties)
"""


def build_object_edit_code(
    obj_name: str, properties: dict[str, Any], doc_name: str | None
) -> str:
    """Run the ownership checks and setters together on the FreeCAD thread."""
    return (
        f"_doc_name = {doc_name!r}\n_obj_name = {obj_name!r}\n"
        f"_properties = {properties!r}\n" + _EDIT_PROGRAM
    )
