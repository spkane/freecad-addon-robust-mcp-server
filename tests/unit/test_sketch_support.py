"""Run the generated attachment program with post-creation FreeCAD failures."""

import sys
from typing import Any
from unittest.mock import MagicMock

import pytest

from freecad_mcp.tools._sketch import build_attachment_code


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "other",
        "sub",
        "mode",
        "origin",
        "normal",
        "invalid",
        "recompute",
        "owner",
        "ok",
        "legacy",
    ],
)
def test_attachment_verification(monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    """Only verified sketches commit. Never close a replacement transaction."""
    monkeypatch.setitem(sys.modules, "Part", MagicMock())
    app = MagicMock()
    doc = app.ActiveDocument
    app.listDocuments.return_value = {"Doc": doc}
    app.getActiveTransaction.return_value = None
    doc.HasPendingTransaction = doc.Transacting = False
    doc.UndoMode = 1
    doc.getBookedTransactionID.return_value = 0
    doc.openTransaction.side_effect = lambda _: setattr(
        doc.getBookedTransactionID, "return_value", 42
    )
    doc.commitTransaction.side_effect = doc.abortTransaction.side_effect = lambda: (
        setattr(doc.getBookedTransactionID, "return_value", 0)
    )
    body = doc.getObject.return_value
    body.TypeId = "PartDesign::Body"
    plane = MagicMock(
        TypeId="App::Plane",
        Role="XZ_Plane",
        Name="XZ_Plane001",
        Label="Front",
        State=[],
    )
    plane.getParentGeoFeatureGroup.return_value = body
    body.Origin.OriginFeatures = [plane]
    sketch = body.newObject.return_value
    sketch.getParentGeoFeatureGroup.return_value = body
    sketch.State = []
    if fault == "legacy":
        del sketch.AttachmentSupport
    pose = sketch.getGlobalPlacement.return_value
    pose.Base.distanceToPoint.return_value = float(fault == "origin")
    pose.Rotation.multVec.return_value.distanceToPoint.return_value = float(
        fault == "normal"
    )

    def recompute() -> bool:
        """Simulate loss of support or ownership during the second recompute."""
        if not body.newObject.called:
            return True
        if fault == "missing":
            sketch.AttachmentSupport = []
        elif fault == "other":
            sketch.AttachmentSupport = [(MagicMock(), ("",))]
        elif fault == "sub":
            sketch.AttachmentSupport = [(plane, ("Face1",))]
        elif fault == "mode":
            sketch.MapMode = "Deactivated"
        elif fault == "invalid":
            sketch.State = ["Invalid"]
            sketch.getStatusString.return_value = "Broken attachment"
        elif fault == "owner":
            doc.getBookedTransactionID.return_value = 43
        elif fault != "legacy":
            sketch.AttachmentSupport = [(plane, ("",))]
        return fault != "recompute"

    doc.recompute.side_effect = recompute
    namespace: dict[str, Any] = {"FreeCAD": app}
    code = build_attachment_code(None, "Body", "XZ_Plane", "Test")
    if fault in {"ok", "legacy"}:
        exec(code, namespace)  # noqa: S102
        assert namespace["_result_"]["attached_to"]["name"] == "XZ_Plane001"
        doc.commitTransaction.assert_called_once()
        doc.abortTransaction.assert_not_called()
    else:
        with pytest.raises(RuntimeError if fault == "owner" else ValueError):
            exec(code, namespace)  # noqa: S102
        doc.commitTransaction.assert_not_called()
        if fault == "owner":
            doc.abortTransaction.assert_not_called()
        else:
            doc.abortTransaction.assert_called_once()
    body.newObject.assert_called_once_with("Sketcher::SketchObject", "Test")
