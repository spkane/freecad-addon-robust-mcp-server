"""MCP tool implementations for FreeCAD.

This package contains all MCP tool definitions for interacting with FreeCAD.
Tools are organized by category:

- execution: Python code execution tools
- cam: CAM workbench tools (jobs, tools, operations, dressups, G-code)
- documents: Document management tools
- objects: Object creation and manipulation tools
- partdesign: PartDesign workbench tools
- spreadsheet: Spreadsheet workbench tools for parametric design
- draft: Draft workbench tools (ShapeString for 3D text)
- export: Export functionality tools
- macros: Macro management tools
- view: View and screenshot tools
- validation: Object and document validation tools
"""

from collections.abc import Awaitable, Callable
from typing import Any

from freecad_mcp.tools.cam import register_cam_tools
from freecad_mcp.tools.catalog import catalog
from freecad_mcp.tools.documents import register_document_tools
from freecad_mcp.tools.draft import register_draft_tools
from freecad_mcp.tools.execution import register_execution_tools
from freecad_mcp.tools.export import register_export_tools
from freecad_mcp.tools.macros import register_macro_tools
from freecad_mcp.tools.objects import register_object_tools
from freecad_mcp.tools.operations import register_operation_tools
from freecad_mcp.tools.partdesign import register_partdesign_tools
from freecad_mcp.tools.spreadsheet import register_spreadsheet_tools
from freecad_mcp.tools.validation import register_validation_tools
from freecad_mcp.tools.view import register_view_tools

__all__ = [
    "register_all_tools",
    "register_cam_tools",
    "register_document_tools",
    "register_draft_tools",
    "register_execution_tools",
    "register_export_tools",
    "register_macro_tools",
    "register_object_tools",
    "register_partdesign_tools",
    "register_spreadsheet_tools",
    "register_validation_tools",
    "register_view_tools",
]


def register_all_tools(
    mcp: Any,
    get_bridge_func: Callable[[], Awaitable[Any]],
    *,
    allow_unsafe_code: bool = False,
    profiles: frozenset[str] | None = None,
) -> None:
    """Register all FreeCAD tools with the Robust MCP Server.

    Args:
        mcp: The MCPServer instance (Any to keep registration modules decoupled).
        get_bridge_func: Async function returning the active bridge connection.
        profiles: Select the union of these profiles, or all tools if unset.
        allow_unsafe_code: Whether to expose tools that execute arbitrary code.
    """
    if profiles is not None:
        supported = {
            name for spec in catalog(allow_unsafe_code=True) for name in spec.profiles
        }
        if not profiles or not profiles.issubset(supported):
            raise ValueError("Select one or more known tool profiles")

    register_execution_tools(mcp, get_bridge_func, allow_unsafe_code=allow_unsafe_code)
    register_operation_tools(mcp, get_bridge_func)
    register_document_tools(mcp, get_bridge_func)
    register_object_tools(mcp, get_bridge_func)
    register_partdesign_tools(mcp, get_bridge_func)
    register_spreadsheet_tools(mcp, get_bridge_func)
    register_draft_tools(mcp, get_bridge_func)
    register_export_tools(mcp, get_bridge_func)
    register_cam_tools(mcp, get_bridge_func)
    register_macro_tools(mcp, get_bridge_func, allow_unsafe_code=allow_unsafe_code)
    register_view_tools(mcp, get_bridge_func)
    register_validation_tools(mcp, get_bridge_func, allow_unsafe_code=allow_unsafe_code)

    # Narrow the actual SDK registry before serving requests. This preserves
    # the original typed wrappers and cannot add a tool withheld by policy.
    if profiles is not None:
        for spec in catalog(allow_unsafe_code=allow_unsafe_code):
            if profiles.isdisjoint(spec.profiles):
                mcp.remove_tool(spec.name)
