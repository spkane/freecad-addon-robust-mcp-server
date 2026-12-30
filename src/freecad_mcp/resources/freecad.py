"""FreeCAD Robust MCP resources for exposing FreeCAD state.

Resources expose read-only FreeCAD state and session guidance. The
freecad://capabilities catalog includes optional tools. Use tools/list
for the current registrations and docs/guide/resources.md for the URI
templates, response fields and prompt arguments.
"""

import json
from typing import Any

from freecad_mcp.bridge.console import ConsoleHistoryUnavailableError


def register_resources(mcp: Any, get_bridge: Any) -> None:
    """Register FreeCAD resources with the Robust MCP Server.

    Args:
        mcp: The MCPServer instance.
        get_bridge: Async function to get the active bridge.
    """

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
                    "steps": [
                        "1. create_document(name='...')",
                        "2. create_partdesign_body(name='Body')",
                        "3. create_sketch(body_name='Body', plane='XY_Plane')",
                        "4. Add geometry: add_sketch_rectangle/circle/line",
                        "5. pad_sketch(sketch_name='...', length=...)",
                        "6. Add features: fillets, chamfers, pockets",
                        "7. validate_document() to check health",
                        "8. Export: export_step/stl/3mf",
                    ],
                },
                "modifying_existing": {
                    "steps": [
                        "1. open_document(path='...')",
                        "2. list_objects() to see what exists",
                        "3. inspect_object(object_name='...') for details",
                        "4. Use edit_object() for property changes and recompute",
                        "5. Read back each requested property with inspect_object(), even after failure",
                        "6. Verify the values and validate_document() before saving",
                        "7. save_document()",
                    ],
                },
                "debugging_issues": {
                    "steps": [
                        "1. get_console_output(lines=50) for error messages",
                        "2. validate_document() to find invalid objects",
                        "3. inspect_object(object_name='...') for properties and dependencies",
                        "4. Check state and error_messages from validate_object(object_name='...')",
                        "5. Verify the latest undo step before reverting it",
                        "6. recompute_document() to refresh all objects",
                    ],
                },
                "safe_experimentation": {
                    "description": "When trying operations that might fail",
                    "steps": [
                        "1. save_document() with a new path to preserve the original",
                        "2. Record get_undo_redo_status() before making a change",
                        "3. Recompute and validate after the operation",
                        "4. Verify the affected transaction before any undo",
                    ],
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
            "tools": {
                "execution": {
                    "description": "Execute Python code and access console",
                    "tools": [
                        {
                            "name": "execute_python",
                            "description": "Execute arbitrary Python code in FreeCAD's context. Use _result_ = value to return data.",
                            "key_params": ["code", "timeout_ms"],
                        },
                        {
                            "name": "get_console_output",
                            "description": "Get recent FreeCAD console output for debugging",
                            "key_params": ["lines"],
                        },
                        {
                            "name": "get_console_log",
                            "description": "Alternative console log access",
                            "key_params": ["lines"],
                        },
                        {
                            "name": "get_freecad_version",
                            "description": "Get FreeCAD version, build date, Python version",
                            "key_params": [],
                        },
                        {
                            "name": "prepare_operation",
                            "description": "Reserve a caller-bound ID before submitting a tool call.",
                            "key_params": [
                                "tool_name",
                                "queue_timeout_ms",
                                "wait_timeout_ms",
                                "retain_result",
                            ],
                        },
                        {
                            "name": "get_operation_status",
                            "description": "Poll the original ID after timeout or inspect recent outcomes.",
                            "key_params": ["operation_id"],
                        },
                        {
                            "name": "get_operation_result",
                            "description": "Read caller-bound JSON or live execution output after opting in with retain_result. Check truncated and complete.",
                            "key_params": ["operation_id", "stream", "offset", "limit"],
                        },
                        {
                            "name": "cancel_operation",
                            "description": "Withdraw queued work before it starts.",
                            "key_params": ["operation_id"],
                        },
                        {
                            "name": "get_connection_status",
                            "description": "Check MCP bridge connection status and latency",
                            "key_params": [],
                        },
                        {
                            "name": "get_mcp_server_environment",
                            "description": "Get Robust MCP Server environment info (instance_id, OS, hostname, FreeCAD connection)",
                            "key_params": [],
                        },
                    ],
                },
                "documents": {
                    "description": "Document management",
                    "tools": [
                        {
                            "name": "list_documents",
                            "description": "List all open FreeCAD documents",
                            "key_params": [],
                        },
                        {
                            "name": "get_active_document",
                            "description": "Get info about currently active document",
                            "key_params": [],
                        },
                        {
                            "name": "create_document",
                            "description": "Create a new FreeCAD document",
                            "key_params": ["name"],
                        },
                        {
                            "name": "open_document",
                            "description": "Open an existing .FCStd file",
                            "key_params": ["path"],
                        },
                        {
                            "name": "save_document",
                            "description": "Save document to disk",
                            "key_params": ["doc_name", "path"],
                        },
                        {
                            "name": "close_document",
                            "description": "Close a document",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "recompute_document",
                            "description": "Force recomputation of document features",
                            "key_params": ["doc_name"],
                        },
                    ],
                },
                "objects": {
                    "description": "Object creation and manipulation",
                    "tools": [
                        {
                            "name": "list_objects",
                            "description": "List all objects in a document",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "inspect_object",
                            "description": "Get detailed info about an object",
                            "key_params": ["object_name", "doc_name"],
                        },
                        {
                            "name": "create_object",
                            "description": "Create generic FreeCAD object by type",
                            "key_params": ["type_id", "name", "properties"],
                        },
                        {
                            "name": "create_box",
                            "description": "Create Part::Box primitive",
                            "key_params": ["length", "width", "height"],
                        },
                        {
                            "name": "create_cylinder",
                            "description": "Create Part::Cylinder primitive",
                            "key_params": ["radius", "height"],
                        },
                        {
                            "name": "create_sphere",
                            "description": "Create Part::Sphere primitive",
                            "key_params": ["radius"],
                        },
                        {
                            "name": "create_cone",
                            "description": "Create Part::Cone primitive",
                            "key_params": ["radius1", "radius2", "height"],
                        },
                        {
                            "name": "create_torus",
                            "description": "Create Part::Torus primitive",
                            "key_params": ["radius1", "radius2"],
                        },
                        {
                            "name": "create_wedge",
                            "description": "Create Part::Wedge primitive",
                            "key_params": [
                                "xmin",
                                "xmax",
                                "ymin",
                                "ymax",
                                "zmin",
                                "zmax",
                            ],
                        },
                        {
                            "name": "create_helix",
                            "description": "Create Part::Helix primitive",
                            "key_params": ["pitch", "height", "radius"],
                        },
                        {
                            "name": "create_line",
                            "description": "Create Part::Line (edge between two points)",
                            "key_params": ["point1", "point2"],
                        },
                        {
                            "name": "create_plane",
                            "description": "Create Part::Plane (rectangular face)",
                            "key_params": ["length", "width"],
                        },
                        {
                            "name": "create_ellipse",
                            "description": "Create Part ellipse (2D shape)",
                            "key_params": ["major_radius", "minor_radius"],
                        },
                        {
                            "name": "create_prism",
                            "description": "Create Part::Prism (extruded polygon)",
                            "key_params": [
                                "polygon_sides",
                                "circumradius",
                                "height",
                                "name",
                            ],
                        },
                        {
                            "name": "create_regular_polygon",
                            "description": "Create regular polygon face",
                            "key_params": ["polygon_sides", "circumradius", "name"],
                        },
                        {
                            "name": "boolean_operation",
                            "description": "Verified union, cut or intersection. Reject empty results and missed solid cuts. Check solid_count and volume",
                            "key_params": [
                                "operation",
                                "object1_name",
                                "object2_name",
                                "result_name",
                            ],
                        },
                        {
                            "name": "fuse_all",
                            "description": "Fuse multiple shapes and check solid_count and volume. Disjoint solids are allowed",
                            "key_params": ["object_names"],
                        },
                        {
                            "name": "common_all",
                            "description": "Intersect multiple shapes. Reject empty results and report solid_count and volume",
                            "key_params": ["object_names"],
                        },
                        {
                            "name": "shell_object",
                            "description": "Create hollow shell from solid",
                            "key_params": [
                                "object_name",
                                "thickness",
                                "faces_to_remove",
                                "result_name",
                            ],
                        },
                        {
                            "name": "offset_3d",
                            "description": "Offset object surface by distance",
                            "key_params": ["object_name", "offset"],
                        },
                        {
                            "name": "slice_shape",
                            "description": "Slice object with a plane",
                            "key_params": [
                                "object_name",
                                "plane_point",
                                "plane_normal",
                                "result_name",
                            ],
                        },
                        {
                            "name": "section_shape",
                            "description": "Get 2D section where plane intersects object",
                            "key_params": ["object_name", "plane"],
                        },
                        {
                            "name": "make_compound",
                            "description": "Group objects into a compound",
                            "key_params": ["object_names"],
                        },
                        {
                            "name": "explode_compound",
                            "description": "Split compound into individual objects",
                            "key_params": ["object_name"],
                        },
                        {
                            "name": "make_wire",
                            "description": "Create wire from edges/curves",
                            "key_params": ["points", "closed", "name"],
                        },
                        {
                            "name": "make_face",
                            "description": "Create face from wire",
                            "key_params": ["object_name", "result_name"],
                        },
                        {
                            "name": "extrude_shape",
                            "description": "Extrude shape along vector",
                            "key_params": ["object_name", "direction", "result_name"],
                        },
                        {
                            "name": "revolve_shape",
                            "description": "Revolve shape around axis",
                            "key_params": [
                                "object_name",
                                "axis_point",
                                "axis_direction",
                                "angle",
                                "result_name",
                            ],
                        },
                        {
                            "name": "part_loft",
                            "description": "Create Part loft between shapes",
                            "key_params": [
                                "profile_names",
                                "solid",
                                "ruled",
                                "closed",
                                "result_name",
                            ],
                        },
                        {
                            "name": "part_sweep",
                            "description": "Sweep profile along path",
                            "key_params": [
                                "profile_name",
                                "spine_name",
                                "solid",
                                "frenet",
                                "result_name",
                            ],
                        },
                        {
                            "name": "edit_object",
                            "description": "Modify object properties",
                            "key_params": ["object_name", "properties"],
                        },
                        {
                            "name": "delete_object",
                            "description": "Delete an object",
                            "key_params": ["object_name"],
                        },
                        {
                            "name": "set_placement",
                            "description": "Set object position and rotation",
                            "key_params": ["object_name", "position", "rotation"],
                        },
                        {
                            "name": "scale_object",
                            "description": "Scale an object by a factor",
                            "key_params": ["object_name", "scale", "result_name"],
                        },
                        {
                            "name": "rotate_object",
                            "description": "Rotate object around an axis",
                            "key_params": ["object_name", "axis", "angle"],
                        },
                        {
                            "name": "copy_object",
                            "description": "Create a copy of an object",
                            "key_params": ["object_name"],
                        },
                        {
                            "name": "mirror_object",
                            "description": "Mirror object across a plane",
                            "key_params": ["object_name", "plane"],
                        },
                    ],
                },
                "selection": {
                    "description": "Selection management",
                    "tools": [
                        {
                            "name": "get_selection",
                            "description": "Get currently selected objects",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "set_selection",
                            "description": "Select specific objects",
                            "key_params": ["object_names"],
                        },
                        {
                            "name": "clear_selection",
                            "description": "Clear current selection",
                            "key_params": [],
                        },
                    ],
                },
                "partdesign": {
                    "description": "Parametric modeling with PartDesign workbench",
                    "tools": [
                        {
                            "name": "create_partdesign_body",
                            "description": "Create a PartDesign::Body container",
                            "key_params": ["name"],
                        },
                        {
                            "name": "create_sketch",
                            "description": "Verify sketch support by body plane role, internal name or label unique across the document, or planar tip FaceN. Check attached_to, world origin and normal",
                            "key_params": ["body_name", "plane"],
                        },
                        {
                            "name": "add_sketch_rectangle",
                            "description": "Add rectangle to sketch",
                            "key_params": ["sketch_name", "x", "y", "width", "height"],
                        },
                        {
                            "name": "add_sketch_circle",
                            "description": "Add circle to sketch",
                            "key_params": [
                                "sketch_name",
                                "center_x",
                                "center_y",
                                "radius",
                            ],
                        },
                        {
                            "name": "add_sketch_line",
                            "description": "Add line to sketch",
                            "key_params": ["sketch_name", "x1", "y1", "x2", "y2"],
                        },
                        {
                            "name": "add_sketch_arc",
                            "description": "Add arc to sketch",
                            "key_params": [
                                "sketch_name",
                                "center_x",
                                "center_y",
                                "radius",
                                "start_angle",
                                "end_angle",
                            ],
                        },
                        {
                            "name": "add_sketch_point",
                            "description": "Add a reference point to a sketch",
                            "key_params": ["sketch_name", "x", "y"],
                        },
                        {
                            "name": "add_sketch_ellipse",
                            "description": "Add ellipse to sketch",
                            "key_params": [
                                "sketch_name",
                                "center_x",
                                "center_y",
                                "major_radius",
                                "minor_radius",
                            ],
                        },
                        {
                            "name": "add_sketch_arc_ellipse",
                            "description": "Add elliptical arc to sketch",
                            "key_params": [
                                "sketch_name",
                                "center_x",
                                "center_y",
                                "major_angle",
                                "major_radius",
                                "minor_radius",
                                "start_angle",
                                "end_angle",
                            ],
                        },
                        {
                            "name": "add_sketch_polygon",
                            "description": "Add regular polygon to sketch",
                            "key_params": [
                                "sketch_name",
                                "center_x",
                                "center_y",
                                "sides",
                                "radius",
                            ],
                        },
                        {
                            "name": "add_sketch_slot",
                            "description": "Add slot (rounded rectangle) to sketch",
                            "key_params": [
                                "sketch_name",
                                "center1_x",
                                "center1_y",
                                "center2_x",
                                "center2_y",
                                "radius",
                            ],
                        },
                        {
                            "name": "add_sketch_bspline",
                            "description": "Add B-spline curve to sketch",
                            "key_params": ["sketch_name", "points"],
                        },
                        {
                            "name": "pad_sketch",
                            "description": "Extrude sketch (additive)",
                            "key_params": ["sketch_name", "length", "symmetric"],
                        },
                        {
                            "name": "pocket_sketch",
                            "description": "Cut using sketch (subtractive)",
                            "key_params": ["sketch_name", "length", "symmetric"],
                        },
                        {
                            "name": "revolution_sketch",
                            "description": "Revolve sketch around axis",
                            "key_params": ["sketch_name", "axis", "angle", "symmetric"],
                        },
                        {
                            "name": "groove_sketch",
                            "description": "Cut by revolving sketch (subtractive revolve)",
                            "key_params": ["sketch_name", "axis", "angle", "symmetric"],
                        },
                        {
                            "name": "loft_sketches",
                            "description": "Create additive loft between sketches",
                            "key_params": ["sketch_names"],
                        },
                        {
                            "name": "subtractive_loft",
                            "description": "Create subtractive loft between sketches",
                            "key_params": ["sketch_names"],
                        },
                        {
                            "name": "sweep_sketch",
                            "description": "Additive sweep sketch along path",
                            "key_params": ["profile_sketch", "spine_sketch"],
                        },
                        {
                            "name": "subtractive_pipe",
                            "description": "Subtractive sweep sketch along path",
                            "key_params": ["profile_sketch", "spine_sketch"],
                        },
                        {
                            "name": "create_hole",
                            "description": "Create a Hole feature. Use sketch circles for FreeCAD 1.0.2.",
                            "key_params": ["sketch_name", "diameter", "depth"],
                        },
                        {
                            "name": "fillet_edges",
                            "description": "Fillet Part or current Body Tip edges. Verify solid_count and volume",
                            "key_params": ["object_name", "radius", "edges"],
                        },
                        {
                            "name": "chamfer_edges",
                            "description": "Chamfer Part or current Body Tip edges. Verify solid_count and volume",
                            "key_params": ["object_name", "size", "edges"],
                        },
                        {
                            "name": "draft_feature",
                            "description": "Add draft angle to faces",
                            "key_params": ["object_name", "angle", "faces"],
                        },
                        {
                            "name": "thickness_feature",
                            "description": "Shell solid to hollow with thickness",
                            "key_params": [
                                "object_name",
                                "thickness",
                                "faces_to_remove",
                            ],
                        },
                        {
                            "name": "create_datum_plane",
                            "description": "Offset a body plane by role, internal name or label unique across the document. Verify its world origin and normal",
                            "key_params": ["body_name", "offset", "base_plane", "name"],
                        },
                        {
                            "name": "create_datum_line",
                            "description": "Create reference line/axis",
                            "key_params": ["body_name"],
                        },
                        {
                            "name": "create_datum_point",
                            "description": "Create reference point",
                            "key_params": ["body_name"],
                        },
                    ],
                },
                "patterns": {
                    "description": "Pattern and transform features",
                    "tools": [
                        {
                            "name": "linear_pattern",
                            "description": "Create linear pattern",
                            "key_params": [
                                "feature_name",
                                "direction",
                                "occurrences",
                                "length",
                            ],
                        },
                        {
                            "name": "polar_pattern",
                            "description": "Create circular/polar pattern",
                            "key_params": [
                                "feature_name",
                                "axis",
                                "occurrences",
                                "angle",
                            ],
                        },
                        {
                            "name": "mirrored_feature",
                            "description": "Mirror feature across plane",
                            "key_params": ["feature_name", "plane"],
                        },
                    ],
                },
                "spreadsheet": {
                    "description": "Spreadsheet workbench for parametric design",
                    "tools": [
                        {
                            "name": "spreadsheet_create",
                            "description": "Create a new Spreadsheet object",
                            "key_params": ["name", "doc_name"],
                        },
                        {
                            "name": "spreadsheet_set_cell",
                            "description": "Write by address or alias and return the computed scalar or quantity (value and unit)",
                            "key_params": ["spreadsheet_name", "cell", "value"],
                        },
                        {
                            "name": "spreadsheet_get_cell",
                            "description": "Read by address or alias. Returns stored content, alias and computed scalar or quantity (value and unit)",
                            "key_params": ["spreadsheet_name", "cell"],
                        },
                        {
                            "name": "spreadsheet_set_alias",
                            "description": "Assign an alias to a cell address and verify both lookups",
                            "key_params": ["spreadsheet_name", "cell", "alias"],
                        },
                        {
                            "name": "spreadsheet_get_aliases",
                            "description": "Map aliases to used cell addresses. Lookup errors fail the call",
                            "key_params": ["spreadsheet_name"],
                        },
                        {
                            "name": "spreadsheet_clear_cell",
                            "description": "Clear content and alias by address or existing alias",
                            "key_params": ["spreadsheet_name", "cell"],
                        },
                        {
                            "name": "spreadsheet_bind_property",
                            "description": "Bind object property to spreadsheet cell",
                            "key_params": [
                                "spreadsheet_name",
                                "alias",
                                "target_object",
                                "target_property",
                            ],
                        },
                        {
                            "name": "spreadsheet_get_cell_range",
                            "description": "Read computed scalars and quantities (value and unit) by address. Blank cells return null",
                            "key_params": [
                                "spreadsheet_name",
                                "start_cell",
                                "end_cell",
                            ],
                        },
                        {
                            "name": "spreadsheet_import_csv",
                            "description": "Import CSV data into spreadsheet",
                            "key_params": ["spreadsheet_name", "file_path"],
                        },
                        {
                            "name": "spreadsheet_export_csv",
                            "description": "Export spreadsheet to CSV file",
                            "key_params": ["spreadsheet_name", "file_path"],
                        },
                    ],
                },
                "draft": {
                    "description": "Draft workbench - ShapeString for 3D text",
                    "tools": [
                        {
                            "name": "draft_shapestring",
                            "description": "Create 3D text geometry from string and font",
                            "key_params": ["text", "font_path", "size", "position"],
                        },
                        {
                            "name": "draft_list_fonts",
                            "description": "List available system fonts for ShapeString",
                            "key_params": [],
                        },
                        {
                            "name": "draft_shapestring_to_sketch",
                            "description": "Convert ShapeString to Sketch for PartDesign",
                            "key_params": ["shapestring_name", "body_name", "plane"],
                        },
                        {
                            "name": "draft_shapestring_to_face",
                            "description": "Convert ShapeString to Face for boolean ops",
                            "key_params": ["shapestring_name"],
                        },
                        {
                            "name": "draft_text_on_surface",
                            "description": "Emboss or engrave text on a surface",
                            "key_params": [
                                "text",
                                "target_face",
                                "target_object",
                                "depth",
                                "operation",
                            ],
                        },
                        {
                            "name": "draft_extrude_shapestring",
                            "description": "Extrude ShapeString to create 3D solid text",
                            "key_params": ["shapestring_name", "height", "direction"],
                        },
                    ],
                },
                "sketcher_constraints": {
                    "description": "Sketcher constraint tools for fully defining geometry",
                    "tools": [
                        {
                            "name": "add_sketch_constraint",
                            "description": "Add generic constraint (flexible API)",
                            "key_params": [
                                "sketch_name",
                                "constraint_type",
                                "geometry1",
                                "point1",
                                "geometry2",
                                "point2",
                                "value",
                            ],
                        },
                        {
                            "name": "constrain_horizontal",
                            "description": "Make line horizontal",
                            "key_params": ["sketch_name", "geometry_index"],
                        },
                        {
                            "name": "constrain_vertical",
                            "description": "Make line vertical",
                            "key_params": ["sketch_name", "geometry_index"],
                        },
                        {
                            "name": "constrain_coincident",
                            "description": "Make two points coincident",
                            "key_params": [
                                "sketch_name",
                                "geometry1",
                                "point1",
                                "geometry2",
                                "point2",
                            ],
                        },
                        {
                            "name": "constrain_parallel",
                            "description": "Make lines parallel",
                            "key_params": ["sketch_name", "geometry1", "geometry2"],
                        },
                        {
                            "name": "constrain_perpendicular",
                            "description": "Make lines perpendicular",
                            "key_params": ["sketch_name", "geometry1", "geometry2"],
                        },
                        {
                            "name": "constrain_tangent",
                            "description": "Make curves tangent",
                            "key_params": ["sketch_name", "geometry1", "geometry2"],
                        },
                        {
                            "name": "constrain_equal",
                            "description": "Make lengths/radii equal",
                            "key_params": ["sketch_name", "geometry1", "geometry2"],
                        },
                        {
                            "name": "constrain_distance",
                            "description": "Set distance between elements",
                            "key_params": [
                                "sketch_name",
                                "geometry1",
                                "distance",
                                "point1",
                                "geometry2",
                                "point2",
                            ],
                        },
                        {
                            "name": "constrain_distance_x",
                            "description": "Set horizontal distance",
                            "key_params": [
                                "sketch_name",
                                "geometry",
                                "point",
                                "distance",
                            ],
                        },
                        {
                            "name": "constrain_distance_y",
                            "description": "Set vertical distance",
                            "key_params": [
                                "sketch_name",
                                "geometry",
                                "point",
                                "distance",
                            ],
                        },
                        {
                            "name": "constrain_radius",
                            "description": "Set circle/arc radius",
                            "key_params": ["sketch_name", "geometry_index", "radius"],
                        },
                        {
                            "name": "constrain_angle",
                            "description": "Set angle between lines",
                            "key_params": [
                                "sketch_name",
                                "geometry1",
                                "angle",
                                "geometry2",
                            ],
                        },
                        {
                            "name": "constrain_fix",
                            "description": "Fix point at location",
                            "key_params": [
                                "sketch_name",
                                "geometry_index",
                                "point_index",
                            ],
                        },
                        {
                            "name": "add_external_geometry",
                            "description": "Reference external geometry in sketch",
                            "key_params": ["sketch_name", "object_name", "element"],
                        },
                        {
                            "name": "delete_sketch_geometry",
                            "description": "Delete geometry from sketch",
                            "key_params": ["sketch_name", "geometry_index"],
                        },
                        {
                            "name": "delete_sketch_constraint",
                            "description": "Delete constraint from sketch",
                            "key_params": ["sketch_name", "constraint_index"],
                        },
                        {
                            "name": "get_sketch_info",
                            "description": "Get sketch geometry and constraint info",
                            "key_params": ["sketch_name"],
                        },
                        {
                            "name": "toggle_construction",
                            "description": "Toggle geometry construction mode",
                            "key_params": ["sketch_name", "geometry_index"],
                        },
                    ],
                },
                "view": {
                    "description": "View and GUI control (some require GUI mode)",
                    "tools": [
                        {
                            "name": "get_screenshot",
                            "description": (
                                "Capture a 3D view screenshot (GUI only); "
                                "successful responses contain base64-encoded PNG in data"
                            ),
                            "key_params": ["view_angle", "width", "height", "doc_name"],
                        },
                        {
                            "name": "get_screenshot_image",
                            "description": "Inspect the 3D view as an MCP image (GUI only)",
                            "key_params": ["view_angle", "width", "height", "doc_name"],
                        },
                        {
                            "name": "set_view_angle",
                            "description": "Set camera to standard views",
                            "key_params": ["view_angle"],
                        },
                        {
                            "name": "fit_all",
                            "description": "Zoom to fit all objects",
                            "key_params": [],
                        },
                        {
                            "name": "zoom_in",
                            "description": "Zoom in",
                            "key_params": ["factor"],
                        },
                        {
                            "name": "zoom_out",
                            "description": "Zoom out",
                            "key_params": ["factor"],
                        },
                        {
                            "name": "set_camera_position",
                            "description": "Set exact camera position and orientation",
                            "key_params": ["position", "look_at"],
                        },
                        {
                            "name": "set_object_visibility",
                            "description": "Show/hide objects (GUI only)",
                            "key_params": ["object_name", "visible"],
                        },
                        {
                            "name": "set_display_mode",
                            "description": "Set display mode (wireframe, shaded)",
                            "key_params": ["object_name", "mode"],
                        },
                        {
                            "name": "set_object_color",
                            "description": "Change object color (GUI only)",
                            "key_params": ["object_name", "color"],
                        },
                        {
                            "name": "list_workbenches",
                            "description": "List available workbenches",
                            "key_params": [],
                        },
                        {
                            "name": "activate_workbench",
                            "description": "Switch workbench",
                            "key_params": ["workbench_name"],
                        },
                        {
                            "name": "recompute",
                            "description": "Recompute document",
                            "key_params": ["doc_name"],
                        },
                    ],
                },
                "undo_redo": {
                    "description": "Undo/redo operations",
                    "tools": [
                        {
                            "name": "undo",
                            "description": "Undo last operation",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "redo",
                            "description": "Redo undone operation",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "get_undo_redo_status",
                            "description": "Get available undo/redo operations",
                            "key_params": ["doc_name"],
                        },
                    ],
                },
                "cam": {
                    "description": "CAM workbench: jobs, tools, operations, dressups, G-code",
                    "tools": [
                        {
                            "name": "cam_get_capabilities",
                            "description": "List CAM operation/dressup types, post processors, templates, known FreeCAD issues",
                            "key_params": [],
                        },
                        {
                            "name": "cam_list_tool_library",
                            "description": "List tool libraries, tool bits and tool shapes",
                            "key_params": ["library"],
                        },
                        {
                            "name": "cam_analyze_model",
                            "description": "List model faces and drillable holes to choose Base features",
                            "key_params": ["object_name", "face_types"],
                        },
                        {
                            "name": "cam_create_job",
                            "description": "Create a CAM job (no dialog), optional template, model offset, stock",
                            "key_params": [
                                "model_objects",
                                "template",
                                "model_offset",
                                "stock",
                            ],
                        },
                        {
                            "name": "cam_set_stock",
                            "description": "Replace job stock (from_base margins, box, cylinder) and/or set its material",
                            "key_params": [
                                "kind",
                                "extent_neg",
                                "extent_pos",
                                "size",
                                "material",
                            ],
                        },
                        {
                            "name": "cam_add_tool_controller",
                            "description": "Add tool bit (library, file or shape); speeds and feeds from its preset for the stock material, or given",
                            "key_params": [
                                "tool",
                                "tool_number",
                                "spindle_speed",
                                "horiz_feed",
                                "vert_feed",
                                "feeds_speeds",
                                "op_type",
                            ],
                        },
                        {
                            "name": "cam_feeds_speeds",
                            "description": "Compare tool controllers with FreeCAD's feeds & speeds presets; optionally apply",
                            "key_params": [
                                "tool_controllers",
                                "mode",
                                "op_type",
                                "apply",
                            ],
                        },
                        {
                            "name": "cam_remove_tool_controller",
                            "description": "Remove an unused tool controller",
                            "key_params": ["tool_controller"],
                        },
                        {
                            "name": "cam_add_operation",
                            "description": "Add any CAM operation (Profile, Pocket, Adaptive, Drilling, Helix, ...)",
                            "key_params": [
                                "op_type",
                                "tool_controller",
                                "base",
                                "properties",
                            ],
                        },
                        {
                            "name": "cam_add_dressup",
                            "description": "Add a dressup (Tags, Boundary, Dogbone, LeadInOut, RampEntry, ...)",
                            "key_params": [
                                "dressup_type",
                                "base_operation",
                                "properties",
                                "tag_count",
                            ],
                        },
                        {
                            "name": "cam_describe_type",
                            "description": "List every option of an operation/dressup type with defaults",
                            "key_params": ["type_name", "kind"],
                        },
                        {
                            "name": "cam_get_properties",
                            "description": "Read all properties of a CAM object with metadata",
                            "key_params": ["object_name", "groups"],
                        },
                        {
                            "name": "cam_set_properties",
                            "description": "Set validated properties/expressions on a CAM object",
                            "key_params": ["object_name", "values", "expressions"],
                        },
                        {
                            "name": "cam_set_operation_order",
                            "description": "Reorder job operations (G-code order)",
                            "key_params": ["order"],
                        },
                        {
                            "name": "cam_inspect_job",
                            "description": "Describe job: stock, tools, operations with path checks",
                            "key_params": ["job_name"],
                        },
                        {
                            "name": "cam_inspect_path",
                            "description": "Toolpath summary and warnings of one operation",
                            "key_params": ["object_name", "gcode_lines"],
                        },
                        {
                            "name": "cam_post_process",
                            "description": "Post-process to G-code without dialogs, write file",
                            "key_params": [
                                "post_processor",
                                "output_file",
                                "use_job_output",
                            ],
                        },
                        {
                            "name": "cam_export_job_template",
                            "description": "Save job settings as FreeCAD job_*.json template",
                            "key_params": ["file_path"],
                        },
                        {
                            "name": "cam_check_job",
                            "description": "FreeCAD job check (Sanity): findings, HTML report",
                            "key_params": ["job_name", "report_file"],
                        },
                        {
                            "name": "cam_simulate",
                            "description": "Voxel material removal simulation, gouge check",
                            "key_params": ["operations", "resolution", "show_result"],
                        },
                        {
                            "name": "cam_place_model",
                            "description": "Turn/move the part in a job (second setup)",
                            "key_params": ["rotate", "face_up", "origin"],
                        },
                        {
                            "name": "cam_import_tool_library",
                            "description": "Import .fctl or Camotics .json tool library",
                            "key_params": ["file_path", "library_id"],
                        },
                        {
                            "name": "cam_export_tool_library",
                            "description": "Export tool library as .fctl, .json or .tbl",
                            "key_params": ["library", "file_path"],
                        },
                    ],
                },
                "export_import": {
                    "description": "File export and import",
                    "tools": [
                        {
                            "name": "export_step",
                            "description": "Verify STEP geometry and nonempty output before replacement. Return object_count and size_bytes.",
                            "key_params": ["object_names", "file_path"],
                        },
                        {
                            "name": "export_stl",
                            "description": "Verify STL geometry and nonempty output before replacement. Return object_count and size_bytes.",
                            "key_params": ["object_names", "file_path"],
                        },
                        {
                            "name": "export_3mf",
                            "description": "Verify 3MF geometry and nonempty output before replacement. Return object_count and size_bytes.",
                            "key_params": ["object_names", "file_path"],
                        },
                        {
                            "name": "export_obj",
                            "description": "Verify OBJ geometry and nonempty output before replacement. Return object_count and size_bytes.",
                            "key_params": ["object_names", "file_path"],
                        },
                        {
                            "name": "export_iges",
                            "description": "Verify IGES geometry and nonempty output before replacement. Return object_count and size_bytes.",
                            "key_params": ["object_names", "file_path"],
                        },
                        {
                            "name": "import_step",
                            "description": "Import STEP file",
                            "key_params": ["file_path"],
                        },
                        {
                            "name": "import_stl",
                            "description": "Import STL file",
                            "key_params": ["file_path"],
                        },
                    ],
                },
                "macros": {
                    "description": "Macro management",
                    "tools": [
                        {
                            "name": "list_macros",
                            "description": "List available macros",
                            "key_params": [],
                        },
                        {
                            "name": "run_macro",
                            "description": "Execute a macro",
                            "key_params": ["macro_name"],
                        },
                        {
                            "name": "create_macro",
                            "description": "Create new macro",
                            "key_params": ["name", "code", "description"],
                        },
                        {
                            "name": "read_macro",
                            "description": "Read macro source code",
                            "key_params": ["macro_name"],
                        },
                        {
                            "name": "delete_macro",
                            "description": "Delete a macro",
                            "key_params": ["macro_name"],
                        },
                        {
                            "name": "create_macro_from_template",
                            "description": "Create macro from predefined template",
                            "key_params": ["name", "template", "description"],
                        },
                    ],
                },
                "parts_library": {
                    "description": "Parts library access",
                    "tools": [
                        {
                            "name": "list_parts_library",
                            "description": "List parts in library",
                            "key_params": [],
                        },
                        {
                            "name": "insert_part_from_library",
                            "description": "Insert part from library",
                            "key_params": ["part_path"],
                        },
                    ],
                },
                "validation": {
                    "description": "Object and document validation for error detection",
                    "tools": [
                        {
                            "name": "validate_object",
                            "description": "Check object health (shape validity, errors, state)",
                            "key_params": ["object_name", "doc_name"],
                        },
                        {
                            "name": "validate_document",
                            "description": "Check health of all objects in document",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "undo_if_invalid",
                            "description": "Check the document and attempt an undo if invalid",
                            "key_params": ["doc_name"],
                        },
                        {
                            "name": "safe_execute",
                            "description": "Run optional reviewed Python with validation and an undo attempt on failure",
                            "key_params": ["code", "doc_name"],
                        },
                    ],
                },
            },
            "resources": [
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
                    "steps": [
                        "Use get_console_output(lines=50) to see recent errors",
                        "Use list_objects and inspect_object to check document state",
                    ],
                },
                "create_simple_part": {
                    "description": "Create a basic parametric part",
                    "steps": [
                        "create_document(name='MyPart')",
                        "create_partdesign_body(name='Body')",
                        "create_sketch(body_name='Body', plane='XY_Plane')",
                        "add_sketch_rectangle(...)",
                        "pad_sketch(...)",
                    ],
                },
                "export_for_printing": {
                    "description": "Export model for 3D printing",
                    "steps": [
                        "export_stl(object_names=['Body'], file_path='...')",
                        "Or use export_3mf for a 3MF mesh",
                    ],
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
