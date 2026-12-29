"""Build one FreeCAD-side edit request for both external transports."""

from typing import Any

_EDIT_PROGRAM = """
def _edit(doc, obj, properties):
    def busy():
        return FreeCAD.getActiveTransaction() is not None or any(
            d.HasPendingTransaction or d.Transacting or
            getattr(d, "getBookedTransactionID", lambda: 0)()
            for d in FreeCAD.listDocuments().values()
        )

    if busy():
        raise RuntimeError("Finish the active FreeCAD transaction before editing")
    if not properties:
        return

    # Newer builds can book an inactive document independently of the active one.
    booked = getattr(doc, "getBookedTransactionID", None)
    if booked is None:
        close_active = FreeCAD.closeActiveTransaction
        start = FreeCAD.setActiveTransaction
    else:
        commit, cancel = doc.commitTransaction, doc.abortTransaction

    def current_id():
        if booked is not None:
            return booked()
        active = FreeCAD.getActiveTransaction()
        return active[1] if active else 0

    def check_owner():
        if type(owned) is not int or owned <= 0 or current_id() != owned:
            raise RuntimeError("Edit transaction ownership lost. Inspect the document")

    def finish(abort):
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
        if temporary and not busy():
            doc.UndoMode = 0

    # FreeCADCmd defaults to no undo recording, which also disables rollback.
    temporary = doc.UndoMode == 0
    if temporary:
        if FreeCAD.GuiUp or doc.UndoCount or doc.RedoCount:
            raise RuntimeError("Enable undo recording before editing")
        doc.UndoMode = 1
    if doc.UndoMode != 1:
        raise RuntimeError("Cannot record the edit transaction")
    if booked is None:
        owned = start("Edit Object", True)
    else:
        doc.openTransaction("Edit Object")
        owned = booked()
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
