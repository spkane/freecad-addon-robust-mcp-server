"""Exercise generated FreeCAD feature checks with inconsistent kernel results."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools._features import build_feature_code


def _object(name: str, volume: float) -> MagicMock:
    """Make a valid single solid until the test injects a fault."""
    obj = MagicMock(Name=name, Label=name, TypeId="Part::Feature", State=[])
    obj.Shape.isNull.return_value = False
    obj.Shape.isValid.return_value = True
    obj.Shape.isSame.return_value = False
    obj.Shape.Solids = [object()]
    obj.Shape.Volume = volume
    obj.Shape.Edges = [object()]
    return obj


@pytest.fixture
def model() -> SimpleNamespace:
    """Track whether the generated operation closes only its own transaction."""
    base, tool, output = (
        _object("Base", 100),
        _object("Tool", 40),
        _object("Result", 80),
    )
    objects = {"Base": base, "Tool": tool}
    doc = MagicMock(UndoMode=1, HasPendingTransaction=False, Transacting=False)
    doc.Objects = list(objects.values())
    doc.getObject.side_effect = objects.get
    doc.getBookedTransactionID.return_value = 0

    def add(*_: str) -> MagicMock:
        objects["Result"] = output
        return output

    def abort() -> None:
        objects.pop("Result", None)
        doc.getBookedTransactionID.return_value = 0

    doc.addObject.side_effect = add
    doc.openTransaction.side_effect = lambda _: setattr(
        doc.getBookedTransactionID, "return_value", 17
    )
    doc.abortTransaction.side_effect = abort
    doc.commitTransaction.side_effect = lambda: setattr(
        doc.getBookedTransactionID, "return_value", 0
    )
    app = MagicMock(ActiveDocument=doc)
    app.getActiveTransaction.return_value = None
    app.listDocuments.return_value = {"Doc": doc}
    return SimpleNamespace(doc=doc, app=app, base=base, tool=tool, output=output)


def _run(model: SimpleNamespace, operation: str = "cut") -> dict[str, Any]:
    """Execute the production program, including ownership and rollback checks."""
    edge = operation in {"fillet", "chamfer"}
    code = build_feature_code(
        operation,
        ["Base"] if edge else ["Base", "Tool"],
        "Result",
        None,
        size=1 if edge else None,
    )
    ns: dict[str, Any] = {"FreeCAD": model.app}
    exec(code, ns)  # noqa: S102
    return ns["_result_"]


@pytest.mark.parametrize(
    "operation,volume",
    [
        ("cut", 100),
        ("cut", 110),
        ("cut", 59),
        ("cut", float("inf")),
        ("common", 41),
        ("fuse", 141),
        ("fuse", 99),
        ("fillet", 0),
        ("chamfer", float("nan")),
    ],
)
def test_impossible_volumes_abort(
    model: SimpleNamespace, operation: str, volume: float
) -> None:
    """Null, unchanged or out-of-bounds solid volumes must not be committed."""
    model.output.Shape.Volume = volume
    with pytest.raises(ValueError):
        _run(model, operation)
    model.doc.abortTransaction.assert_called_once()
    model.doc.commitTransaction.assert_not_called()


@pytest.mark.parametrize(
    "fault",
    ["null", "invalid", "touched", "empty", "wire", "same", "recompute", "owner"],
)
def test_failed_feature(model: SimpleNamespace, fault: str) -> None:
    """Reject stale features and never close a transaction opened by a callback."""
    shape = model.output.Shape
    if fault == "null":
        shape.isNull.return_value = True
    elif fault == "invalid":
        shape.isValid.return_value = False
    elif fault == "touched":
        model.output.State = ["Touched"]
        model.output.getStatusString.return_value = "Pending"
    elif fault == "empty":
        shape.Vertexes = shape.Edges = shape.Faces = []
    elif fault == "wire":
        shape.Solids = []
    elif fault == "same":
        shape.isSame.return_value = True
    elif fault == "recompute":
        model.doc.recompute.side_effect = [True, False]
    else:

        def replace() -> bool:
            if model.doc.addObject.called:
                model.doc.getBookedTransactionID.return_value = 18
            return True

        model.doc.recompute.side_effect = replace
    with pytest.raises(RuntimeError if fault == "owner" else ValueError):
        _run(model, "fillet")
    model.doc.commitTransaction.assert_not_called()
    assert model.doc.abortTransaction.call_count == int(fault != "owner")


def test_small_cutter_on_large_base(model: SimpleNamespace) -> None:
    """Allow subtraction noise without accepting excess material removal."""
    model.base.Shape.Volume = 1e9
    model.tool.Shape.Volume = 10.1
    model.output.Shape.Volume = 1e9 - 10.1
    assert _run(model)["volume_removed"] == pytest.approx(10.1)
    model.output.Shape.Volume = 1e9 - 10.11
    with pytest.raises(ValueError, match="more material"):
        _run(model)
    model.doc.abortTransaction.assert_called_once()


def test_non_solid_intersection(model: SimpleNamespace) -> None:
    """An edge is nonempty geometry without a meaningful solid volume."""
    for obj in (model.base, model.tool, model.output):
        obj.Shape.Solids = []
    result = _run(model, "common")
    assert result["volume"] is None and result["solid_count"] == 0
    model.doc.commitTransaction.assert_called_once()


@pytest.mark.parametrize("size", [0, -1, float("nan"), float("inf")])
def test_bad_size(size: float) -> None:
    """Do not interpolate non-finite sizes into the generated program."""
    with pytest.raises(ToolFailure, match="finite positive"):
        build_feature_code("fillet", ["Box"], "Fillet", None, size=size)
