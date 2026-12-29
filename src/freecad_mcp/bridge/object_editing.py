"""Build one FreeCAD-side edit request for both external transports."""

from typing import Any

_EDIT_PROGRAM = """
from typing import Any, Callable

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

def _edit(doc: Any, obj: Any, properties: dict[str, Any]) -> None:
    if _busy():
        raise RuntimeError("Finish the active FreeCAD transaction before editing")
    if not properties:
        return

    # Application-wide recording otherwise links the active document and
    # clears its redo history on the first write to an inactive document.
    previous = FreeCAD.ActiveDocument
    switch = previous is not None and previous is not doc and _booking(doc) is None
    try:
        if switch:
            FreeCAD.setActiveDocument(doc.Name)
            if FreeCAD.ActiveDocument is not doc or _busy():
                raise RuntimeError("Cannot isolate the edit transaction")
        _apply(doc, obj, properties)
    finally:
        if switch and FreeCAD.ActiveDocument is doc:
            FreeCAD.setActiveDocument(previous.Name)

def _apply(doc: Any, obj: Any, properties: dict[str, Any]) -> None:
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
        for name, value in properties.items():
            if hasattr(obj, name):
                check_owner()
                setattr(obj, name, value)
        check_owner()
        doc.recompute()
    except BaseException:
        finish(True)
        raise
    finish(False)

doc = FreeCAD.ActiveDocument if _doc_name is None else FreeCAD.getDocument(_doc_name)
if doc is None:
    raise ValueError("No document found")
obj = doc.getObject(_obj_name)
if obj is None:
    raise ValueError("Object not found: " + repr(_obj_name))
_edit(doc, obj, _properties)
_result_ = {
    "name": obj.Name,
    "label": obj.Label,
    "type_id": obj.TypeId,
    "visibility": obj.ViewObject.Visibility if getattr(obj, "ViewObject", None) else True,
    "children": [c.Name for c in getattr(obj, "OutList", [])],
    "parents": [p.Name for p in getattr(obj, "InList", [])],
}
"""


def build_object_edit_code(
    obj_name: str, properties: dict[str, Any], doc_name: str | None
) -> str:
    """Run the ownership checks and setters together on the FreeCAD thread."""
    return (
        f"_doc_name = {doc_name!r}\n_obj_name = {obj_name!r}\n"
        f"_properties = {properties!r}\n" + _EDIT_PROGRAM
    )
