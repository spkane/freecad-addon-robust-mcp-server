"""Exercise transaction changes that are difficult to trigger in a live GUI."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from freecad_mcp.bridge.base import ExecutionResult
from freecad_mcp.bridge.embedded import EmbeddedBridge
from freecad_mcp.bridge.object_editing import build_object_edit_code
from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge


@pytest.fixture
def app() -> SimpleNamespace:
    """Provide an idle application and a mutable transaction identifier."""
    box = SimpleNamespace(
        Name="Box",
        Label="Box",
        TypeId="Part::Box",
        Length=10,
        PropertiesList=["Length"],
        ExpressionEngine=[],
        State=[],
        getEditorMode=lambda _: [],
        getTypeIdOfProperty=lambda _: "App::PropertyLength",
    )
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


def _edit(
    app: SimpleNamespace, properties: dict[str, Any] | None = None
) -> dict[str, Any]:
    namespace: dict[str, Any] = {"FreeCAD": app}
    code = build_object_edit_code(
        "Box", {"Length": 24} if properties is None else properties, None
    )
    exec(compile(code, "<edit>", "exec"), namespace)  # noqa: S102
    return namespace["_result_"]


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


@pytest.mark.parametrize("unknown", ["ReversedX", "Name", "getEditorMode", "__class__"])
def test_preflight_rejects_non_properties(app: SimpleNamespace, unknown: str) -> None:
    """An invalid later key cannot open a transaction or write the first key."""
    with pytest.raises(ValueError, match=unknown):
        _edit(app, {"Length": 25, unknown: True})
    app.setActiveTransaction.assert_not_called()
    assert app.ActiveDocument.getObject("Box").Length == 10


@pytest.mark.parametrize("name", ["Length", "ExpressionEngine"])
def test_read_only_property(app: SimpleNamespace, name: str) -> None:
    """Protect read-only fields and the raw expression engine."""
    box = app.ActiveDocument.getObject("Box")
    box.PropertiesList.append("ExpressionEngine")
    box.getEditorMode = lambda key: ["ReadOnly"] if key == "Length" else []
    with pytest.raises(ValueError, match="Read-only"):
        _edit(app, {name: 25})
    app.setActiveTransaction.assert_not_called()


@pytest.mark.parametrize("path", ["Length", ".Length", "Length.x", "Length[1]"])
@pytest.mark.parametrize("value", [25, {"value": 25, "replace_expression": 1}])
def test_bound_property_needs_explicit_replacement(
    app: SimpleNamespace, path: str, value: Any
) -> None:
    """Protect whole-property and component bindings from implicit removal."""
    box = app.ActiveDocument.getObject("Box")
    box.ExpressionEngine = [(path, "Width")]
    with pytest.raises(ValueError, match="replace_expression"):
        _edit(app, {"Length": value})
    app.setActiveTransaction.assert_not_called()


def test_stored_value_after_recompute(app: SimpleNamespace) -> None:
    """Read the stored value, including changes made during recompute."""
    doc = app.ActiveDocument
    box = doc.getObject("Box")
    box.ExpressionEngine = [("LengthOther", "Width")]
    doc.recompute.side_effect = lambda: setattr(box, "Length", 23.75)
    assert _edit(app)["properties"] == {"Length": 23.75}
    assert box.ExpressionEngine == [("LengthOther", "Width")]
    app.closeActiveTransaction.assert_called_once_with(False, 17)


@pytest.mark.parametrize("failure", ["Invalid", "Error", "unreadable", "expression"])
def test_verification_before_commit(app: SimpleNamespace, failure: str) -> None:
    """Abort invalid target states, unexpected bindings and unsafe wire values."""
    doc = app.ActiveDocument
    box = doc.getObject("Box")

    def invalidate() -> None:
        if failure == "unreadable":
            box.Length = float("nan")
        elif failure == "expression":
            box.ExpressionEngine = [("Length", "Width")]
        else:
            box.State = [failure]

    def restore(abort: bool, _identifier: int) -> None:
        assert abort
        box.Length = 10
        box.ExpressionEngine = []
        app.active = None

    doc.recompute.side_effect = invalidate
    app.closeActiveTransaction.side_effect = restore
    with pytest.raises(ValueError, match="properties restored"):
        _edit(app)
    app.closeActiveTransaction.assert_called_once_with(True, 17)


def test_abort_without_restoration(app: SimpleNamespace) -> None:
    """A closed transaction alone cannot attest to a restored property."""
    app.ActiveDocument.recompute.side_effect = ValueError("failed")
    with pytest.raises(RuntimeError, match="Could not verify rollback"):
        _edit(app)
    app.closeActiveTransaction.assert_called_once_with(True, 17)


def test_empty_edit(app: SimpleNamespace) -> None:
    """An empty update reads back no properties and records no history."""
    assert _edit(app, {})["properties"] == {}
    app.setActiveTransaction.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("bridge_class", [XmlRpcBridge, SocketBridge, EmbeddedBridge])
async def test_bridge_edit_uses_common_program(bridge_class: type) -> None:
    """All bridge adapters preserve the read-back from a single execution."""
    bridge = bridge_class()
    bridge.execute_python = AsyncMock(
        return_value=ExecutionResult(
            success=True,
            result={
                "type_id": "Part::Box",
                "name": "Box",
                "label": "Box",
                "properties": {"Length": 25.0},
            },
            stdout="",
            stderr="",
            execution_time_ms=0,
        )
    )
    try:
        changes = {"Length": "2.5 cm"}
        result = await bridge.edit_object("Box", changes, "Doc")
        bridge.execute_python.assert_awaited_once_with(
            build_object_edit_code("Box", changes, "Doc")
        )
        assert result.properties == {"Length": 25.0}
    finally:
        await bridge.disconnect()


@pytest.mark.parametrize(
    "value",
    [
        {"position": [0, 0, 0]},
        {"position": [0, 0, 0], "rotation": [1, 2]},
        {"position": [True, 0, 0], "rotation": [1, 2, 3]},
    ],
)
def test_invalid_placement_preflight(
    app: SimpleNamespace, value: dict[str, Any]
) -> None:
    """Do not apply a preceding valid setter when placement data is incomplete."""
    box = app.ActiveDocument.getObject("Box")
    box.PropertiesList.append("Placement")
    box.getTypeIdOfProperty = lambda key: "App::Property" + key
    with pytest.raises(ValueError, match="Placement"):
        _edit(app, {"Length": 25, "Placement": value})
    app.setActiveTransaction.assert_not_called()
    assert box.Length == 10


def test_integer_set_readback(app: SimpleNamespace) -> None:
    """Snapshot integer sets and return deterministic arrays on both transports."""
    doc = app.ActiveDocument
    box = doc.getObject("Box")
    box.PropertiesList.append("Indices")
    box.Indices = {4, 7}
    box.getTypeIdOfProperty = lambda _: "App::PropertyIntegerSet"
    doc.recompute.side_effect = lambda: setattr(box, "Indices", set(box.Indices))
    assert _edit(app, {"Indices": [3, 1, 3]})["properties"] == {"Indices": [1, 3]}


@pytest.mark.parametrize(
    "literal",
    [{"replace_expression": "literal"}, {"replace_expression": "true", "value": "x"}],
)
def test_string_map_wrapper_keys(app: SimpleNamespace, literal: dict[str, str]) -> None:
    """A map containing wrapper keys is data unless explicitly wrapped."""
    box = app.ActiveDocument.getObject("Box")
    box.PropertiesList.append("Attributes")
    box.Attributes = {}
    box.getTypeIdOfProperty = lambda _: "App::PropertyMap"
    assert _edit(app, {"Attributes": literal})["properties"] == {"Attributes": literal}
    box.ExpressionEngine = [("Attributes", "Source.Attributes")]
    with pytest.raises(ValueError, match="expression-driven"):
        _edit(app, {"Attributes": literal})
    box.setExpression = Mock(side_effect=lambda *_: box.ExpressionEngine.clear())
    wrapper = {"replace_expression": True, "value": literal}
    assert _edit(app, {"Attributes": wrapper})["properties"] == {"Attributes": literal}
    box.setExpression.assert_called_once_with("Attributes", None)


@pytest.mark.parametrize("old", [float("nan"), float("inf"), "broken\x01text"])
def test_repair_unserializable_value(app: SimpleNamespace, old: object) -> None:
    """Wire validation applies to the result, not to the discarded old value."""
    app.ActiveDocument.getObject("Box").Length = old
    assert _edit(app, {"Length": 25})["properties"] == {"Length": 25}


@pytest.mark.parametrize("nested", [False, True])
def test_nan_rollback_comparison(app: SimpleNamespace, nested: bool) -> None:
    """A freshly retrieved NaN represents the same invalid value after abort."""
    doc = app.ActiveDocument
    box = doc.getObject("Box")

    def invalid_value() -> object:
        return [float("nan")] if nested else float("nan")

    def restore(abort: bool, _identifier: int) -> None:
        assert abort
        box.Length = invalid_value()
        app.active = None

    box.Length = invalid_value()
    doc.recompute.side_effect = ValueError("failed")
    app.closeActiveTransaction.side_effect = restore
    with pytest.raises(ValueError, match="properties restored"):
        _edit(app)
    app.closeActiveTransaction.assert_called_once_with(True, 17)
