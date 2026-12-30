"""Inject failures into the export program using real filesystem operations."""

import importlib
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools.export import _export_code, _export_result

_BODY = b"body\nEND-ISO-10303-21;\n"
_TIP = b"tip\nEND-ISO-10303-21;\n"


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Run the generated FreeCAD program with a controllable shape writer."""
    monkeypatch.setitem(sys.modules, "Part", MagicMock())
    shape = MagicMock()
    shape.isNull.return_value = False
    shape.isValid.return_value = True
    shape.exportStep.side_effect = lambda path: Path(path).write_bytes(_BODY)
    child = MagicMock()
    child.isNull.return_value = False
    child.exportStep.side_effect = lambda path: Path(path).write_bytes(_TIP)
    tip = SimpleNamespace(
        Name="Tip",
        TypeId="PartDesign::Feature",
        Shape=child,
        State=[],
        OutListRecursive=[],
    )
    body = SimpleNamespace(
        Name="Body",
        TypeId="PartDesign::Body",
        Shape=shape,
        State=[],
        Group=[tip],
        OutListRecursive=[tip],
    )
    doc = MagicMock(Objects=[body, tip])
    doc.getObject.side_effect = {"Body": body, "Tip": tip}.get
    return SimpleNamespace(ActiveDocument=doc, GuiUp=False, shape=shape, child=child)


def _run(model: SimpleNamespace, target: Path, names: list[str] | None = None) -> dict:
    ns: dict[str, Any] = {"FreeCAD": model}
    exec(_export_code("step", str(target), names, None), ns)  # noqa: S102
    return _export_result(ns["_result_"], str(target))


@pytest.mark.parametrize(
    "fault", ["silent", "false", "partial", "deleted", "changed", "replace"]
)
def test_failed_publication(
    model: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """A stale file cannot prove success, and partial output must be removed."""
    target = tmp_path / "part.step"
    target.write_bytes(b"old")

    def write(path: str) -> bool | None:
        assert Path(path).parent.parent == tmp_path and path != str(target)
        assert target.read_bytes() == b"old"
        if fault == "silent":
            return None
        Path(path).write_bytes(b"partial" if fault == "partial" else _BODY)
        if fault == "partial":
            raise OSError("disk full")
        if fault == "deleted":
            Path(path).unlink()
        if fault == "changed":
            target.write_bytes(b"another writer")
        return fault != "false"

    if fault == "replace":
        monkeypatch.setattr(os, "replace", MagicMock(side_effect=PermissionError))
    model.shape.exportStep.side_effect = write
    with pytest.raises((ValueError, OSError)):
        _run(model, target)
    assert target.read_bytes() == (b"another writer" if fault == "changed" else b"old")
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("names", [None, ["Tip", "Body", "Body"], ["Tip"]])
def test_body_selection(
    model: SimpleNamespace, tmp_path: Path, names: list[str] | None
) -> None:
    """Prefer the selected Body but permit an explicit child by itself."""
    target = tmp_path / "part's.step"
    child_only = names == ["Tip"]
    expected = _TIP if child_only else _BODY
    result = _run(model, target, names)
    assert result == {
        "success": True,
        "object_count": 1,
        "size_bytes": len(expected),
        "path": str(target),
    }
    assert model.shape.exportStep.call_count == int(not child_only)
    assert model.child.exportStep.call_count == int(child_only)
    assert target.read_bytes() == expected


@pytest.mark.skipif(os.name == "nt", reason="Symlink creation requires privileges")
def test_symlink_target(model: SimpleNamespace, tmp_path: Path) -> None:
    """Replace reviewed bytes through a symlink and preserve the link."""
    target = tmp_path / "part.step"
    alias = tmp_path / "alias.step"
    alias.symlink_to(target)
    with pytest.raises(ValueError):
        _run(model, alias)
    target.write_bytes(b"old")
    assert _run(model, alias)["path"] == str(alias)
    assert alias.is_symlink() and target.read_bytes() == _BODY


@pytest.mark.parametrize(
    "fault", ["invalid", "null", "touched", "missing", "none", "recompute"]
)
def test_bad_selection(model: SimpleNamespace, tmp_path: Path, fault: str) -> None:
    """A bad selection must fail before any file is written."""
    doc = model.ActiveDocument
    names = ["Body"]
    if fault == "invalid":
        model.shape.isValid.return_value = False
    elif fault == "null":
        model.shape.isNull.return_value = True
    elif fault == "touched":
        doc.Objects[0].State = ["Touched"]
    elif fault == "missing":
        names.append("Unknown")
    elif fault == "none":
        names = []
    else:

        def fail_tip() -> int:
            doc.Objects[1].State = ["Invalid"]
            return 1

        doc.recompute.side_effect = fail_tip
    with pytest.raises(ValueError):
        _run(model, tmp_path / "part.step", names)
    model.shape.exportStep.assert_not_called()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("tolerance", [0, -1, float("nan"), float("inf")])
def test_bad_tolerance(tolerance: float) -> None:
    """Reject invalid mesh parameters before dispatch."""
    with pytest.raises(ToolFailure):
        _export_code("stl", "box.stl", None, None, tolerance)


def test_empty_mesh(
    model: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even a valid edge can produce a mesh with no triangles."""
    mesh_part = MagicMock()
    mesh_part.meshFromShape.return_value.CountFacets = 0
    monkeypatch.setitem(sys.modules, "MeshPart", mesh_part)
    monkeypatch.setitem(sys.modules, "Mesh", MagicMock())
    target = tmp_path / "edge.stl"
    target.write_bytes(b"old")
    code = _export_code("stl", str(target), None, None)
    with pytest.raises(ValueError, match="No mesh facets"):
        exec(code, {"FreeCAD": model})  # noqa: S102
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("size", [2**31 - 1, 2**31, 2**31 + 1])
def test_large_export_result(
    model: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    """Check both sides of the bridge integer boundary without a large file."""
    monkeypatch.syspath_prepend(
        Path(__file__).resolve().parents[2] / "freecad" / "RobustMCPBridge"
    )
    server = importlib.import_module("freecad_mcp_bridge.server")
    target = tmp_path / "large.step"
    original = os.lstat

    def inspect_file(path: str, **kwargs: Any) -> Any:
        info = original(path, **kwargs)
        if os.path.basename(path) == "output.step":
            return SimpleNamespace(st_mode=info.st_mode, st_size=size)
        return info

    ns: dict[str, Any] = {"FreeCAD": model}
    with monkeypatch.context() as patch:
        patch.setattr(os, "lstat", inspect_file)
        exec(_export_code("step", str(target), None, None), ns)  # noqa: S102
    server._validate_result(ns["_result_"])
    assert _export_result(ns["_result_"], str(target))["size_bytes"] == size
    assert target.read_bytes() == _BODY


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions")
@pytest.mark.parametrize("existing", [True, False])
def test_export_permissions(
    model: SimpleNamespace, tmp_path: Path, existing: bool
) -> None:
    """Preserve existing access or use the writer's normal creation mode."""
    target = tmp_path / "model.step"
    probe = tmp_path / "probe"
    probe.write_bytes(b"")
    if existing:
        target.write_bytes(b"prior")
        target.chmod(0o664)
    _run(model, target)
    expected = 0o664 if existing else stat.S_IMODE(probe.stat().st_mode)
    assert stat.S_IMODE(target.stat().st_mode) == expected


@pytest.mark.parametrize(
    ("fmt", "partial"),
    [
        ("stl", bytes(80) + (2).to_bytes(4, "little") + bytes(50)),
        ("stl", bytes(80) + (1).to_bytes(4, "little") + bytes(100)),
        ("obj", b"f 1 2 3\n"),
        ("obj", b"f 1 2 3\nf 2 3"),
        ("3mf", b"PK\x03\x04"),
        ("step", b"ISO-10303-21;\n"),
        ("iges", b"S      1"),
    ],
)
def test_silent_short_write(
    model: SimpleNamespace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fmt: str,
    partial: bytes,
) -> None:
    """A writer can return normally even when the last records are missing."""

    def write(path: str) -> None:
        Path(path).write_bytes(partial)

    mesh = MagicMock()
    mesh.Mesh.return_value.CountFacets = 2
    mesh.Mesh.return_value.write.side_effect = write
    monkeypatch.setitem(sys.modules, "Mesh", mesh)
    monkeypatch.setitem(sys.modules, "MeshPart", MagicMock())
    model.shape.exportStep.side_effect = write
    model.shape.exportIges.side_effect = write
    target = tmp_path / f"model.{fmt}"
    target.write_bytes(b"prior")
    code = _export_code(fmt, str(target), None, None)
    with pytest.raises(ValueError, match="Incomplete"):
        exec(code, {"FreeCAD": model})  # noqa: S102
    assert target.read_bytes() == b"prior"
    assert list(tmp_path.iterdir()) == [target]
