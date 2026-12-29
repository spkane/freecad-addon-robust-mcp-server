"""Run the generated FreeCAD diagnostic program against small dependency graphs."""

import importlib
import json
import xmlrpc.client
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal
from unittest.mock import Mock

import pytest

from freecad_mcp.tools._diagnostics import build_diagnostics_code


def _object(doc: Any, name: str, type_id: str = "App::FeaturePython") -> Any:
    """Create a document object whose state can change during recompute."""
    obj = SimpleNamespace(
        Document=doc,
        Name=name,
        Label=name,
        TypeId=type_id,
        InList=[],
        State=[],
        PropertiesList=[],
        getStatusString=Mock(return_value="Valid"),
        touch=Mock(),
    )
    doc.Objects.append(obj)
    return obj


def _document(name: str = "Main") -> Any:
    """Create an empty document where recompute can legitimately return zero."""
    doc = SimpleNamespace(Name=name, Objects=[], recompute=Mock(return_value=0))
    doc.getObject = lambda key: next(o for o in doc.Objects if o.Name == key)
    return doc


def _run(
    doc: Any,
    mode: Literal["recompute", "force", "validate", "object"],
    name: str | None = None,
    external: tuple[Any, ...] = (),
) -> dict[str, Any]:
    """Execute the deployed program and check both wire representations."""
    app = SimpleNamespace(
        ActiveDocument=doc,
        getDependentObjects=lambda objects: [*objects, *external],
    )
    namespace: dict[str, Any] = {"FreeCAD": app}
    code = build_diagnostics_code(None, mode, name)
    exec(compile(code, "<diagnostics>", "exec"), namespace)  # noqa: S102
    result = namespace["_result_"]
    json.dumps(result, allow_nan=False)
    xmlrpc.client.loads(xmlrpc.client.dumps((result,), allow_none=True))
    return result


@pytest.mark.parametrize("mode", ["force", "recompute"])
def test_previous_changed_new_and_resolved(mode: Literal["force", "recompute"]) -> None:
    """Track document-qualified issues even if recompute also raises."""
    doc = _document()
    old = _object(_document("External"), "Same")
    new = _object(doc, "Same")
    changed = _object(doc, "Changed")
    fixed = _object(doc, "Fixed")
    for item in (old, changed, fixed):
        item.State = ["Invalid"]
        item.getStatusString.return_value = "Missing face"

    def fail() -> None:
        fixed.State = []
        changed.getStatusString.return_value = "Bad profile"
        new.State = ["Error", "Touched"]
        new.getStatusString.return_value = "Failed\x01solid"
        raise RuntimeError("solver stopped")

    doc.recompute.side_effect = fail
    result = _run(doc, mode, external=(old,))
    assert not result["success"] and "solver stopped" in result["error"]
    assert result["touch_count"] == (3 if mode == "force" else 0)
    assert new.touch.call_count == int(mode == "force")
    old.touch.assert_not_called()
    doc.recompute.assert_called_once_with()
    rows = result["diagnostics"]
    assert {(r["document"], r["name"]): r["change"] for r in rows} == {
        ("External", "Same"): "pre_existing",
        ("Main", "Same"): "new",
        ("Main", "Changed"): "changed",
    }
    assert rows[0]["status_text"] == "Failed\ufffdsolid"
    assert rows[0]["error_messages"] == ["Failed\ufffdsolid"]


def test_failure_flag_changes_ignore_touched() -> None:
    """Distinguish failure flags even if FreeCAD repeats the status text."""
    doc = _document()
    changed = _object(doc, "Changed")
    touched = _object(doc, "TouchedOnly")
    for obj in (changed, touched):
        obj.State = ["Invalid"]
        obj.getStatusString.return_value = "Missing face"

    def recompute() -> None:
        changed.State = ["Error"]
        touched.State.append("Touched")

    doc.recompute.side_effect = recompute
    rows = _run(doc, "recompute")["diagnostics"]
    assert [row["change"] for row in rows] == ["changed", "pre_existing"]


@pytest.mark.parametrize("mode", ["validate", "recompute"])
def test_document_dependent_budget(
    monkeypatch: pytest.MonkeyPatch, mode: Literal["validate", "recompute"]
) -> None:
    """Keep every failure in a long chain within the actual bridge budget."""
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[2] / "freecad" / "RobustMCPBridge"
    )
    server = importlib.import_module("freecad_mcp_bridge.server")
    doc = _document()
    for i in range(200):
        obj = _object(doc, f"Failed{i}")
        obj.State = ["Invalid"]
        obj.getStatusString.return_value = "Missing face"
        if i:
            doc.Objects[i - 1].InList = [obj]
    result = _run(doc, mode)
    server._validate_result(result)
    rows = result["diagnostics"]
    assert len(rows) == 200
    assert sum(len(r["affected_dependents"]) for r in rows) == 1024
    assert rows[-2]["dependents_truncated"] and not rows[-2]["affected_dependents"]
    assert not rows[-1]["dependents_truncated"]
    if mode == "validate":
        assert result["total_objects"] == len(result["objects_with_errors"]) == 200
        assert result["valid_objects"] == 0
    else:
        assert len(result["invalid_objects"]) == 200


def test_cycles_and_duplicate_paths() -> None:
    """List each reachable consumer once, including same-name external objects."""
    doc = _document()
    root = _object(doc, "Feature")
    child = _object(doc, "Child")
    other = _object(_document("External"), "Feature")
    root.InList = [child, child]
    child.InList = [other]
    other.InList = [root]
    root.State = ["Invalid"]
    result = _run(doc, "object", root.Name)
    assert result["affected_dependents"] == [
        {"document": "Main", "name": "Child"},
        {"document": "External", "name": "Feature"},
    ]
    assert result["change"] == "current"
    assert not result["dependents_truncated"]
    doc.recompute.assert_not_called()
    root.touch.assert_not_called()


def test_dependents_limit() -> None:
    """Make truncation explicit on large dependency graphs."""
    doc = _document()
    root = _object(doc, "Source")
    root.InList = [_object(doc, f"Child{i}") for i in range(129)]
    result = _run(doc, "object", root.Name)
    assert len(result["affected_dependents"]) == 128
    assert result["dependents_truncated"]


def test_subreferences_and_optional_links() -> None:
    """Check indexed geometry without treating whole-object links as missing."""
    doc = _document()
    obj = _object(doc, "Profile")
    target = _object(doc, "Source")
    target.getSubObject = Mock(
        side_effect=[SimpleNamespace(isNull=lambda: False), None, RuntimeError()]
    )
    obj.PropertiesList = ["Support", "Optional"]
    obj.getTypeIdOfProperty = lambda _: "App::PropertyLinkSubList"
    obj.Optional = None
    obj.Support = [(target, ["", "Face1", "Edge27"]), (target, "Vertex8")]
    result = _run(doc, "validate")
    assert not result["valid"]
    assert result["valid_objects"] == 1
    assert result["objects_with_errors"] == []
    refs = result["diagnostics"][0]["broken_references"]
    assert [r["subelement"] for r in refs] == ["Edge27", "Vertex8"]
    assert refs[0]["target"] == {"document": "Main", "name": "Source"}
    doc.recompute.assert_not_called()


def test_reference_sketch_and_missing_solid() -> None:
    """A null reference sketch is allowed, but state errors still take priority."""
    doc = _document()
    ref = _object(doc, "Ref", "Sketcher::SketchObject")
    pad = _object(doc, "Pad", "PartDesign::Pad")
    ref.Shape = pad.Shape = SimpleNamespace(isNull=lambda: True)
    ref.State = ["Touched"]
    result = _run(doc, "validate")
    assert result["invalid_objects"] == ["Pad"]
    assert result["objects_needing_recompute"] == ["Ref"]
    assert _run(doc, "object", "Ref")["valid"]
    ref.State = ["Invalid"]
    ref.getStatusString.side_effect = RuntimeError()
    assert _run(doc, "object", "Ref")["error_messages"] == ["FreeCAD reported an error"]


def test_external_failure_preserves_local_counts() -> None:
    """External dependencies affect overall health without inflating local counts."""
    doc = _document()
    _object(doc, "Box")
    upstream = _object(_document("Library"), "Box")
    upstream.State = ["Invalid"]
    result = _run(doc, "validate", external=(upstream,))
    assert not result["valid"]
    assert result["total_objects"] == result["valid_objects"] == 1
    assert not result["objects_with_errors"]
    assert result["diagnostics"][0]["document"] == "Library"


def test_zero_count_is_not_boolean_failure() -> None:
    """A healthy no-op recompute can return an integer zero."""
    doc = _document()
    assert _run(doc, "recompute")["success"]
    doc.recompute.return_value = False
    assert not _run(doc, "recompute")["success"]
