"""FreeCAD Robust MCP resources for exposing FreeCAD state.

Resources expose read-only FreeCAD state and session guidance. The
freecad://capabilities catalog includes optional tools. Use tools/list
for the current registrations and docs/guide/resources.md for the URI
templates, response fields and prompt arguments.
"""

import json
from typing import Any

from freecad_mcp.bridge.console import ConsoleHistoryUnavailableError
from freecad_mcp.resources.discovery import RESOURCES, register_discovery
from freecad_mcp.tools.catalog import capability_groups, workflow_steps


def register_resources(
    mcp: Any, get_bridge: Any, *, profiles: frozenset[str] | None = None
) -> None:
    """Register FreeCAD resources with the Robust MCP Server.

    Args:
        mcp: The MCPServer instance.
        get_bridge: Async function to get the active bridge.
        profiles: Selected tool profiles for the discovery summary.
    """
    register_discovery(mcp, get_bridge, profiles=profiles)

    @mcp.resource("freecad://version")
    async def resource_version() -> str:
        """Get FreeCAD version and build information.

        Returns:
            JSON string containing:
                - version: FreeCAD version string
                - build_date: Build timestamp
                - python_version: Python interpreter version
                - gui_available: Whether GUI mode is active
        """
        bridge = await get_bridge()
        version_info = await bridge.get_freecad_version()
        return json.dumps(version_info, indent=2)

    @mcp.resource("freecad://status")
    async def resource_status() -> str:
        """Get current FreeCAD connection and runtime status.

        Returns:
            JSON string containing:
                - connected: Connection state
                - mode: Bridge mode (embedded, xmlrpc, socket)
                - freecad_version: Version string
                - gui_available: GUI availability, null for a legacy ping
                - health: Listener states, instance ID, queue depth, GUI tick age,
                  elapsed work and pending review. Null on older bridges.
                - last_ping_ms: Connection latency
                - error: Any error message
        """
        bridge = await get_bridge()
        status = await bridge.get_status()
        return json.dumps(
            {
                "connected": status.connected,
                "mode": status.mode,
                "freecad_version": status.freecad_version,
                "gui_available": status.gui_available,
                "last_ping_ms": status.last_ping_ms,
                "error": status.error,
                "health": status.health,
            },
            indent=2,
        )

    @mcp.resource("freecad://documents")
    async def resource_documents() -> str:
        """Get list of all open FreeCAD documents.

        Returns:
            JSON string containing list of documents, each with:
                - name: Internal document name
                - label: Display label
                - path: File path (null if unsaved)
                - object_count: Number of objects
                - is_modified: Has unsaved changes
                - active_object: Currently selected object
        """
        bridge = await get_bridge()
        docs = await bridge.get_documents()
        doc_list = [
            {
                "name": doc.name,
                "label": doc.label,
                "path": doc.path,
                "object_count": len(doc.objects),
                "is_modified": doc.is_modified,
                "active_object": doc.active_object,
            }
            for doc in docs
        ]
        return json.dumps(doc_list, indent=2)

    @mcp.resource("freecad://documents/{name}")
    async def resource_document(name: str) -> str:
        """Get detailed information about a specific document.

        Args:
            name: Document name to query.

        Returns:
            JSON string containing:
                - name: Internal document name
                - label: Display label
                - path: File path (null if unsaved)
                - objects: List of object names
                - is_modified: Has unsaved changes
                - active_object: Currently selected object
        """
        bridge = await get_bridge()
        docs = await bridge.get_documents()

        for doc in docs:
            if doc.name == name:
                return json.dumps(
                    {
                        "name": doc.name,
                        "label": doc.label,
                        "path": doc.path,
                        "objects": doc.objects,
                        "is_modified": doc.is_modified,
                        "active_object": doc.active_object,
                    },
                    indent=2,
                )

        return json.dumps({"error": f"Document '{name}' not found"}, indent=2)

    @mcp.resource("freecad://documents/{name}/objects")
    async def resource_document_objects(name: str) -> str:
        """Get list of objects in a specific document.

        Args:
            name: Document name to query.

        Returns:
            JSON string containing list of objects, each with:
                - name: Object name
                - label: Display label
                - type_id: FreeCAD type identifier
                - visibility: Whether object is visible
        """
        bridge = await get_bridge()
        objects = await bridge.get_objects(doc_name=name)
        obj_list = [
            {
                "name": obj.name,
                "label": obj.label,
                "type_id": obj.type_id,
                "visibility": obj.visibility,
            }
            for obj in objects
        ]
        return json.dumps(obj_list, indent=2)

    @mcp.resource("freecad://objects/{doc_name}/{obj_name}")
    async def resource_object(doc_name: str, obj_name: str) -> str:
        """Get detailed information about a specific object.

        Args:
            doc_name: Document containing the object.
            obj_name: Object name to query.

        Returns:
            JSON string containing:
                - name: Object name
                - label: Display label
                - type_id: FreeCAD type identifier
                - properties: Dictionary of property values
                - shape_info: Shape geometry (if applicable)
                - children: Dependent object names
                - parents: Parent object names
                - visibility: Display visibility
        """
        bridge = await get_bridge()
        obj = await bridge.get_object(obj_name, doc_name=doc_name)

        # Filter properties to only include serializable values
        safe_properties = _make_json_safe(obj.properties)

        return json.dumps(
            {
                "name": obj.name,
                "label": obj.label,
                "type_id": obj.type_id,
                "properties": safe_properties,
                "shape_info": obj.shape_info,
                "children": obj.children,
                "parents": obj.parents,
                "visibility": obj.visibility,
            },
            indent=2,
        )

    @mcp.resource("freecad://workbenches")
    async def resource_workbenches() -> str:
        """Get list of available FreeCAD workbenches.

        Returns:
            JSON string containing list of workbenches, each with:
                - name: Workbench internal name
                - label: Display label
                - is_active: Whether currently active
        """
        bridge = await get_bridge()
        workbenches = await bridge.get_workbenches()
        wb_list = [
            {
                "name": wb.name,
                "label": wb.label,
                "is_active": wb.is_active,
            }
            for wb in workbenches
        ]
        return json.dumps(wb_list, indent=2)

    @mcp.resource("freecad://workbenches/active")
    async def resource_active_workbench() -> str:
        """Get the currently active workbench.

        Returns:
            JSON string containing active workbench info or null.
        """
        bridge = await get_bridge()
        workbenches = await bridge.get_workbenches()
        for wb in workbenches:
            if wb.is_active:
                return json.dumps(
                    {
                        "name": wb.name,
                        "label": wb.label,
                    },
                    indent=2,
                )
        return json.dumps(None)

    @mcp.resource("freecad://macros")
    async def resource_macros() -> str:
        """Get list of available FreeCAD macros.

        Returns:
            JSON string containing list of macros, each with:
                - name: Macro name (without extension)
                - path: Full file path
                - description: Macro description
                - is_system: Whether it's a system macro
        """
        bridge = await get_bridge()
        macros = await bridge.get_macros()
        macro_list = [
            {
                "name": macro.name,
                "path": macro.path,
                "description": macro.description,
                "is_system": macro.is_system,
            }
            for macro in macros
        ]
        return json.dumps(macro_list, indent=2)

    @mcp.resource("freecad://console")
    async def resource_console() -> str:
        """Get recent FreeCAD console output.

        Returns:
            JSON string containing:
                - lines: List of console output lines
                - count: Number of lines
                - error: Description when console history is unavailable
        """
        bridge = await get_bridge()
        try:
            lines = await bridge.get_console_output(lines=100)
        except ConsoleHistoryUnavailableError as exc:
            return json.dumps({"error": str(exc)}, indent=2)
        return json.dumps(
            {
                "lines": lines,
                "count": len(lines),
            },
            indent=2,
        )

    @mcp.resource("freecad://active-document")
    async def resource_active_document() -> str:
        """Get the currently active document.

        Returns:
            JSON string containing active document info or null.
        """
        bridge = await get_bridge()
        doc = await bridge.get_active_document()
        if doc is None:
            return json.dumps(None)
        return json.dumps(
            {
                "name": doc.name,
                "label": doc.label,
                "path": doc.path,
                "objects": doc.objects,
                "is_modified": doc.is_modified,
                "active_object": doc.active_object,
            },
            indent=2,
        )

    @mcp.resource("freecad://best-practices")
    async def resource_best_practices() -> str:
        """Get FreeCAD best practices and AI guidance.

        This resource provides comprehensive guidance for AI assistants
        working with FreeCAD, covering API patterns, version compatibility,
        validation workflows, and common pitfalls.

        Use this resource at the start of a FreeCAD session to understand
        best practices for reliable CAD operations.

        Returns:
            JSON string containing best practices and guidance.

        Example:
            Read via MCP resource mechanism::

                # In an MCP client
                best_practices = await mcp.read_resource("freecad://best-practices")
                data = json.loads(best_practices)
                print(data["critical_patterns"])  # Shows validation_first, partdesign_workflow
        """
        best_practices = {
            "description": "FreeCAD Best Practices and AI Guidance",
            "purpose": "Reference for AI assistants working with FreeCAD MCP tools",
            "critical_patterns": {
                "validation_first": {
                    "description": "Always validate objects after creation or modification",
                    "pattern": """After any operation that creates or modifies geometry:
1. Call validate_object(object_name) to check shape validity
2. Check the 'valid' field and any errors in the response
3. If invalid, stop and inspect the operation and available undo steps
4. Check dimensions separately, even for a valid shape""",
                    "tools": ["validate_object", "validate_document", "safe_execute"],
                },
                "partdesign_workflow": {
                    "description": "Proper PartDesign workflow for parametric parts",
                    "pattern": """For parametric modeling (recommended for most parts):
1. Create a PartDesign::Body - this is the container for all features
2. Create sketches INSIDE the body using body.newObject() not doc.addObject()
3. Attach sketches to body origin planes, datum planes or planar tip faces
4. Use Pad/Pocket/Revolution to create features from sketches
5. Features must be inside a body - standalone features won't work

Example sequence:
- create_document()
- create_partdesign_body(name="Body")
- create_sketch(body_name="Body", plane="XY_Plane")
- add_sketch_rectangle(...)
- pad_sketch(sketch_name="...", length=10)""",
                    "tools": [
                        "create_partdesign_body",
                        "create_sketch",
                        "pad_sketch",
                        "pocket_sketch",
                    ],
                },
                "transaction_safety": {
                    "description": "Check the document's undo history before reverting changes",
                    "pattern": """Save a copy before risky edits. For document changes:
1. Check get_undo_redo_status() and confirm which operation would be undone.
2. Use undo() or redo() only for the intended transaction and validate again.
3. undo_if_invalid() can undo the latest operation for an existing error.
4. File writes and external effects cannot be reversed by a document undo.
5. Finish open transactions in all documents before edit_object(), pad_sketch(),
   pocket_sketch(), boolean_operation(), fuse_all(), common_all(), fillet_edges(),
   chamfer_edges(), sketch edits, Draft ShapeString operations, XML-RPC object
   creation or transactional CAM commands in FreeCADCmd.
6. Check returned properties. A failed write can clear target redo history.
7. Check committed before using a Pad or Pocket name. A missed Pocket returns
   a warning with committed=false after rollback. Its name and volume_after
   describe the discarded candidate. Check placement and cut direction.
8. Enable GUI undo recording. FreeCADCmd can record temporarily with empty
   history. If ownership or rollback is uncertain, inspect the document.
9. A failed operation may already have rolled back. Inspect before undoing.

Optional Python and macro tools require FREECAD_ALLOW_UNSAFE_CODE=true.
Code review requires a socket connection to the FreeCAD GUI by default.
safe_execute(code=..., validate_after=True, auto_undo_on_failure=True)
can attempt recovery. Check its result and inspect the document afterward.""",
                    "tools": [
                        "edit_object",
                        "pad_sketch",
                        "pocket_sketch",
                        "boolean_operation",
                        "fuse_all",
                        "common_all",
                        "fillet_edges",
                        "chamfer_edges",
                        "safe_execute",
                        "undo",
                        "redo",
                        "undo_if_invalid",
                        "get_undo_redo_status",
                    ],
                },
            },
            "version_compatibility": {
                "description": "FreeCAD API changes across versions",
                "critical_changes": {
                    "sketch_attachment": {
                        "versions_affected": "FreeCAD 1.0+ vs earlier",
                        "old_api": "sketch.Support = (plane_obj, [''])",
                        "new_api": "sketch.AttachmentSupport = [(plane_obj, '')]",
                        "safe_pattern": """Use hasattr to detect:
if hasattr(sketch, 'AttachmentSupport'):
    sketch.AttachmentSupport = [(plane_obj, '')]
else:
    sketch.Support = (plane_obj, [''])
sketch.MapMode = 'FlatFace'""",
                    },
                    "body_object_creation": {
                        "description": "Creating objects inside PartDesign bodies",
                        "correct": "sketch = body.newObject('Sketcher::SketchObject', 'Sketch')",
                        "incorrect": "sketch = doc.addObject('...'); body.addObject(sketch)",
                        "reason": "body.newObject() ensures proper parent-child relationships",
                    },
                },
            },
            "gui_vs_headless": {
                "description": "Understanding GUI mode limitations",
                "check_gui": "Use get_connection_status() and check 'gui_available' field",
                "gui_only_features": [
                    "get_screenshot() - capturing views",
                    "set_object_visibility() - show/hide objects",
                    "set_object_color() - color changes",
                    "set_display_mode() - wireframe/shaded",
                    "Camera controls (zoom, view angles)",
                ],
                "headless_safe_features": [
                    "Create and inspect in-memory documents",
                    "Build primitives and PartDesign features",
                    "Validation and inspection",
                ],
                "graceful_degradation": """GUI tools may fail or have no effect in a headless session.
Default local review of supported files and optional code needs the GUI
socket bridge. Check tool availability and review settings before use.""",
            },
            "common_pitfalls": {
                "standalone_features": {
                    "problem": "Creating PartDesign features outside a Body",
                    "symptom": "Features fail to compute or show errors",
                    "solution": "Always create a Body first, then features inside it",
                },
                "unconstrained_sketches": {
                    "problem": "Sketches with free degrees of freedom",
                    "symptom": "Geometry moves unexpectedly on recompute",
                    "solution": """Constrain the intended size and position. Recompute and check
get_sketch_info() for dof and state. A null dof means the count is unavailable.""",
                },
                "invalid_booleans": {
                    "problem": "Boolean operations on non-overlapping shapes",
                    "symptom": "Empty or invalid result shape",
                    "solution": """Verify shapes overlap before boolean:
1. Check bounding boxes overlap
2. Use validate_object() on result
3. Have fallback strategy if boolean fails""",
                },
                "shape_type_mismatch": {
                    "problem": "Operations require specific shape types",
                    "symptom": "Error about wrong shape type",
                    "examples": {
                        "fillet_edges": "Select edges on the current feature and check the result",
                        "export_stl": "Export a valid shape and verify mesh tolerance",
                        "boolean_operation": "For a through cut, verify that the cutter crosses the solid",
                    },
                },
                "document_state": {
                    "problem": "Operating on wrong or no active document",
                    "symptom": "Object not found or wrong object modified",
                    "solution": """Always:
1. Check get_active_document() returns expected document
2. Use explicit doc_name parameter when available
3. Create new document if starting fresh work""",
                },
            },
            "recommended_workflows": {
                "creating_parts": {
                    "steps": workflow_steps(
                        "1. {create_document}(name='...')",
                        "2. {create_partdesign_body}(name='Body')",
                        "3. {create_sketch}(body_name='Body', plane='XY_Plane')",
                        "4. Add geometry: {add_sketch_rectangle}/{add_sketch_circle}/{add_sketch_line}",
                        "5. {pad_sketch}(sketch_name='...', length=...)",
                        "6. Add features: fillets, chamfers, pockets",
                        "7. {validate_document}() to check health",
                        "8. Export: {export_step}/{export_stl}/{export_3mf}",
                    ),
                },
                "modifying_existing": {
                    "steps": workflow_steps(
                        "1. {open_document}(path='...')",
                        "2. {list_objects}() to see what exists",
                        "3. {inspect_object}(object_name='...') for details",
                        "4. Use {edit_object}() for property changes and recompute",
                        "5. Read back each requested property with {inspect_object}(), even after failure",
                        "6. Verify the values and {validate_document}() before saving",
                        "7. {save_document}()",
                    ),
                },
                "debugging_issues": {
                    "steps": workflow_steps(
                        "1. {get_console_output}(lines=50) for error messages",
                        "2. {validate_document}() to find invalid objects",
                        "3. {inspect_object}(object_name='...') for properties and dependencies",
                        "4. Check state and error_messages from {validate_object}(object_name='...')",
                        "5. Verify the latest undo step before reverting it",
                        "6. {recompute_document}() to refresh all objects",
                    ),
                },
                "safe_experimentation": {
                    "description": "When trying operations that might fail",
                    "steps": workflow_steps(
                        "1. {save_document}() with a new path to preserve the original",
                        "2. Record {get_undo_redo_status}() before making a change",
                        "3. Recompute and validate after the operation",
                        "4. Verify the affected transaction before any undo",
                    ),
                },
            },
            "error_recovery": {
                "invalid_geometry": {
                    "detection": "validate_object() returns valid=false",
                    "recovery": [
                        "1. Check what undo() would revert before using it",
                        "2. Try different parameters (smaller fillet radius, etc.)",
                        "3. Simplify the operation (fewer features at once)",
                        "4. Check source sketch is closed and valid",
                    ],
                },
                "recompute_failure": {
                    "detection": "Check recompute_document() success and diagnostics",
                    "recovery": [
                        "1. Separate new and changed failures from pre_existing ones",
                        "2. Inspect status_text and broken_references on the failing object",
                        "3. Repair the input and run recompute_document() again",
                        "4. Validate affected_dependents before export",
                    ],
                },
                "sketch_errors": {
                    "detection": "Sketch won't close or pad fails",
                    "common_causes": [
                        "Open contour (lines don't connect)",
                        "Self-intersection",
                        "Zero-length elements",
                        "Overlapping geometry",
                    ],
                    "recovery": "Recreate sketch with simpler geometry",
                },
            },
            "performance_tips": {
                "minimize_recomputes": "Group multiple changes, recompute once at end",
                "batch_operations": (
                    "Check stored edit_object properties after recompute. Preserve "
                    "driving expressions unless explicit replacement was requested."
                ),
                "use_validate_document": "Check all objects at once vs individual validate_object calls",
                "incremental_building": "Build complex models step-by-step, validating each step",
            },
        }
        return json.dumps(best_practices, indent=2)

    @mcp.resource("freecad://capabilities")
    async def resource_capabilities() -> str:
        """Get comprehensive list of all MCP capabilities.

        This static catalog includes optional tools. Query tools/list for the
        current session's registrations and full argument schemas.

        Returns:
            JSON string containing:
                - tools: Dict of tool categories with tool definitions
                - resources: List of available resource URIs
                - prompts: List of available prompt names
                - examples: Common usage patterns
        """
        capabilities = {
            "description": "FreeCAD Robust MCP Server catalog including optional tools. Use tools/list for enabled tools and complete argument schemas.",
            "tools": capability_groups(),
            "resources": [
                *({"uri": uri, "description": desc} for uri, desc in RESOURCES.items()),
                {
                    "uri": "freecad://capabilities",
                    "description": "Full catalog including optional tools",
                },
                {
                    "uri": "freecad://best-practices",
                    "description": "★ RECOMMENDED: Read first - AI guidance, best practices, version compatibility, common pitfalls",
                },
                {
                    "uri": "freecad://version",
                    "description": "FreeCAD version and build information",
                },
                {
                    "uri": "freecad://status",
                    "description": "Connection status, mode, GUI availability",
                },
                {
                    "uri": "freecad://documents",
                    "description": "List of all open documents",
                },
                {
                    "uri": "freecad://documents/{name}",
                    "description": "Details of a specific document",
                },
                {
                    "uri": "freecad://documents/{name}/objects",
                    "description": "Objects in a specific document",
                },
                {
                    "uri": "freecad://objects/{doc_name}/{obj_name}",
                    "description": "Detailed object info with properties",
                },
                {
                    "uri": "freecad://active-document",
                    "description": "Currently active document",
                },
                {
                    "uri": "freecad://workbenches",
                    "description": "Available FreeCAD workbenches",
                },
                {
                    "uri": "freecad://workbenches/active",
                    "description": "Currently active workbench",
                },
                {
                    "uri": "freecad://macros",
                    "description": "Available FreeCAD macros",
                },
                {
                    "uri": "freecad://console",
                    "description": "Recent console output (debugging)",
                },
            ],
            "prompts": [
                {
                    "name": "freecad_startup",
                    "description": "Request startup guidance and a session checklist",
                    "key_params": [],
                },
                {
                    "name": "freecad_guidance",
                    "description": "Task-specific AI guidance (general, partdesign, sketching, boolean, export, cam, debugging, validation)",
                    "key_params": ["task_type"],
                },
                {
                    "name": "design_part",
                    "description": "Guided workflow for designing parametric parts",
                    "key_params": ["description", "units"],
                },
                {
                    "name": "create_sketch_guide",
                    "description": "Guide for creating 2D sketches",
                    "key_params": ["shape_type", "plane"],
                },
                {
                    "name": "boolean_operations_guide",
                    "description": "Guide for boolean operations (fuse, cut, common)",
                },
                {
                    "name": "export_guide",
                    "description": "Guide for exporting models (STEP, STL, 3MF, OBJ, IGES)",
                    "key_params": ["target_format"],
                },
                {
                    "name": "import_guide",
                    "description": "Guide for importing files",
                    "key_params": ["source_format"],
                },
                {
                    "name": "analyze_shape",
                    "description": "Guide for shape analysis (volume, area, etc.)",
                },
                {
                    "name": "debug_model",
                    "description": "Troubleshooting guide for model issues",
                },
                {
                    "name": "macro_development",
                    "description": "Guide for developing FreeCAD macros",
                },
                {
                    "name": "python_api_reference",
                    "description": "Quick reference for FreeCAD Python API",
                },
                {
                    "name": "troubleshooting",
                    "description": "General troubleshooting for FreeCAD MCP",
                },
            ],
            "examples": {
                "debug_macro": {
                    "description": "Debug a macro by checking console output",
                    "steps": workflow_steps(
                        "Use {get_console_output}(lines=50) to see recent errors",
                        "Use {list_objects} and {inspect_object} to check document state",
                    ),
                },
                "create_simple_part": {
                    "description": "Create a basic parametric part",
                    "steps": workflow_steps(
                        "{create_document}(name='MyPart')",
                        "{create_partdesign_body}(name='Body')",
                        "{create_sketch}(body_name='Body', plane='XY_Plane')",
                        "{add_sketch_rectangle}(...)",
                        "{pad_sketch}(...)",
                    ),
                },
                "export_for_printing": {
                    "description": "Export model for 3D printing",
                    "steps": workflow_steps(
                        "{export_stl}(object_names=['Body'], file_path='...')",
                        "Or use {export_3mf} for a 3MF mesh",
                    ),
                },
            },
        }
        return json.dumps(capabilities, indent=2)


def _make_json_safe(obj: Any) -> Any:
    """Convert an object to be JSON serializable.

    Args:
        obj: Object to convert.

    Returns:
        JSON-safe representation of the object.
    """
    if obj is None:
        return None
    if isinstance(obj, str | int | float | bool):
        return obj
    if isinstance(obj, list | tuple):
        return [_make_json_safe(item) for item in obj]
    if isinstance(obj, dict):
        return {str(k): _make_json_safe(v) for k, v in obj.items()}
    # Convert other types to string representation
    return str(obj)
