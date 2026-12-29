"""Exercise transaction changes that are difficult to trigger in a live GUI."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from freecad_mcp.bridge.object_editing import build_object_edit_code


@pytest.fixture
def app() -> SimpleNamespace:
    """Provide an idle application and a mutable transaction identifier."""
    box = SimpleNamespace(Name="Box", Label="Box", TypeId="Part::Box", Length=10)
    doc = SimpleNamespace(
        getObject=lambda _: box,
        recompute=Mock(),
        HasPendingTransaction=False,
        Transacting=False,
        UndoMode=1,
        UndoCount=0,
        RedoCount=0,
    )
    api = SimpleNamespace(
        ActiveDocument=doc, GuiUp=0, listDocuments=lambda: {"Doc": doc}, active=None
    )

    def start(name: str, persist: bool) -> int:
        assert persist
        api.active = (name, 17)
        return 17

    api.getActiveTransaction = lambda: api.active
    api.setActiveTransaction = Mock(side_effect=start)
    api.closeActiveTransaction = Mock(
        side_effect=lambda *_: setattr(api, "active", None)
    )
    return api


def _edit(app: SimpleNamespace) -> None:
    namespace: dict[str, Any] = {"FreeCAD": app}
    code = build_object_edit_code("Box", {"Length": 24}, None)
    exec(compile(code, "<edit>", "exec"), namespace)  # noqa: S102


@pytest.mark.parametrize("fail", [False, True])
@pytest.mark.parametrize("replacement", [None, ("Edit Object", 18)])
def test_recompute_loses_ownership(
    app: SimpleNamespace, fail: bool, replacement: tuple[str, int] | None
) -> None:
    """Neither success nor failure may finalize a replacement with the same name."""
    doc = app.ActiveDocument
    doc.UndoMode = 0

    def nested() -> None:
        app.active = replacement
        if fail:
            raise ValueError("recompute failed")

    doc.recompute.side_effect = nested
    with pytest.raises(RuntimeError, match="ownership lost"):
        _edit(app)
    app.closeActiveTransaction.assert_not_called()
    assert doc.UndoMode == 1


@pytest.mark.parametrize("abort", [True, False])
def test_close_failure(app: SimpleNamespace, abort: bool) -> None:
    """Report uncertain completion without attempting an unrelated recovery."""
    if abort:
        app.ActiveDocument.recompute.side_effect = ValueError("failed")
    app.closeActiveTransaction.side_effect = RuntimeError("close failed")
    with pytest.raises(
        RuntimeError, match="Could not abort" if abort else "Could not commit"
    ):
        _edit(app)
    app.closeActiveTransaction.assert_called_once_with(abort, 17)


@pytest.mark.parametrize("reason", ["GUI", "UndoCount", "RedoCount"])
def test_disabled_recording(app: SimpleNamespace, reason: str) -> None:
    """Preserve disabled GUI recording and any existing history."""
    doc = app.ActiveDocument
    doc.UndoMode = 0
    if reason == "GUI":
        app.GuiUp = 1
    else:
        setattr(doc, reason, 1)
    with pytest.raises(RuntimeError, match="Enable undo"):
        _edit(app)
    assert doc.UndoMode == 0
    app.setActiveTransaction.assert_not_called()


def test_inactive_booking(app: SimpleNamespace) -> None:
    """An empty edit in another document can be invisible to the application."""
    other = SimpleNamespace(
        HasPendingTransaction=False, Transacting=False, getBookedTransactionID=lambda: 3
    )
    app.listDocuments = lambda: {"Doc": app.ActiveDocument, "Other": other}
    with pytest.raises(RuntimeError, match="active FreeCAD transaction"):
        _edit(app)
    app.setActiveTransaction.assert_not_called()
    assert app.ActiveDocument.getObject("Box").Length == 10


@pytest.mark.parametrize("identifier", [0, -1, None, True])
def test_unconfirmed_open(app: SimpleNamespace, identifier: object) -> None:
    """Require a positive transaction ID before the first setter."""

    def start(name: str, _persist: bool) -> object:
        app.active = (name, identifier)
        return identifier

    app.setActiveTransaction = start
    with pytest.raises(RuntimeError, match="ownership lost"):
        _edit(app)
    app.closeActiveTransaction.assert_not_called()
    assert app.ActiveDocument.getObject("Box").Length == 10


def test_close_without_effect(app: SimpleNamespace) -> None:
    """A return from the close call alone cannot confirm completion."""
    app.closeActiveTransaction.side_effect = None
    with pytest.raises(RuntimeError, match="still active"):
        _edit(app)
    app.closeActiveTransaction.assert_called_once_with(False, 17)


def test_object_named_like_booking_method(app: SimpleNamespace) -> None:
    """A non-callable document object must not hide the application API."""
    app.ActiveDocument.getBookedTransactionID = SimpleNamespace()
    _edit(app)
    app.closeActiveTransaction.assert_called_once_with(False, 17)


@pytest.mark.parametrize("pending", [False, True])
@pytest.mark.parametrize("per_document", [False, True])
def test_recording_after_startup_error(
    app: SimpleNamespace, pending: bool, per_document: bool
) -> None:
    """Restore temporary recording only when startup left no transaction."""
    doc = app.ActiveDocument
    doc.UndoMode = 0

    def fail(name: str, _persist: bool = False) -> None:
        if pending:
            if per_document:
                doc.booking = 19
            else:
                app.active = (name, 19)
        raise RuntimeError("startup failed")

    if per_document:
        doc.booking = 0
        doc.getBookedTransactionID = lambda: doc.booking
        doc.openTransaction = fail
        doc.commitTransaction = Mock()
        doc.abortTransaction = Mock()
    else:
        app.setActiveTransaction = fail
    with pytest.raises(RuntimeError, match="startup failed"):
        _edit(app)
    assert doc.UndoMode == int(pending)
    assert doc.getObject("Box").Length == 10
    app.closeActiveTransaction.assert_not_called()
    if per_document:
        doc.commitTransaction.assert_not_called()
        doc.abortTransaction.assert_not_called()
