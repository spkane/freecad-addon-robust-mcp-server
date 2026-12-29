"""Shared FreeCAD-side transaction ownership for verified mutations.

The operation receives an ownership check to call around reentrant work.
Only a confirmed abort runs the operation-specific rollback verifier.
"""

TRANSACTION_PROGRAM = r"""
from contextlib import contextmanager
from typing import Any, Callable, Iterator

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

@contextmanager
def _transaction(doc: Any, title: str, verify_rollback: Callable | None = None) -> Iterator[Callable]:
    if _busy():
        raise RuntimeError("Finish the active FreeCAD transaction before editing")
    # Application-wide recording otherwise links the active document and
    # clears its redo history on the first write to an inactive document.
    previous = FreeCAD.ActiveDocument
    switch = previous is not None and previous is not doc and _booking(doc) is None
    try:
        if switch:
            FreeCAD.setActiveDocument(doc.Name)
            if FreeCAD.ActiveDocument is not doc or _busy():
                raise RuntimeError("Cannot isolate the edit transaction")
        with _apply(doc, title, verify_rollback) as check_owner:
            yield check_owner
    finally:
        if switch and FreeCAD.ActiveDocument is doc:
            FreeCAD.setActiveDocument(previous.Name)

@contextmanager
def _apply(doc: Any, title: str, verify_rollback: Callable | None = None) -> Iterator[Callable]:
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
            owned = start(title, True)
        else:
            doc.openTransaction(title)
            owned = booked()
    except BaseException:
        if temporary and not _busy() and not doc.UndoCount and not doc.RedoCount:
            doc.UndoMode = 0
        raise
    check_owner()
    try:
        yield check_owner
    except BaseException as error:
        finish(True)
        if verify_rollback is not None:
            verify_rollback(error)
        raise
    finish(False)
"""
