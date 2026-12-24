"""Document management tools for FreeCAD Robust MCP Server.

This module provides tools for managing FreeCAD documents:
creating, opening, saving, closing, and listing documents.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from freecad_mcp.bridge.file_review import (
    file_review_document,
    file_review_document_token,
    file_review_target,
    release_document_reservation,
)
from freecad_mcp.errors import ToolFailure, failure_reason
from freecad_mcp.tools._registration import file_tool


def _document_save_path(path: str) -> str:
    """Use a canonical suffix that FreeCAD will not change after review."""
    if path.endswith(".FCStd"):
        return path
    return path + ("FCStd" if path.endswith(".") else ".FCStd")


def register_document_tools(mcp: Any, get_bridge: Callable[[], Awaitable[Any]]) -> None:
    """Register document-related tools with the Robust MCP Server.

    Args:
        mcp: The MCPServer instance.
        get_bridge: Async function to get the active bridge.
    """

    @mcp.tool()
    async def list_documents() -> list[dict[str, Any]]:
        """List all open FreeCAD documents.

        Returns:
            List of dictionaries, each containing:
                - name: Internal document name
                - label: Display label
                - path: File path (None if not saved)
                - is_modified: Whether document has unsaved changes
                - object_count: Number of objects in document
                - active_object: Name of currently active object (None if none)
        """
        bridge = await get_bridge()
        docs = await bridge.get_documents()
        return [
            {
                "name": doc.name,
                "label": doc.label,
                "path": doc.path,
                "is_modified": doc.is_modified,
                "object_count": len(doc.objects),
                "active_object": doc.active_object,
            }
            for doc in docs
        ]

    @mcp.tool()
    async def get_active_document() -> dict[str, Any] | None:
        """Get the currently active FreeCAD document.

        Returns:
            Dictionary with document information, or None if no active document:
                - name: Internal document name
                - label: Display label
                - path: File path (None if not saved)
                - is_modified: Whether document has unsaved changes
                - objects: List of object names
                - active_object: Name of currently active object (None if none)
        """
        bridge = await get_bridge()
        doc = await bridge.get_active_document()
        if doc is None:
            return None
        return {
            "name": doc.name,
            "label": doc.label,
            "path": doc.path,
            "is_modified": doc.is_modified,
            "objects": doc.objects,
            "active_object": doc.active_object,
        }

    @mcp.tool()
    async def create_document(
        name: str = "Unnamed",
        label: str | None = None,
    ) -> dict[str, Any]:
        """Create a new FreeCAD document.

        Args:
            name: Internal document name (no spaces allowed, will be sanitized).
            label: Display label (can contain spaces). Defaults to name.

        Returns:
            Dictionary with created document information:
                - name: Internal document name
                - label: Display label
                - path: File path (None for new document)
        """
        bridge = await get_bridge()
        doc = await bridge.create_document(name, label)
        return {
            "name": doc.name,
            "label": doc.label,
            "path": doc.path,
        }

    @file_tool(mcp)
    async def open_document(path: str) -> dict[str, Any]:
        """Open an existing FreeCAD document from file.

        Args:
            path: Full path to the .FCStd file to open.

        Returns:
            Dictionary with opened document information:
                - name: Internal document name
                - label: Display label
                - path: File path
                - objects: List of object names

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If the file is not a valid FreeCAD document.
        """
        bridge = await get_bridge()
        try:
            doc = await bridge.open_document(path)
        except FileNotFoundError as exc:
            raise ToolFailure("File not found. Check the document path.") from exc
        return {
            "name": doc.name,
            "label": doc.label,
            "path": doc.path,
            "objects": doc.objects,
        }

    async def _save_document(  # noqa: PLR0912
        doc_name: str | None = None,
        path: str | None = None,
        *,
        close_after: bool = False,
    ) -> dict[str, Any]:
        """Save a FreeCAD document.

        Args:
            doc_name: Name of document to save. Uses active document if None.
            path: File path to save to. Uses existing path if None.
                  Required for new (unsaved) documents. A canonical `.FCStd`
                  suffix is appended when missing, without replacing a suffix.
            close_after: Close the same document after saving in one dispatch.

        Returns:
            Dictionary with save result:
                - success: Whether save was successful
                - path: Path where document was saved

        Raises:
            ValueError: If document not found or no path specified for new doc.
        """
        bridge = await get_bridge()
        from freecad_mcp.bridge.socket import SocketBridge
        from freecad_mcp.config import get_config

        reservation = None
        if (
            isinstance(bridge, SocketBridge)
            and not get_config().allow_unreviewed_file_operations
        ):
            lookup_token = file_review_target.set(None)
            try:
                selected = await bridge.capture_review_document(
                    doc_name, require_saved_path=not bool(path)
                )
            finally:
                file_review_target.reset(lookup_token)
            if selected is None:
                raise ToolFailure("No active document")
            doc_name = selected["name"]
            reservation = selected["token"]
            if not path:
                path = selected["path"]
                if not path:
                    raise ToolFailure("No saved path for the requested document")
        else:
            if path and doc_name is None:
                lookup_token = file_review_target.set(None)
                try:
                    active = await bridge.get_active_document()
                finally:
                    file_review_target.reset(lookup_token)
                if active is None:
                    raise ToolFailure("No active document")
                doc_name = active.name
            if not path:
                doc = (
                    await bridge.get_active_document()
                    if doc_name is None
                    else next(
                        (
                            item
                            for item in await bridge.get_documents()
                            if item.name == doc_name
                        ),
                        None,
                    )
                )
                if doc is None or not doc.path:
                    raise ToolFailure("No saved path for the requested document")
                doc_name, path = doc.name, doc.path
        path = _document_save_path(path)
        token = file_review_target.set((path, "write", "path"))
        document_token = file_review_document.set(doc_name)
        reservation_token = file_review_document_token.set(reservation)
        try:
            if close_after:
                code = f"""
doc = FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("Document not found")
if doc.Partial:
    # FreeCAD skips saving partial documents without raising an error.
    raise RuntimeError("Document is partially loaded; open it fully before saving")
save_path = globals().get("_robust_mcp_reviewed_file_path") or {path!r}
saved = doc.saveAs(save_path)
if saved is False:
    raise RuntimeError("Document save failed")
if FreeCAD.getDocument(doc.Name) is not doc:
    raise RuntimeError("Document was replaced during save; leaving it open")
FreeCAD.closeDocument(doc.Name)
_result_ = save_path
"""
                result = await bridge.execute_python(code)
                if not result.success:
                    raise ToolFailure(
                        failure_reason(result, "Failed to save and close document")
                    )
                saved_path = result.result
            else:
                saved_path = await bridge.save_document(doc_name, path)
        finally:
            file_review_document_token.reset(reservation_token)
            file_review_document.reset(document_token)
            file_review_target.reset(token)
            if reservation:
                await release_document_reservation(bridge, reservation)
        return {
            "success": True,
            "path": saved_path,
        }

    @file_tool(mcp)
    async def save_document(
        doc_name: str | None = None,
        path: str | None = None,
    ) -> dict[str, Any]:
        """Save a FreeCAD document.

        Args:
            doc_name: Name of document to save. Uses active document if None.
            path: File path to save to. Uses existing path if None.
                Required for new (unsaved) documents. A canonical `.FCStd`
                suffix is appended when missing, without replacing a suffix.

        Returns:
            Dictionary containing the success status and saved path.

        Raises:
            ValueError: If the document is not found or a new document has no path.
        """
        return await _save_document(doc_name, path)

    @mcp.tool()
    async def close_document(
        doc_name: str | None = None,
        save_changes: bool = False,
    ) -> dict[str, Any]:
        """Close a FreeCAD document.

        Args:
            doc_name: Name of document to close. Uses active document if None.
            save_changes: Whether to save changes before closing. Defaults to False.

        Returns:
            Dictionary with close result:
                - success: Whether close was successful
                - saved: Whether document was saved before closing
        """
        bridge = await get_bridge()

        saved = False
        if save_changes:
            if doc_name is None:
                active = await bridge.get_active_document()
                if active is None:
                    raise ToolFailure("No active document")
                doc_name = active.name
            await _save_document(doc_name, close_after=True)
            saved = True
        else:
            await bridge.close_document(doc_name)
        return {
            "success": True,
            "saved": saved,
        }

    @mcp.tool()
    async def recompute_document(doc_name: str | None = None) -> dict[str, Any]:
        """Recompute a FreeCAD document to update all dependent objects.

        Args:
            doc_name: Name of document to recompute. Uses active document if None.

        Returns:
            Dictionary with recompute result:
                - success: Whether recompute was successful
                - invalid_objects: Objects reporting a recompute error
        """
        bridge = await get_bridge()
        code = f"""
doc = FreeCAD.ActiveDocument if {doc_name!r} is None else FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("No document found")
doc.recompute()
invalid = []
for obj in FreeCAD.getDependentObjects(doc.Objects):
    state = list(obj.State)
    if 'Invalid' in state or 'Error' in state:
        invalid.append({{'document': obj.Document.Name, 'name': obj.Name, 'label': obj.Label, 'state': state}})
_result_ = {{'success': not invalid, 'invalid_objects': invalid}}
"""
        result = await bridge.execute_python(code)
        if result.success and isinstance(result.result, dict):
            return {
                **result.result,
                "error": (
                    "Document contains objects with recompute errors"
                    if not result.result.get("success")
                    else None
                ),
            }
        return {
            "success": False,
            "error": failure_reason(result, "Failed to verify recompute result"),
        }
