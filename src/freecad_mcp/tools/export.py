"""Export tools for FreeCAD Robust MCP Server.

This module provides tools for exporting FreeCAD documents and objects
to various file formats: STEP, STL, 3MF, OBJ, IGES, and FreeCAD native.
"""

import math
from collections.abc import Awaitable, Callable
from typing import Any

from freecad_mcp.bridge.file_review import file_review_new_document
from freecad_mcp.errors import ToolFailure, failure_reason
from freecad_mcp.tools._registration import file_tool

_EXPORT = r"""
import os
import stat
import tempfile
import Part

def _destination():
    # Resolve in FreeCAD, including symlinks before '..', as in file review.
    path = os.path.realpath(_path)
    parent = os.stat(os.path.dirname(path))
    requested_parent = os.path.dirname(_path) or "."
    if not os.path.isdir(requested_parent):
        raise ValueError("Export directory does not exist")
    try:
        info = os.stat(_path)
    except FileNotFoundError:
        if os.path.lexists(_path):
            raise ValueError("Dangling export target")
        identity = mode = None
    else:
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Export requires a regular file")
        if not info.st_mode & 0o222 or not os.access(_path, os.W_OK):
            raise PermissionError("Export destination is not writable")
        mode = info.st_mode & 0o777
        identity = (info.st_dev, info.st_ino, info.st_size,
                    info.st_mtime_ns, info.st_ctime_ns)
    return path, (parent.st_dev, parent.st_ino), identity, mode

def _select():
    if _names is None:
        selected = [o for o in doc.Objects if hasattr(o, "Shape")
                    and o.TypeId not in ("App::Line", "App::Plane", "App::Point")
                    and (not FreeCAD.GuiUp or (o.ViewObject and o.ViewObject.Visibility))]
    else:
        selected = []
        for name in dict.fromkeys(_names):
            obj = doc.getObject(name)
            if obj is None or not hasattr(obj, "Shape"):
                raise ValueError("No exportable shape for " + repr(name))
            selected.append(obj)
    children = {child.Name for body in selected if body.TypeId == "PartDesign::Body"
                for child in body.Group}
    objects = [o for o in selected if o.Name not in children]
    if not objects:
        raise ValueError("No exportable objects found")
    for obj in objects:
        # A Body can retain a valid cached shape after its Tip failed.
        for source in [obj, *obj.OutListRecursive]:
            if {"Invalid", "Error", "Touched"} & set(source.State):
                raise ValueError("Export recompute failed for " + source.Name)
        shape = obj.Shape
        if (shape.isNull() or not shape.isValid()
                or not (shape.Vertexes or shape.Edges or shape.Faces)):
            raise ValueError("Empty or invalid export geometry: " + obj.Name)
    return objects

def _write(objects, path):
    if _format in ("step", "iges"):
        shapes = [o.Shape for o in objects]
        shape = shapes[0] if len(shapes) == 1 else Part.makeCompound(shapes)
        if _format == "step":
            return shape.exportStep(path), None
        return shape.exportIges(path), None
    import Mesh
    import MeshPart
    combined = Mesh.Mesh()
    for obj in objects:
        mesh = MeshPart.meshFromShape(obj.Shape, LinearDeflection=_tolerance)
        if not mesh.CountFacets:
            raise ValueError("No mesh facets for " + obj.Name)
        combined.addMesh(mesh)
    return combined.write(path), combined.CountFacets

def _complete(path, size, facets):
    # Check the formats emitted by FreeCAD, including silent short writes.
    if _format == "3mf":
        import zipfile
        try:
            with zipfile.ZipFile(path) as archive:
                return (any(n.lower().endswith(".model") for n in archive.namelist())
                        and archive.testzip() is None)
        except zipfile.BadZipFile:
            return False
    with open(path, "rb") as stream:
        if _format == "stl":
            stream.seek(80)
            count = int.from_bytes(stream.read(4), "little")
            return count == facets and size == 84 + 50 * facets
        if _format == "obj":
            faces = sum(line.startswith(b"f ") for line in stream)
            stream.seek(-1, os.SEEK_END)
            return faces == facets and stream.read(1) == b"\n"
        # STEP ends with a sentinel. IGES ends with an 80-column T record.
        stream.seek(max(0, stream.seek(0, os.SEEK_END) - 256))
        tail = stream.read().rstrip()
        if _format == "step":
            return tail.endswith(b"END-ISO-10303-21;")
        last = tail.split(b"\n")[-1]
        return (len(last) == 80 and last[72:73] == b"T"
                and last[73:].strip().lstrip(b"0") == b"1")

if os.path.basename(_path) in ("", ".", ".."):
    raise ValueError("Expected a file name")
target = _destination()
destination, _, _, mode = target
if doc is None:
    raise ValueError("No document found")
doc.recompute()
objects = _select()
# A private directory lets the writer use normal creation permissions
# without exposing partial geometry or changing FreeCAD's process umask.
with tempfile.TemporaryDirectory(dir=os.path.dirname(destination), prefix=".mcp-",
                                 ignore_cleanup_errors=True) as scratch:
    staged = os.path.join(scratch, "output." + _format)
    status, facets = _write(objects, staged)
    if status is False:
        raise ValueError("Export writer reported failure")
    info = os.lstat(staged)
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        raise ValueError("No fresh export data")
    if not _complete(staged, info.st_size, facets):
        raise ValueError("Incomplete " + _format.upper() + " export")
    if mode is not None and os.name == "posix":
        os.chmod(staged, mode)
    if _destination() != target:
        raise ValueError("Export destination changed during export")
    os.replace(staged, destination)
# Both transports enforce the XML-RPC signed 32-bit integer limit.
_result_ = {"success": True, "object_count": len(objects), "size_bytes": str(info.st_size)}
"""


def _export_code(
    fmt: str,
    file_path: str,
    object_names: list[str] | None,
    doc_name: str | None,
    tolerance: float = 0.1,
) -> str:
    """Build one reviewed FreeCAD operation for selection, writing and publication."""
    if not file_path:
        raise ToolFailure("Expected an export path")
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ToolFailure("Mesh tolerance must be finite and positive")
    return (
        f"_format = {fmt!r}\n_path = {file_path!r}\n_names = {object_names!r}\n"
        f"_tolerance = {tolerance!r}\n"
        f"doc = FreeCAD.ActiveDocument if {doc_name!r} is None "
        f"else FreeCAD.getDocument({doc_name!r})\n" + _EXPORT
    )


def _export_result(payload: dict[str, Any], path: str) -> dict[str, Any]:
    """Restore the requested path and exact integer byte count on the MCP side."""
    return {**payload, "path": path, "size_bytes": int(payload["size_bytes"])}


def register_export_tools(mcp: Any, get_bridge: Callable[[], Awaitable[Any]]) -> None:
    """Register export-related tools with the Robust MCP Server.

    Args:
        mcp: The MCPServer instance (Any to keep registration modules decoupled).
        get_bridge: Async function returning the active bridge connection.
    """

    @file_tool(mcp, get_bridge=get_bridge)
    async def export_step(
        file_path: str,
        object_names: list[str] | None = None,
        doc_name: str | None = None,
    ) -> dict[str, Any]:
        """Export objects to STEP format.

        STEP (Standard for the Exchange of Product Data) is an ISO standard
        for CAD data exchange, widely supported by CAD software.

        Args:
            file_path: Path for the output .step file.
            object_names: List of object names to export. A selected Body includes its result once.
            doc_name: Document to export from. Uses active document if None.

        Returns:
            Dictionary with export result:
                - success: Whether export was successful
                - path: Path to exported file
                - object_count: Number of objects exported
                - size_bytes: Verified output size in bytes
        """
        bridge = await get_bridge()

        code = _export_code("step", file_path, object_names, doc_name)
        result = await bridge.execute_python(code)
        if result.success:
            return _export_result(result.result, file_path)
        raise ToolFailure(failure_reason(result, "STEP export failed"))

    @file_tool(mcp, get_bridge=get_bridge)
    async def export_stl(
        file_path: str,
        object_names: list[str] | None = None,
        doc_name: str | None = None,
        mesh_tolerance: float = 0.1,
    ) -> dict[str, Any]:
        """Export objects to STL format.

        STL (Stereolithography) is commonly used for 3D printing and
        rapid prototyping. It represents surfaces as triangular meshes.

        Args:
            file_path: Path for the output .stl file.
            object_names: List of object names to export. A selected Body includes its result once.
            doc_name: Document to export from. Uses active document if None.
            mesh_tolerance: Mesh approximation tolerance. Lower = finer mesh.

        Returns:
            Dictionary with export result:
                - success: Whether export was successful
                - path: Path to exported file
                - object_count: Number of objects exported
                - size_bytes: Verified output size in bytes
        """
        bridge = await get_bridge()

        code = _export_code("stl", file_path, object_names, doc_name, mesh_tolerance)
        result = await bridge.execute_python(code)
        if result.success:
            return _export_result(result.result, file_path)
        raise ToolFailure(failure_reason(result, "STL export failed"))

    @file_tool(mcp, get_bridge=get_bridge)
    async def export_3mf(
        file_path: str,
        object_names: list[str] | None = None,
        doc_name: str | None = None,
        mesh_tolerance: float = 0.1,
    ) -> dict[str, Any]:
        """Export objects to 3MF format.

        3MF (3D Manufacturing Format) is a modern 3D printing format that
        supports richer data than STL, including colors, materials, and
        print settings. It is increasingly preferred over STL for 3D printing.

        Args:
            file_path: Path for the output .3mf file.
            object_names: List of object names to export. A selected Body includes its result once.
            doc_name: Document to export from. Uses active document if None.
            mesh_tolerance: Mesh approximation tolerance. Lower = finer mesh.

        Returns:
            Dictionary with export result:
                - success: Whether export was successful
                - path: Path to exported file
                - object_count: Number of objects exported
                - size_bytes: Verified output size in bytes
        """
        bridge = await get_bridge()

        code = _export_code("3mf", file_path, object_names, doc_name, mesh_tolerance)
        result = await bridge.execute_python(code)
        if result.success:
            return _export_result(result.result, file_path)
        raise ToolFailure(failure_reason(result, "3MF export failed"))

    @file_tool(mcp, get_bridge=get_bridge)
    async def export_obj(
        file_path: str,
        object_names: list[str] | None = None,
        doc_name: str | None = None,
        mesh_tolerance: float = 0.1,
    ) -> dict[str, Any]:
        """Export objects to OBJ format.

        OBJ (Wavefront) is a common 3D model format supported by many
        3D graphics applications and game engines.

        Args:
            file_path: Path for the output .obj file.
            object_names: List of object names to export. A selected Body includes its result once.
            doc_name: Document to export from. Uses active document if None.
            mesh_tolerance: Mesh approximation tolerance. Lower = finer mesh.

        Returns:
            Dictionary with export result:
                - success: Whether export was successful
                - path: Path to exported file
                - object_count: Number of objects exported
                - size_bytes: Verified output size in bytes
        """
        bridge = await get_bridge()

        code = _export_code("obj", file_path, object_names, doc_name, mesh_tolerance)
        result = await bridge.execute_python(code)
        if result.success:
            return _export_result(result.result, file_path)
        raise ToolFailure(failure_reason(result, "OBJ export failed"))

    @file_tool(mcp, get_bridge=get_bridge)
    async def export_iges(
        file_path: str,
        object_names: list[str] | None = None,
        doc_name: str | None = None,
    ) -> dict[str, Any]:
        """Export objects to IGES format.

        IGES (Initial Graphics Exchange Specification) is an older but still
        widely supported CAD data exchange format.

        Args:
            file_path: Path for the output .iges file.
            object_names: List of object names to export. A selected Body includes its result once.
            doc_name: Document to export from. Uses active document if None.

        Returns:
            Dictionary with export result:
                - success: Whether export was successful
                - path: Path to exported file
                - object_count: Number of objects exported
                - size_bytes: Verified output size in bytes
        """
        bridge = await get_bridge()

        code = _export_code("iges", file_path, object_names, doc_name)
        result = await bridge.execute_python(code)
        if result.success:
            return _export_result(result.result, file_path)
        raise ToolFailure(failure_reason(result, "IGES export failed"))

    @file_tool(mcp, get_bridge=get_bridge, allow_new_document=True)
    async def import_step(
        file_path: str,
        doc_name: str | None = None,
    ) -> dict[str, Any]:
        """Import a STEP file into FreeCAD.

        Args:
            file_path: Path to the .step file to import.
            doc_name: Document to import into. Creates new if None.

        Returns:
            Dictionary with import result:
                - success: Whether import was successful
                - document: Name of document containing imported objects
                - objects: List of imported object names
        """
        bridge = await get_bridge()

        code = f"""
import Part
import os

if not os.path.exists({file_path!r}):
    raise FileNotFoundError("File not found: " + repr({file_path!r}))

doc = None if {file_review_new_document.get()!r} else (FreeCAD.getDocument({doc_name!r}) if {bool(doc_name)!r} else FreeCAD.ActiveDocument)
if doc is None:
    doc = FreeCAD.newDocument("Imported")

# Get object count before import
before_count = len(doc.Objects)

Part.insert({file_path!r}, doc.Name)
doc.recompute()

# Get new objects
new_objects = [obj.Name for obj in doc.Objects[before_count:]]

_result_ = {{
    "success": True,
    "document": doc.Name,
    "objects": new_objects,
}}
"""
        result = await bridge.execute_python(code)
        if result.success:
            return result.result
        raise ToolFailure(failure_reason(result, "STEP import failed"))

    @file_tool(mcp, get_bridge=get_bridge, allow_new_document=True)
    async def import_stl(
        file_path: str,
        doc_name: str | None = None,
    ) -> dict[str, Any]:
        """Import an STL file into FreeCAD.

        Args:
            file_path: Path to the .stl file to import.
            doc_name: Document to import into. Creates new if None.

        Returns:
            Dictionary with import result:
                - success: Whether import was successful
                - document: Name of document containing imported object
                - object: Name of imported mesh object
        """
        bridge = await get_bridge()

        code = f"""
import Mesh
import os

if not os.path.exists({file_path!r}):
    raise FileNotFoundError("File not found: " + repr({file_path!r}))

doc = None if {file_review_new_document.get()!r} else (FreeCAD.getDocument({doc_name!r}) if {bool(doc_name)!r} else FreeCAD.ActiveDocument)
if doc is None:
    doc = FreeCAD.newDocument("Imported")

Mesh.insert({file_path!r}, doc.Name)
doc.recompute()

# Get the last added object (the imported mesh)
mesh_obj = doc.Objects[-1]

_result_ = {{
    "success": True,
    "document": doc.Name,
    "object": mesh_obj.Name,
}}
"""
        result = await bridge.execute_python(code)
        if result.success:
            return result.result
        raise ToolFailure(failure_reason(result, "STL import failed"))
