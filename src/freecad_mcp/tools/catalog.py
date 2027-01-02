"""Shared FreeCAD tool metadata. Typed handlers own signatures and MCP help."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

FileTarget = tuple[str, Literal["read", "write", "delete"], Literal["path", "macro"]]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Describe one handler and its distinct resource and guide presentations."""

    name: str
    title: str
    category: str
    section: str
    description: str
    key_params: tuple[str, ...]
    purpose: str
    aliases: tuple[str, ...] = ()
    extra_profiles: tuple[str, ...] = ()
    gui: bool = False
    unsafe: bool = False
    file_target: FileTarget | None = None
    review_save: bool = False
    read_only_hint: bool = False
    call_summary: str = ""

    @property
    def tool_description(self) -> str:
        """Keep discovery concise while retaining review and GUI prerequisites."""
        text = (self.call_summary or self.description).rstrip(".") + "."
        if self.gui and "GUI" not in text:
            text += " Requires GUI."
        if self.approval == "code":
            text += " Requires GUI/socket and local code review by default."
        elif self.file_target:
            field, action, _ = self.file_target
            text += f" GUI/socket review by default ({action}: {field})."
        elif self.review_save:
            text += " Saving may require GUI/socket review."
        return text

    @property
    def approval(self) -> str:
        """Describe potential review, never a grant of permission."""
        if self.file_target:
            return "file"
        if self.review_save:
            return "save_if_requested"
        return "code" if self.unsafe else "none"

    @property
    def requirements(self) -> tuple[str, ...]:
        """Separate unconditional needs from requirements when review applies."""
        needs = []
        if self.unsafe:
            needs.append("unsafe_enabled")
        if self.gui:
            needs.append("gui")
        if self.approval != "none":
            needs.append("gui_socket_for_review")
        return tuple(needs)

    @property
    def profiles(self) -> tuple[str, ...]:
        """Return each group that selects this tool, subject to registration policy."""
        return (SECTION_PROFILE[self.section], *self.extra_profiles)

    @property
    def search_terms(self) -> tuple[str, ...]:
        """Expose canonical terms and synonyms without registering alternate names."""
        return (self.name, self.category, self.section, self.description, *self.aliases)

    @property
    def flags(self) -> str:
        """Render the guide flags in their documented order."""
        labels = [
            label
            for label, enabled in (
                ("Optional", self.unsafe),
                ("File", self.file_target),
                ("GUI", self.gui),
            )
            if enabled
        ]
        return ", ".join(labels) or "—"


CATEGORY_DESCRIPTIONS = {
    "execution": "Execute Python code and access console",
    "documents": "Document management",
    "objects": "Object creation and manipulation",
    "selection": "Selection management",
    "partdesign": "Parametric modeling with PartDesign workbench",
    "patterns": "Pattern and transform features",
    "spreadsheet": "Spreadsheet workbench for parametric design",
    "draft": "Draft workbench - ShapeString for 3D text",
    "sketcher_constraints": "Sketcher constraint tools for fully defining geometry",
    "view": "View and GUI control (some require GUI mode)",
    "undo_redo": "Undo/redo operations",
    "cam": "CAM workbench: jobs, tools, operations, dressups, G-code",
    "export_import": "File export and import",
    "macros": "Macro management",
    "parts_library": "Parts library access",
    "validation": "Object and document validation for error detection",
}

SECTION_PROFILE = {
    "Execution tools": "development",
    "Document tools": "core",
    "Object tools": "modeling",
    "Primitive tools": "modeling",
    "Part workbench tools": "modeling",
    "PartDesign tools": "parametric",
    "Sketcher geometry tools": "parametric",
    "Sketcher constraints": "parametric",
    "Spreadsheet tools": "parametric",
    "Draft tools": "drawing",
    "Validation tools": "core",
    "View tools": "core",
    "Export tools": "modeling",
    "CAM tools": "manufacturing",
    "Macro tools": "development",
    "Utility tools": "core",
}

_DEFINITIONS = (
    ToolSpec(
        "execute_python",
        "Run Python in FreeCAD",
        "execution",
        "Execution tools",
        (
            "Execute arbitrary Python code in FreeCAD's context. Use _result_ = "
            "value to return data."
        ),
        ("code", "timeout_ms"),
        (
            "Run supplied Python after local review. Assign the return value to "
            "`_result_`."
        ),
        aliases=("python console", "arbitrary Python code execution"),
        unsafe=True,
        call_summary=(
            "Arbitrary Python runs with the FreeCAD user's full permissions, "
            "including files and network. Review all code. Return data via "
            "_result_. After ReviewExecutionUnknown, execution may have started. "
            "Never retry blindly."
        ),
    ),
    ToolSpec(
        "get_console_output",
        "Read FreeCAD console output",
        "execution",
        "Execution tools",
        "Get recent FreeCAD console output for debugging",
        ("lines",),
        "Read the latest lines, oldest first.",
        aliases=("log",),
        call_summary=(
            "Read 1-1000 recent FreeCAD console lines in chronological order."
        ),
    ),
    ToolSpec(
        "get_console_log",
        "Read console warnings and errors",
        "execution",
        "Execution tools",
        "Alternative console log access",
        ("lines",),
        "Return messages plus lines containing “warning” or “error”.",
        call_summary=(
            "Read messages and separate warnings and errors from the last 1-1000 "
            "console lines."
        ),
    ),
    ToolSpec(
        "get_freecad_version",
        "Get FreeCAD version",
        "execution",
        "Execution tools",
        "Get FreeCAD version, build date, Python version",
        (),
        "Get FreeCAD version and build information.",
    ),
    ToolSpec(
        "prepare_operation",
        "Reserve an operation ID",
        "execution",
        "Execution tools",
        "Reserve a caller-bound ID before submitting a tool call.",
        ("tool_name", "queue_timeout_ms", "wait_timeout_ms", "retain_result"),
        "Reserve an operation ID before submission.",
        call_summary=(
            'Reserve one tools/call ID for _meta["freecad-mcp.org/operationId"]. '
            "Budgets 1000-600000 ms. Set retain_result for paging. Neither "
            "executes nor approves work. Timeout does not stop execution."
        ),
    ),
    ToolSpec(
        "get_operation_status",
        "Check operation status",
        "execution",
        "Execution tools",
        "Poll the original ID after timeout or inspect recent outcomes.",
        ("operation_id",),
        "Inspect one operation or the ten most recent operations.",
        call_summary=(
            "Poll the original ID after timeout or list recent outcomes. "
            "Recovered dispatch_state covers one dispatch. Inspect unknown "
            "outcomes before retrying."
        ),
    ),
    ToolSpec(
        "get_operation_result",
        "Read retained operation output",
        "execution",
        "Execution tools",
        (
            "Read caller-bound JSON or live execution output after opting in with "
            "retain_result. Check truncated and complete."
        ),
        ("operation_id", "stream", "offset", "limit"),
        "Read one [retained page](#reading-operation-results) without executing again.",
        call_summary=(
            "Requires prepare_operation(retain_result=true). Read 1-8192 "
            "characters of result or live Python/macro stdout/stderr. Follow "
            "next_offset until complete and retained_chars reached. Truncated "
            "JSON is incomplete."
        ),
    ),
    ToolSpec(
        "cancel_operation",
        "Cancel queued work",
        "execution",
        "Execution tools",
        "Withdraw queued work before it starts.",
        ("operation_id",),
        "Cancel queued work before execution starts.",
        call_summary=("Cancel unclaimed work only. Confirm state cancelled."),
    ),
    ToolSpec(
        "get_connection_status",
        "Check bridge status",
        "execution",
        "Execution tools",
        "Check MCP bridge connection status and latency",
        (),
        "Check connection, mode, version, GUI, latency and [health](#bridge-health).",
        aliases=(
            "FreeCAD bridge mode",
            "connection mode",
            "live connection",
            "current bridge",
            "bridge health",
            "ping",
        ),
        extra_profiles=("core",),
        call_summary=(
            "Check live FreeCAD connection, mode, version, GUI availability, "
            "latency and bridge health."
        ),
    ),
    ToolSpec(
        "get_mcp_server_environment",
        "Inspect MCP server environment",
        "execution",
        "Execution tools",
        (
            "Get Robust MCP Server environment info (instance_id, OS, hostname, "
            "FreeCAD connection)"
        ),
        (),
        "Identify the server process, OS, Python, environment and connection.",
        call_summary=(
            "Identify server instance, OS, hostname, Python and connection. Only "
            "gui_available=true confirms GUI support."
        ),
    ),
    ToolSpec(
        "list_documents",
        "List documents",
        "documents",
        "Document tools",
        "List all open FreeCAD documents",
        (),
        "List all open FreeCAD documents.",
        aliases=("document inventory", "find document"),
        call_summary="List open documents when the target document is unknown.",
    ),
    ToolSpec(
        "get_active_document",
        "Get active document",
        "documents",
        "Document tools",
        "Get info about currently active document",
        (),
        "Get the currently active FreeCAD document.",
    ),
    ToolSpec(
        "create_document",
        "Create document",
        "documents",
        "Document tools",
        "Create a new FreeCAD document",
        ("name",),
        "Create a new FreeCAD document.",
        aliases=("new document",),
    ),
    ToolSpec(
        "open_document",
        "Open document",
        "documents",
        "Document tools",
        "Open an existing .FCStd file",
        ("path",),
        "Open an existing FreeCAD document from file.",
        file_target=("path", "read", "path"),
    ),
    ToolSpec(
        "save_document",
        "Save FreeCAD document",
        "documents",
        "Document tools",
        "Save document to disk",
        ("doc_name", "path"),
        "Save a FreeCAD document.",
        file_target=("path", "write", "path"),
        call_summary=(
            "Save to the existing path or supply one for a new document. Appends "
            ".FCStd if missing."
        ),
    ),
    ToolSpec(
        "close_document",
        "Close FreeCAD document",
        "documents",
        "Document tools",
        "Close a document",
        ("doc_name",),
        (
            "Close without saving by default. Setting `save_changes=true` requests "
            "a save first."
        ),
        review_save=True,
        call_summary=(
            "Discards unsaved changes by default. Set save_changes=true to save first."
        ),
    ),
    ToolSpec(
        "recompute_document",
        "Recompute document with diagnostics",
        "documents",
        "Document tools",
        "Force recomputation of document features",
        ("doc_name",),
        "Recompute and report errors, references and dependents.",
        aliases=(
            "diagnose broken cut feature",
            "repair broken boolean",
            "recompute errors",
            "rebuild",
            "refresh",
        ),
        call_summary=(
            "Recompute dependent features and inspect success, invalid_objects, "
            "references and dependents."
        ),
    ),
    ToolSpec(
        "list_objects",
        "List objects",
        "objects",
        "Object tools",
        "List all objects in a document",
        ("doc_name",),
        "List all objects in a FreeCAD document.",
        aliases=(
            "document inventory",
            "find object by label",
            "object inventory",
            "object names",
        ),
        call_summary=(
            "List objects for inventory or to resolve an unknown internal name. "
            "Skip when a target name is already supplied and unambiguous."
        ),
        extra_profiles=("core",),
    ),
    ToolSpec(
        "inspect_object",
        "Inspect object properties and shape",
        "objects",
        "Object tools",
        "Get detailed info about an object",
        ("object_name", "doc_name"),
        "Read type, properties, links, visibility and available shape data.",
        aliases=(
            "inspect document object",
            "get object properties",
            "read object dimensions",
            "object details",
            "properties",
        ),
        extra_profiles=("core",),
        call_summary=(
            "Read type, properties, dependencies, visibility and available shape data."
        ),
    ),
    ToolSpec(
        "create_object",
        "Create object by type ID",
        "objects",
        "Object tools",
        "Create generic FreeCAD object by type",
        ("type_id", "name", "properties"),
        "Create an object by FreeCAD type ID.",
        call_summary=(
            "Create by FreeCAD type_id such as Part::Feature. Prefer a dedicated "
            "primitive or PartDesign tool when available."
        ),
    ),
    ToolSpec(
        "create_box",
        "Create Part box",
        "objects",
        "Primitive tools",
        "Create Part::Box primitive",
        ("length", "width", "height"),
        "Create a Part Box primitive.",
        aliases=("standalone part box", "rectangular solid", "cuboid", "block"),
        call_summary=(
            "Create a standalone Part::Box. Length, width and height follow X, Y and Z."
        ),
    ),
    ToolSpec(
        "create_cylinder",
        "Create Part cylinder",
        "objects",
        "Primitive tools",
        "Create Part::Cylinder primitive",
        ("radius", "height"),
        "Create a Part Cylinder primitive.",
    ),
    ToolSpec(
        "create_sphere",
        "Create Part sphere",
        "objects",
        "Primitive tools",
        "Create Part::Sphere primitive",
        ("radius",),
        "Create a Part Sphere primitive.",
    ),
    ToolSpec(
        "create_cone",
        "Create Part cone",
        "objects",
        "Primitive tools",
        "Create Part::Cone primitive",
        ("radius1", "radius2", "height"),
        "Use `radius2=0` for a pointed cone.",
    ),
    ToolSpec(
        "create_torus",
        "Create Part torus",
        "objects",
        "Primitive tools",
        "Create Part::Torus primitive",
        ("radius1", "radius2"),
        "Create a torus with major and minor radii.",
    ),
    ToolSpec(
        "create_wedge",
        "Create Part wedge",
        "objects",
        "Primitive tools",
        "Create Part::Wedge primitive",
        ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax"),
        "Create a tapered wedge from two sets of bounds.",
    ),
    ToolSpec(
        "create_helix",
        "Create Part helix",
        "objects",
        "Primitive tools",
        "Create Part::Helix primitive",
        ("pitch", "height", "radius"),
        "Create a Part Helix curve.",
    ),
    ToolSpec(
        "create_line",
        "Create Part line",
        "objects",
        "Primitive tools",
        "Create Part::Line (edge between two points)",
        ("point1", "point2"),
        "Create a Part Line (edge) between two points.",
    ),
    ToolSpec(
        "create_plane",
        "Create Part plane",
        "objects",
        "Primitive tools",
        "Create Part::Plane (rectangular face)",
        ("length", "width"),
        "Create a Part Plane (flat rectangular face).",
    ),
    ToolSpec(
        "create_ellipse",
        "Create Part ellipse",
        "objects",
        "Primitive tools",
        "Create Part ellipse (2D shape)",
        ("major_radius", "minor_radius"),
        "Create a Part Ellipse curve.",
    ),
    ToolSpec(
        "create_prism",
        "Create Part prism",
        "objects",
        "Primitive tools",
        "Create Part::Prism (extruded polygon)",
        ("polygon_sides", "circumradius", "height", "name"),
        "Create a Part Prism (extruded regular polygon).",
    ),
    ToolSpec(
        "create_regular_polygon",
        "Create Part polygon",
        "objects",
        "Primitive tools",
        "Create regular polygon face",
        ("polygon_sides", "circumradius", "name"),
        "Create a Part Regular Polygon (2D wire).",
        call_summary=(
            "Create a standalone Part regular polygon wire by side count and "
            "circumradius."
        ),
    ),
    ToolSpec(
        "boolean_operation",
        "Combine two Part shapes",
        "objects",
        "Part workbench tools",
        (
            "Verified union, cut or intersection. Reject empty results and missed "
            "solid cuts. Check solid_count and volume"
        ),
        ("operation", "object1_name", "object2_name", "result_name"),
        "Use `fuse`, `cut` (second from first) or `common`.",
        aliases=("union", "difference", "intersection", "cut"),
        call_summary=(
            "Use fuse (union), cut (subtract second from first) or common "
            "(intersection). Reject empty results and missed solid cuts. Check "
            "solid_count and volume."
        ),
    ),
    ToolSpec(
        "fuse_all",
        "Fuse multiple shapes",
        "objects",
        "Part workbench tools",
        (
            "Fuse multiple shapes and check solid_count and volume. Disjoint solids "
            "are allowed"
        ),
        ("object_names",),
        "Fuse multiple shapes.",
        aliases=("union",),
    ),
    ToolSpec(
        "common_all",
        "Intersect multiple shapes",
        "objects",
        "Part workbench tools",
        (
            "Intersect multiple shapes. Reject empty results and report solid_count "
            "and volume"
        ),
        ("object_names",),
        "Find the common (intersection) of multiple shapes.",
        aliases=("intersection",),
    ),
    ToolSpec(
        "shell_object",
        "Hollow a Part solid",
        "objects",
        "Part workbench tools",
        "Create hollow shell from solid",
        ("object_name", "thickness", "faces_to_remove", "result_name"),
        "Remove named faces or try the largest face if omitted.",
        call_summary=(
            "Remove named faces from a solid or use its largest face when omitted."
        ),
    ),
    ToolSpec(
        "offset_3d",
        "Offset Part surface",
        "objects",
        "Part workbench tools",
        "Offset object surface by distance",
        ("object_name", "offset"),
        "Create a 3D offset of a shape.",
    ),
    ToolSpec(
        "slice_shape",
        "Slice Part shape",
        "objects",
        "Part workbench tools",
        "Slice object with a plane",
        ("object_name", "plane_point", "plane_normal", "result_name"),
        "Slice a shape with a plane, returning the cross-section.",
    ),
    ToolSpec(
        "section_shape",
        "Section Part shape",
        "objects",
        "Part workbench tools",
        "Get 2D section where plane intersects object",
        ("object_name", "plane"),
        "Create a cross-section of a shape at a standard plane.",
    ),
    ToolSpec(
        "make_compound",
        "Make Part compound",
        "objects",
        "Part workbench tools",
        "Group objects into a compound",
        ("object_names",),
        "Combine multiple shapes into a single compound.",
        call_summary=("Group shapes in a compound without fusing them."),
    ),
    ToolSpec(
        "explode_compound",
        "Explode compound",
        "objects",
        "Part workbench tools",
        "Split compound into individual objects",
        ("object_name",),
        "Separate a compound into individual shape objects.",
    ),
    ToolSpec(
        "make_wire",
        "Make Part wire",
        "objects",
        "Part workbench tools",
        "Create wire from edges/curves",
        ("points", "closed", "name"),
        "Create a wire (polyline) from a list of points.",
        call_summary=("Build a Part polyline wire from ordered [x,y,z] points."),
    ),
    ToolSpec(
        "make_face",
        "Make Part face",
        "objects",
        "Part workbench tools",
        "Create face from wire",
        ("object_name", "result_name"),
        "Create a face from a closed wire.",
        call_summary=("Build a Part face from a closed wire."),
    ),
    ToolSpec(
        "extrude_shape",
        "Part extrude",
        "objects",
        "Part workbench tools",
        "Extrude shape along vector",
        ("object_name", "direction", "result_name"),
        "Extrude a wire or face along a direction vector.",
        aliases=(
            "part extrusion",
            "extrude wire",
            "standalone extrusion",
            "part extrude",
        ),
        call_summary=(
            "Extrude a standalone Part wire or face along [x,y,z] giving "
            "direction and length. For a Body sketch use pad_sketch."
        ),
    ),
    ToolSpec(
        "revolve_shape",
        "Part revolve",
        "objects",
        "Part workbench tools",
        "Revolve shape around axis",
        ("object_name", "axis_point", "axis_direction", "angle", "result_name"),
        "Revolve a wire or face around an axis.",
        call_summary=(
            "Revolve a standalone Part wire or face around an axis through a "
            "point. For a Body sketch use revolution_sketch."
        ),
    ),
    ToolSpec(
        "part_loft",
        "Part loft",
        "objects",
        "Part workbench tools",
        "Create Part loft between shapes",
        ("profile_names", "solid", "ruled", "closed", "result_name"),
        "Create a loft (transition shape) between multiple profiles.",
        call_summary=(
            "Loft through ordered standalone Part wires or faces. Choose solid "
            "or shell. For Body sketches use loft_sketches."
        ),
    ),
    ToolSpec(
        "part_sweep",
        "Part sweep",
        "objects",
        "Part workbench tools",
        "Sweep profile along path",
        ("profile_name", "spine_name", "solid", "frenet", "result_name"),
        "Sweep a profile along a spine path.",
        call_summary=(
            "Sweep a standalone Part wire or face along a spine wire. For Body "
            "sketches use sweep_sketch."
        ),
    ),
    ToolSpec(
        "edit_object",
        "Edit properties atomically",
        "objects",
        "Object tools",
        "Modify object properties",
        ("object_name", "properties"),
        "Edit properties together and return their stored values.",
        aliases=(
            "change box dimensions",
            "set object properties",
            "property value",
            "assign link",
            "update object length",
            "repair missing link",
            "set property",
            "set link property",
        ),
        call_summary=(
            "Edit together and read back stored values. Use internal names for "
            "links. Preserve expressions unless explicitly asked to replace "
            'them, then pass {"value": new_value, "replace_expression": true} '
            "per property."
        ),
    ),
    ToolSpec(
        "delete_object",
        "Delete document object",
        "objects",
        "Object tools",
        "Delete an object",
        ("object_name",),
        "Delete an object from a FreeCAD document.",
        aliases=("remove object", "delete object by name"),
        call_summary=(
            "Remove an object by internal name. Check dependents before deletion."
        ),
    ),
    ToolSpec(
        "set_placement",
        "Set object placement",
        "objects",
        "Object tools",
        "Set object position and rotation",
        ("object_name", "position", "rotation"),
        "Set position [x, y, z] and rotation [yaw, pitch, roll] in degrees.",
        call_summary=(
            "Set position [x,y,z] and rotation [yaw,pitch,roll] in degrees. "
            "Omitted components stay unchanged."
        ),
    ),
    ToolSpec(
        "scale_object",
        "Create scaled copy",
        "objects",
        "Object tools",
        "Scale an object by a factor",
        ("object_name", "scale", "result_name"),
        "Create a scaled copy using a factor or three axis factors.",
        call_summary=("Copy with a uniform scale factor or [x,y,z] factors."),
    ),
    ToolSpec(
        "rotate_object",
        "Rotate object",
        "objects",
        "Object tools",
        "Rotate object around an axis",
        ("object_name", "axis", "angle"),
        "Rotate an object around an axis.",
    ),
    ToolSpec(
        "copy_object",
        "Copy object",
        "objects",
        "Object tools",
        "Create a copy of an object",
        ("object_name",),
        "Create a copy of an object.",
    ),
    ToolSpec(
        "mirror_object",
        "Mirror object",
        "objects",
        "Object tools",
        "Mirror object across a plane",
        ("object_name", "plane"),
        "Mirror an object across a plane.",
    ),
    ToolSpec(
        "get_selection",
        "Get selection",
        "selection",
        "Object tools",
        "Get currently selected objects",
        ("doc_name",),
        "Get the current selection in FreeCAD.",
        gui=True,
    ),
    ToolSpec(
        "set_selection",
        "Set selection",
        "selection",
        "Object tools",
        "Select specific objects",
        ("object_names",),
        "Set the selection in FreeCAD.",
        gui=True,
    ),
    ToolSpec(
        "clear_selection",
        "Clear selection",
        "selection",
        "Object tools",
        "Clear current selection",
        (),
        "Clear the current selection in FreeCAD.",
        gui=True,
    ),
    ToolSpec(
        "create_partdesign_body",
        "Create PartDesign Body",
        "partdesign",
        "PartDesign tools",
        "Create a PartDesign::Body container",
        ("name",),
        "Create a container for PartDesign features.",
        aliases=("new body",),
        call_summary=(
            "Create a PartDesign Body to hold sketches and parametric features."
        ),
    ),
    ToolSpec(
        "create_sketch",
        "Create sketch with support",
        "partdesign",
        "PartDesign tools",
        (
            "Verify sketch support by body plane role, internal name or label "
            "unique across the document, or planar tip FaceN. Check attached_to, "
            "world origin and normal"
        ),
        ("body_name", "plane"),
        "Create a standalone sketch or attach it to a body.",
        aliases=("new sketch", "body sketch"),
        call_summary=(
            "Standalone or in a PartDesign Body. Use XY/XZ/YZ, an in-scope plane "
            "by internal name or document-unique label, or FaceN on the Body "
            "Tip. Verify attached_to, origin and normal."
        ),
    ),
    ToolSpec(
        "add_sketch_rectangle",
        "Add sketch rectangle",
        "partdesign",
        "Sketcher geometry tools",
        "Add rectangle to sketch",
        ("sketch_name", "x", "y", "width", "height"),
        "Add a rectangle to a sketch.",
        aliases=(
            "sketch rectangle",
            "rectangular sketch",
            "rectangle profile",
            "draw rectangle",
            "rectangle geometry",
        ),
    ),
    ToolSpec(
        "add_sketch_circle",
        "Add sketch circle",
        "partdesign",
        "Sketcher geometry tools",
        "Add circle to sketch",
        ("sketch_name", "center_x", "center_y", "radius"),
        "Add a circle to a sketch.",
    ),
    ToolSpec(
        "add_sketch_line",
        "Add sketch line",
        "partdesign",
        "Sketcher geometry tools",
        "Add line to sketch",
        ("sketch_name", "x1", "y1", "x2", "y2"),
        "Add a line to a sketch.",
    ),
    ToolSpec(
        "add_sketch_arc",
        "Add sketch arc",
        "partdesign",
        "Sketcher geometry tools",
        "Add arc to sketch",
        ("sketch_name", "center_x", "center_y", "radius", "start_angle", "end_angle"),
        "Add an arc to a sketch.",
    ),
    ToolSpec(
        "add_sketch_point",
        "Add sketch point",
        "partdesign",
        "Sketcher geometry tools",
        "Add a reference point to a sketch",
        ("sketch_name", "x", "y"),
        "Add a point to a sketch.",
    ),
    ToolSpec(
        "add_sketch_ellipse",
        "Add sketch ellipse",
        "partdesign",
        "Sketcher geometry tools",
        "Add ellipse to sketch",
        ("sketch_name", "center_x", "center_y", "major_radius", "minor_radius"),
        "Add an ellipse to a sketch.",
    ),
    ToolSpec(
        "add_sketch_arc_ellipse",
        "Add elliptical sketch arc",
        "partdesign",
        "Sketcher geometry tools",
        "Add elliptical arc to sketch",
        (
            "sketch_name",
            "center_x",
            "center_y",
            "major_angle",
            "major_radius",
            "minor_radius",
            "start_angle",
            "end_angle",
        ),
        "Add an elliptical arc to a sketch.",
        call_summary=(
            "Draw an elliptical arc. Angles are in degrees from the major axis "
            "for start/end parameters."
        ),
    ),
    ToolSpec(
        "add_sketch_polygon",
        "Add sketch polygon",
        "partdesign",
        "Sketcher geometry tools",
        "Add regular polygon to sketch",
        ("sketch_name", "center_x", "center_y", "sides", "radius"),
        "Add a regular polygon to a sketch.",
        call_summary=("Draw a regular polygon by center, circumradius and side count."),
    ),
    ToolSpec(
        "add_sketch_slot",
        "Add sketch slot",
        "partdesign",
        "Sketcher geometry tools",
        "Add slot (rounded rectangle) to sketch",
        ("sketch_name", "center1_x", "center1_y", "center2_x", "center2_y", "radius"),
        "Draw a slot between two centers.",
        call_summary=("Draw an obround between two arc centers with the given radius."),
    ),
    ToolSpec(
        "add_sketch_bspline",
        "Add sketch B-spline",
        "partdesign",
        "Sketcher geometry tools",
        "Add B-spline curve to sketch",
        ("sketch_name", "points"),
        "Add a B-spline curve to a sketch.",
    ),
    ToolSpec(
        "pad_sketch",
        "PartDesign Pad",
        "partdesign",
        "PartDesign tools",
        "Extrude sketch (additive)",
        ("sketch_name", "length", "symmetric"),
        "Create a Pad (extrusion) from a sketch.",
        aliases=(
            "extrude sketch into body",
            "add material",
            "pad body",
            "additive extrusion",
            "partdesign pad",
        ),
        call_summary=(
            "PartDesign Pad adds material along a closed sketch's normal. "
            "Use sketch_name and length (mm). The active document is the default "
            "and the sketch determines its Body automatically. "
            "Check committed, solid_count and volume_change."
        ),
    ),
    ToolSpec(
        "pocket_sketch",
        "PartDesign Pocket",
        "partdesign",
        "PartDesign tools",
        "Cut using sketch (subtractive)",
        ("sketch_name", "length", "symmetric"),
        "Create a Pocket (cut extrusion) from a sketch.",
        aliases=(
            "remove material from sketch",
            "pocket body",
            "subtractive extrusion",
            "cutout",
        ),
        call_summary=(
            "PartDesign Pocket removes material using a closed sketch. "
            "Use sketch_name and length (depth in mm). The active document is "
            "the default and the sketch determines its Body automatically. "
            "Negligible cuts roll back. Check committed before using the name. "
            "Reverse if facing away. Symmetric Midplane fallback supports only "
            "Length and ThroughAll."
        ),
    ),
    ToolSpec(
        "revolution_sketch",
        "PartDesign Revolution",
        "partdesign",
        "PartDesign tools",
        "Revolve sketch around axis",
        ("sketch_name", "axis", "angle", "symmetric"),
        "Create a Revolution (rotational extrusion) from a sketch.",
        call_summary=(
            "Revolve a Body sketch to add material around Base_X/Y/Z or Sketch_V "
            "(vertical) or Sketch_H (horizontal)."
        ),
    ),
    ToolSpec(
        "groove_sketch",
        "PartDesign Groove",
        "partdesign",
        "PartDesign tools",
        "Cut by revolving sketch (subtractive revolve)",
        ("sketch_name", "axis", "angle", "symmetric"),
        "Create a Groove (subtractive revolution) from a sketch.",
        call_summary=("Cut a Body by revolving a sketch about an axis."),
    ),
    ToolSpec(
        "loft_sketches",
        "PartDesign additive loft",
        "partdesign",
        "PartDesign tools",
        "Create additive loft between sketches",
        ("sketch_names",),
        "Create a Loft (additive) through multiple sketches.",
        call_summary=(
            "Add material in a Body by lofting through ordered profile sketches."
        ),
    ),
    ToolSpec(
        "subtractive_loft",
        "PartDesign subtractive loft",
        "partdesign",
        "PartDesign tools",
        "Create subtractive loft between sketches",
        ("sketch_names",),
        "Create a subtractive loft (cut) through multiple sketches.",
        call_summary=(
            "Remove material from a Body by lofting through ordered sketches."
        ),
    ),
    ToolSpec(
        "sweep_sketch",
        "PartDesign additive pipe",
        "partdesign",
        "PartDesign tools",
        "Additive sweep sketch along path",
        ("profile_sketch", "spine_sketch"),
        "Create a Sweep (additive) along a spine path.",
        call_summary=(
            "Add material in a Body by sweeping a profile sketch along a spine "
            "sketch. Transition modes Transformed, Right or Round."
        ),
    ),
    ToolSpec(
        "subtractive_pipe",
        "PartDesign subtractive pipe",
        "partdesign",
        "PartDesign tools",
        "Subtractive sweep sketch along path",
        ("profile_sketch", "spine_sketch"),
        "Create a subtractive pipe (sweep cut) along a spine path.",
        call_summary=("Cut a Body by sweeping a profile sketch along a spine sketch."),
    ),
    ToolSpec(
        "create_hole",
        "PartDesign Hole",
        "partdesign",
        "PartDesign tools",
        "Create a Hole feature. Use sketch circles for FreeCAD 1.0.2.",
        ("sketch_name", "diameter", "depth"),
        "Create a Hole feature with optional threading.",
        call_summary=(
            "Create a hole from a Body sketch, optionally threaded. Use circles "
            "on FreeCAD 1.0.2. Point support depends on version and profile "
            "settings."
        ),
    ),
    ToolSpec(
        "fillet_edges",
        "Fillet edges",
        "partdesign",
        "PartDesign tools",
        "Fillet Part or current Body Tip edges. Verify solid_count and volume",
        ("object_name", "radius", "edges"),
        "Round selected edges such as `Edge1`.",
        aliases=("round edges",),
        call_summary=(
            "Round named edges (Edge1, etc.) on a Part solid or current "
            "PartDesign Body Tip. Check solid_count and volume."
        ),
    ),
    ToolSpec(
        "chamfer_edges",
        "Chamfer edges",
        "partdesign",
        "PartDesign tools",
        "Chamfer Part or current Body Tip edges. Verify solid_count and volume",
        ("object_name", "size", "edges"),
        "Bevel selected edges.",
        aliases=(
            "bevel edges",
            "bevel",
        ),
        call_summary=(
            "Bevel named edges (Edge1, etc.) on a Part solid or current "
            "PartDesign Body Tip. Check solid_count and volume."
        ),
    ),
    ToolSpec(
        "draft_feature",
        "PartDesign draft angle",
        "partdesign",
        "PartDesign tools",
        "Add draft angle to faces",
        ("object_name", "angle", "faces"),
        "Add draft angle to faces of an object.",
        call_summary=(
            "Apply a PartDesign draft angle to faces using neutral plane XY, XZ or YZ."
        ),
    ),
    ToolSpec(
        "thickness_feature",
        "PartDesign thickness",
        "partdesign",
        "PartDesign tools",
        "Shell solid to hollow with thickness",
        ("object_name", "thickness", "faces_to_remove"),
        "Create a thickness (shell) feature in PartDesign.",
        call_summary=(
            "Hollow a PartDesign solid by removing named faces. Positive "
            "thickness offsets inward."
        ),
    ),
    ToolSpec(
        "create_datum_plane",
        "Create datum plane",
        "partdesign",
        "PartDesign tools",
        (
            "Offset a body plane by role, internal name or label unique across the "
            "document. Verify its world origin and normal"
        ),
        ("body_name", "offset", "base_plane", "name"),
        "Create a datum plane in a PartDesign body.",
    ),
    ToolSpec(
        "create_datum_line",
        "Create datum axis",
        "partdesign",
        "PartDesign tools",
        "Create reference line/axis",
        ("body_name",),
        "Create a datum line (axis) in a PartDesign body.",
        call_summary=(
            "Create a PartDesign Body reference line on X_Axis, Y_Axis or Z_Axis."
        ),
    ),
    ToolSpec(
        "create_datum_point",
        "Create datum point",
        "partdesign",
        "PartDesign tools",
        "Create reference point",
        ("body_name",),
        "Create a datum point in a PartDesign body.",
        call_summary=(
            "Create a PartDesign Body reference point at [x,y,z] or the origin."
        ),
    ),
    ToolSpec(
        "linear_pattern",
        "PartDesign linear pattern",
        "patterns",
        "PartDesign tools",
        "Create linear pattern",
        ("feature_name", "direction", "occurrences", "length"),
        "Create a Linear Pattern from a PartDesign feature.",
        call_summary=("Repeat a Body feature along X, Y or Z over the total length."),
    ),
    ToolSpec(
        "polar_pattern",
        "PartDesign polar pattern",
        "patterns",
        "PartDesign tools",
        "Create circular/polar pattern",
        ("feature_name", "axis", "occurrences", "angle"),
        "Create a Polar (circular) Pattern from a PartDesign feature.",
        call_summary=("Repeat a Body feature around X, Y or Z over the total angle."),
    ),
    ToolSpec(
        "mirrored_feature",
        "Mirror PartDesign feature",
        "patterns",
        "PartDesign tools",
        "Mirror feature across plane",
        ("feature_name", "plane"),
        "Create a Mirrored feature from a PartDesign feature.",
        call_summary=("Mirror a Body feature across XY, XZ or YZ."),
    ),
    ToolSpec(
        "spreadsheet_create",
        "Create spreadsheet",
        "spreadsheet",
        "Spreadsheet tools",
        "Create a new Spreadsheet object",
        ("name", "doc_name"),
        "Create a new Spreadsheet object.",
    ),
    ToolSpec(
        "spreadsheet_set_cell",
        "Write spreadsheet cell",
        "spreadsheet",
        "Spreadsheet tools",
        (
            "Write by address or alias and return the computed scalar or quantity "
            "(value and unit)"
        ),
        ("spreadsheet_name", "cell", "value"),
        "Set the value of a cell in a spreadsheet.",
    ),
    ToolSpec(
        "spreadsheet_get_cell",
        "Read spreadsheet cell",
        "spreadsheet",
        "Spreadsheet tools",
        (
            "Read by address or alias. Returns stored content, alias and computed "
            "scalar or quantity (value and unit)"
        ),
        ("spreadsheet_name", "cell"),
        "Get the value of a cell in a spreadsheet.",
    ),
    ToolSpec(
        "spreadsheet_set_alias",
        "Assign cell alias",
        "spreadsheet",
        "Spreadsheet tools",
        "Assign an alias to a cell address and verify both lookups",
        ("spreadsheet_name", "cell", "alias"),
        "Set an alias for a cell in a spreadsheet.",
        aliases=("named cell",),
        call_summary=(
            "Assign a valid Python identifier to a cell address and verify both "
            "lookups."
        ),
    ),
    ToolSpec(
        "spreadsheet_get_aliases",
        "List cell aliases",
        "spreadsheet",
        "Spreadsheet tools",
        "Map aliases to used cell addresses. Lookup errors fail the call",
        ("spreadsheet_name",),
        "Get all aliases defined in a spreadsheet.",
    ),
    ToolSpec(
        "spreadsheet_clear_cell",
        "Clear spreadsheet cell",
        "spreadsheet",
        "Spreadsheet tools",
        "Clear content and alias by address or existing alias",
        ("spreadsheet_name", "cell"),
        "Clear a cell and its alias.",
    ),
    ToolSpec(
        "spreadsheet_bind_property",
        "Bind property to spreadsheet",
        "spreadsheet",
        "Spreadsheet tools",
        "Bind object property to spreadsheet cell",
        ("spreadsheet_name", "alias", "target_object", "target_property"),
        "Drive a property from an alias using a FreeCAD expression.",
        call_summary=("Link a property to a spreadsheet cell via an existing alias."),
    ),
    ToolSpec(
        "spreadsheet_get_cell_range",
        "Read spreadsheet range",
        "spreadsheet",
        "Spreadsheet tools",
        (
            "Read computed scalars and quantities (value and unit) by address. "
            "Blank cells return null"
        ),
        ("spreadsheet_name", "start_cell", "end_cell"),
        "Get values from a range of cells in a spreadsheet.",
    ),
    ToolSpec(
        "spreadsheet_import_csv",
        "Import CSV into spreadsheet",
        "spreadsheet",
        "Spreadsheet tools",
        "Import CSV data into spreadsheet",
        ("spreadsheet_name", "file_path"),
        "Import data from a CSV file into a spreadsheet.",
        file_target=("file_path", "read", "path"),
    ),
    ToolSpec(
        "spreadsheet_export_csv",
        "Export spreadsheet as CSV",
        "spreadsheet",
        "Spreadsheet tools",
        "Export spreadsheet to CSV file",
        ("spreadsheet_name", "file_path"),
        "Export spreadsheet data to a CSV file.",
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "draft_shapestring",
        "Create Draft ShapeString",
        "draft",
        "Draft tools",
        "Create 3D text geometry from string and font",
        ("text", "font_path", "size", "position"),
        "Create a ShapeString (3D text geometry) using Draft workbench.",
        file_target=("font_path", "read", "path"),
    ),
    ToolSpec(
        "draft_list_fonts",
        "List ShapeString fonts",
        "draft",
        "Draft tools",
        "List available system fonts for ShapeString",
        (),
        "List available font files on the system.",
        call_summary=(
            "List system fonts for Draft ShapeString. FreeCAD uses the first "
            "font in a .ttc collection."
        ),
    ),
    ToolSpec(
        "draft_shapestring_to_sketch",
        "Draft ShapeString to sketch",
        "draft",
        "Draft tools",
        "Convert ShapeString to Sketch for PartDesign",
        ("shapestring_name", "body_name", "plane"),
        "Convert a ShapeString to a Sketch for use with PartDesign.",
    ),
    ToolSpec(
        "draft_shapestring_to_face",
        "Draft ShapeString to face",
        "draft",
        "Draft tools",
        "Convert ShapeString to Face for boolean ops",
        ("shapestring_name",),
        "Convert text outlines to a face for Part operations.",
    ),
    ToolSpec(
        "draft_text_on_surface",
        "Emboss or engrave text",
        "draft",
        "Draft tools",
        "Emboss or engrave text on a surface",
        ("text", "target_face", "target_object", "depth", "operation"),
        "Engrave or emboss text on the selected face.",
        file_target=("font_path", "read", "path"),
        call_summary=(
            "Emboss or engrave text on a target face at [x,y] with a ShapeString font."
        ),
    ),
    ToolSpec(
        "draft_extrude_shapestring",
        "Extrude Draft ShapeString",
        "draft",
        "Draft tools",
        "Extrude ShapeString to create 3D solid text",
        ("shapestring_name", "height", "direction"),
        "Extrude a ShapeString to create a 3D solid text object.",
    ),
    ToolSpec(
        "add_sketch_constraint",
        "Add Sketcher constraint",
        "sketcher_constraints",
        "Sketcher constraints",
        "Add generic constraint (flexible API)",
        (
            "sketch_name",
            "constraint_type",
            "geometry1",
            "point1",
            "geometry2",
            "point2",
            "value",
        ),
        "Add a constraint to a sketch.",
        call_summary=(
            "Add a Sketcher constraint by type and geometry indices. Point -1 "
            "selects the edge itself. Prefer dedicated constrain_* tools."
        ),
    ),
    ToolSpec(
        "constrain_horizontal",
        "Make sketch line horizontal",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make line horizontal",
        ("sketch_name", "geometry_index"),
        "Constrain a line to be horizontal.",
    ),
    ToolSpec(
        "constrain_vertical",
        "Make sketch line vertical",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make line vertical",
        ("sketch_name", "geometry_index"),
        "Constrain a line to be vertical.",
    ),
    ToolSpec(
        "constrain_coincident",
        "Make sketch points coincident",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make two points coincident",
        ("sketch_name", "geometry1", "point1", "geometry2", "point2"),
        "Constrain two points to be coincident (same location).",
    ),
    ToolSpec(
        "constrain_parallel",
        "Make sketch lines parallel",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make lines parallel",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two lines to be parallel.",
    ),
    ToolSpec(
        "constrain_perpendicular",
        "Make sketch lines perpendicular",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make lines perpendicular",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two lines to be perpendicular.",
    ),
    ToolSpec(
        "constrain_tangent",
        "Make sketch curves tangent",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make curves tangent",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two curves to be tangent.",
    ),
    ToolSpec(
        "constrain_equal",
        "Equalize lengths or radii",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make lengths/radii equal",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two elements to have equal size (length or radius).",
    ),
    ToolSpec(
        "constrain_distance",
        "Constrain sketch distance",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set distance between elements",
        ("sketch_name", "geometry1", "distance", "point1", "geometry2", "point2"),
        "Add a distance constraint.",
        call_summary=(
            "Set line length (point1=-1), point-to-point or point-to-line "
            "distance. Use geometry2=-2 if unused."
        ),
    ),
    ToolSpec(
        "constrain_distance_x",
        "Constrain horizontal distance",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set horizontal distance",
        ("sketch_name", "geometry", "point", "distance"),
        "Constrain horizontal distance from origin or between points.",
        call_summary=("Set the sketch point's X distance from the origin."),
    ),
    ToolSpec(
        "constrain_distance_y",
        "Constrain vertical distance",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set vertical distance",
        ("sketch_name", "geometry", "point", "distance"),
        "Constrain vertical distance from origin or between points.",
        call_summary=("Set the sketch point's Y distance from the origin."),
    ),
    ToolSpec(
        "constrain_radius",
        "Constrain radius",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set circle/arc radius",
        ("sketch_name", "geometry_index", "radius"),
        "Constrain the radius of a circle or arc.",
    ),
    ToolSpec(
        "constrain_angle",
        "Constrain sketch angle",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set angle between lines",
        ("sketch_name", "geometry1", "angle", "geometry2"),
        "Constrain angle of a line or between two lines.",
        call_summary=(
            "Set line angle in degrees from horizontal (geometry2=-2) or between "
            "two lines."
        ),
    ),
    ToolSpec(
        "constrain_fix",
        "Lock sketch geometry",
        "sketcher_constraints",
        "Sketcher constraints",
        "Fix point at location",
        ("sketch_name", "geometry_index", "point_index"),
        "Fix (lock) a point or geometry in place.",
        call_summary=("Fix a point or lock the entire geometry with point_index=-1."),
    ),
    ToolSpec(
        "add_external_geometry",
        "Add external geometry",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Reference external geometry in sketch",
        ("sketch_name", "object_name", "element"),
        "Reference a subelement such as `Edge1` on another object.",
    ),
    ToolSpec(
        "delete_sketch_geometry",
        "Delete sketch geometry",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Delete geometry from sketch",
        ("sketch_name", "geometry_index"),
        "Delete a geometry element from a sketch.",
    ),
    ToolSpec(
        "delete_sketch_constraint",
        "Delete sketch constraint",
        "sketcher_constraints",
        "Sketcher constraints",
        "Delete constraint from sketch",
        ("sketch_name", "constraint_index"),
        "Delete a constraint from a sketch.",
    ),
    ToolSpec(
        "get_sketch_info",
        "Inspect sketch constraints",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Get sketch geometry and constraint info",
        ("sketch_name",),
        "Read geometry and constraint counts, degrees of freedom and state.",
        call_summary=(
            "Read geometry, constraints, degrees of freedom and state. Recompute "
            "first for current results."
        ),
    ),
    ToolSpec(
        "toggle_construction",
        "Toggle construction geometry",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Toggle geometry construction mode",
        ("sketch_name", "geometry_index"),
        "Toggle construction mode for a sketch geometry.",
        call_summary=("Toggle reference geometry excluded from the sketch profile."),
    ),
    ToolSpec(
        "get_screenshot",
        "Capture base64 PNG",
        "view",
        "View tools",
        (
            "Capture a 3D view screenshot (GUI only); successful responses contain "
            "base64-encoded PNG in data"
        ),
        ("view_angle", "width", "height", "doc_name"),
        "Return a base64 PNG in `data` with status and dimensions.",
        aliases=("capture view",),
        gui=True,
    ),
    ToolSpec(
        "get_screenshot_image",
        "Capture MCP image",
        "view",
        "View tools",
        "Inspect the 3D view as an MCP image (GUI only)",
        ("view_angle", "width", "height", "doc_name"),
        "Return an image block and metadata for an image-capable client.",
        gui=True,
        call_summary=(
            "Capture the 3D view as an MCP image with metadata. GUI only. Use a "
            "standard view or FitAll."
        ),
    ),
    ToolSpec(
        "set_view_angle",
        "Set standard view",
        "view",
        "View tools",
        "Set camera to standard views",
        ("view_angle",),
        "Set the 3D view angle.",
        gui=True,
        call_summary=(
            "Choose Isometric, Front, Back, Top, Bottom, Left, Right or FitAll."
        ),
    ),
    ToolSpec(
        "fit_all",
        "Fit all",
        "view",
        "View tools",
        "Zoom to fit all objects",
        (),
        "Fit all objects in the current view.",
        gui=True,
    ),
    ToolSpec(
        "zoom_in",
        "Zoom in",
        "view",
        "View tools",
        "Zoom in",
        ("factor",),
        "Zoom in the 3D view.",
        gui=True,
    ),
    ToolSpec(
        "zoom_out",
        "Zoom out",
        "view",
        "View tools",
        "Zoom out",
        ("factor",),
        "Zoom out the 3D view.",
        gui=True,
    ),
    ToolSpec(
        "set_camera_position",
        "Position camera",
        "view",
        "View tools",
        "Set exact camera position and orientation",
        ("position", "look_at"),
        "Set the camera position and orientation.",
        gui=True,
        call_summary=("Set 3D position [x,y,z] and look_at point (default origin)."),
    ),
    ToolSpec(
        "set_object_visibility",
        "Set object visibility",
        "view",
        "View tools",
        "Show/hide objects (GUI only)",
        ("object_name", "visible"),
        "Show or hide the object.",
        gui=True,
    ),
    ToolSpec(
        "set_display_mode",
        "Set display mode",
        "view",
        "View tools",
        "Set display mode (wireframe, shaded)",
        ("object_name", "mode"),
        "Set the display mode of a FreeCAD object.",
        gui=True,
        call_summary=(
            "Set object display mode such as Flat Lines, Shaded, Wireframe or Points."
        ),
    ),
    ToolSpec(
        "set_object_color",
        "Set object color",
        "view",
        "View tools",
        "Change object color (GUI only)",
        ("object_name", "color"),
        "Set the color of a FreeCAD object.",
        gui=True,
        call_summary=("Set RGB [r,g,b] with components from 0 to 1."),
    ),
    ToolSpec(
        "list_workbenches",
        "List workbenches",
        "view",
        "View tools",
        "List available workbenches",
        (),
        "List all available FreeCAD workbenches.",
    ),
    ToolSpec(
        "activate_workbench",
        "Activate workbench",
        "view",
        "View tools",
        "Switch workbench",
        ("workbench_name",),
        "Activate a FreeCAD workbench.",
        gui=True,
    ),
    ToolSpec(
        "recompute",
        "Force full recompute",
        "view",
        "Document tools",
        "Recompute document",
        ("doc_name",),
        "Touch all objects, recompute and compare failures.",
        call_summary=(
            "Touch all objects, recompute the entire document and compare failures."
        ),
    ),
    ToolSpec(
        "undo",
        "Undo latest operation",
        "undo_redo",
        "Utility tools",
        "Undo last operation",
        ("doc_name",),
        "Undo the last operation.",
        call_summary=(
            "Undo the latest document operation. Check get_undo_redo_status "
            "first to avoid reverting unrelated work."
        ),
    ),
    ToolSpec(
        "redo",
        "Redo",
        "undo_redo",
        "Utility tools",
        "Redo undone operation",
        ("doc_name",),
        "Redo the last undone operation.",
    ),
    ToolSpec(
        "get_undo_redo_status",
        "Inspect undo and redo history",
        "undo_redo",
        "Utility tools",
        "Get available undo/redo operations",
        ("doc_name",),
        "Get the current undo/redo status.",
    ),
    ToolSpec(
        "cam_get_capabilities",
        "List CAM capabilities",
        "cam",
        "CAM tools",
        (
            "List CAM operation/dressup types, post processors, templates, known "
            "FreeCAD issues"
        ),
        (),
        "List what the CAM workbench offers in the connected FreeCAD.",
    ),
    ToolSpec(
        "cam_list_tool_library",
        "List CAM tool libraries",
        "cam",
        "CAM tools",
        "List tool libraries, tool bits and tool shapes",
        ("library",),
        "List FreeCAD's tool libraries, their tool bits and the tool shapes.",
    ),
    ToolSpec(
        "cam_analyze_model",
        "Analyze CAM model",
        "cam",
        "CAM tools",
        "List model faces and drillable holes to choose Base features",
        ("object_name", "face_types"),
        "List a model's faces and drillable holes, to choose operation Base faces.",
    ),
    ToolSpec(
        "cam_create_job",
        "Create CAM job",
        "cam",
        "CAM tools",
        "Create a CAM job (no dialog), optional template, model offset, stock",
        ("model_objects", "template", "model_offset", "stock"),
        "Create a CAM job with optional template, offset and stock.",
        file_target=("template", "read", "path"),
        call_summary=(
            "Create a CAM job on model clones. Originals remain unchanged. Use a "
            "job_*.json template, omit for preferences or pass an empty string "
            "for none."
        ),
    ),
    ToolSpec(
        "cam_set_stock",
        "Set CAM stock",
        "cam",
        "CAM tools",
        "Replace job stock (from_base margins, box, cylinder) and/or set its material",
        ("kind", "extent_neg", "extent_pos", "size", "material"),
        "Replace a job's stock and/or assign the stock material.",
    ),
    ToolSpec(
        "cam_add_tool_controller",
        "Add CAM tool controller",
        "cam",
        "CAM tools",
        (
            "Add tool bit (library, file or shape); speeds and feeds from its "
            "preset for the stock material, or given"
        ),
        (
            "tool",
            "tool_number",
            "spindle_speed",
            "horiz_feed",
            "vert_feed",
            "feeds_speeds",
            "op_type",
        ),
        "Add a bit and configure feeds and speeds using presets or explicit values.",
        file_target=("tool.bit_file", "read", "path"),
        call_summary=(
            "Specify tool by library_bit, bit_file or shape and parameters. "
            "Explicit feeds and spindle_speed (rpm) override material presets. "
            "Give horiz_feed and vert_feed units, e.g. '800 mm/min'. "
            "Bare feed numbers mean mm/s. Verify settings before machining."
        ),
    ),
    ToolSpec(
        "cam_feeds_speeds",
        "Compare CAM feeds and speeds",
        "cam",
        "CAM tools",
        (
            "Compare tool controllers with FreeCAD's feeds & speeds presets; "
            "optionally apply"
        ),
        ("tool_controllers", "mode", "op_type", "apply"),
        "Compare against presets and optionally apply them.",
        call_summary=(
            "FreeCAD 26.3+ lookup for stock material and tool presets. Set "
            "apply=true to modify controllers. Suggested horizontal and vertical "
            "feeds are in mm/min. Verify settings before machining."
        ),
    ),
    ToolSpec(
        "cam_remove_tool_controller",
        "Remove CAM tool controller",
        "cam",
        "CAM tools",
        "Remove an unused tool controller",
        ("tool_controller",),
        "Remove a tool controller (and its tool bit) that no operation uses.",
        call_summary=("Remove an unused CAM tool controller and its tool bit."),
    ),
    ToolSpec(
        "cam_add_operation",
        "Add CAM operation",
        "cam",
        "CAM tools",
        "Add any CAM operation (Profile, Pocket, Adaptive, Drilling, Helix, ...)",
        ("op_type", "tool_controller", "base", "properties"),
        "Add an operation such as Profile, Pocket or Drilling.",
        call_summary=(
            "Add Profile, Pocket, Drilling or another cam_get_capabilities type. "
            "See cam_describe_type. Specify tool_controller if multiple. Base "
            "entries use object and subelements. Depth values replace "
            "expressions."
        ),
    ),
    ToolSpec(
        "cam_add_dressup",
        "Add CAM dressup",
        "cam",
        "CAM tools",
        "Add a dressup (Tags, Boundary, Dogbone, LeadInOut, RampEntry, ...)",
        ("dressup_type", "base_operation", "properties", "tag_count"),
        "Add a dressup to an operation (or to another dressup).",
        call_summary=(
            "Replace an operation or dressup with Tags, Boundary, Dogbone or "
            "another dressup. Fails and undoes if the base would cut twice."
        ),
    ),
    ToolSpec(
        "cam_describe_type",
        "Describe CAM type",
        "cam",
        "CAM tools",
        "List every option of an operation/dressup type with defaults",
        ("type_name", "kind"),
        "List every option of an operation or dressup type with its defaults.",
    ),
    ToolSpec(
        "cam_get_properties",
        "Read CAM properties",
        "cam",
        "CAM tools",
        "Read all properties of a CAM object with metadata",
        ("object_name", "groups"),
        "Read all properties of a CAM object with their metadata.",
    ),
    ToolSpec(
        "cam_set_properties",
        "Edit CAM properties",
        "cam",
        "CAM tools",
        "Set validated properties/expressions on a CAM object",
        ("object_name", "values", "expressions"),
        "Set properties of any CAM object, with validation.",
        call_summary=(
            "Set validated properties using explicit units (e.g. '800 mm/min') "
            "or expressions. Plain values replace expressions. Read-only "
            "properties are rejected."
        ),
    ),
    ToolSpec(
        "cam_set_operation_order",
        "Reorder CAM operations",
        "cam",
        "CAM tools",
        "Reorder job operations (G-code order)",
        ("order",),
        "Reorder the operations for posting.",
    ),
    ToolSpec(
        "cam_inspect_job",
        "Inspect CAM job",
        "cam",
        "CAM tools",
        "Describe job: stock, tools, operations with path checks",
        ("job_name",),
        "Inspect models, stock, controllers, operations and postprocessor.",
    ),
    ToolSpec(
        "cam_inspect_path",
        "Inspect CAM toolpath",
        "cam",
        "CAM tools",
        "Toolpath summary and warnings of one operation",
        ("object_name", "gcode_lines"),
        "Summarize the toolpath of one operation or dressup.",
        call_summary=(
            "Check tool-center bounds in job coordinates. Review low XY rapid "
            "and incomplete-analysis warnings before using bounds. Path G-code "
            "uses mm and mm/s. The feeds_mm_per_min summary uses mm/min."
        ),
    ),
    ToolSpec(
        "cam_post_process",
        "Post-process CAM G-code",
        "cam",
        "CAM tools",
        "Post-process to G-code without dialogs, write file",
        ("post_processor", "output_file", "use_job_output"),
        "Post-process a job to G-code and optionally write it to a file.",
        aliases=("g-code", "nc"),
        file_target=("output_file", "write", "path"),
        call_summary=(
            "Generate G-code. Simulate before machining. Machine jobs forbid "
            "post_processor and post_args. Job output can overwrite files. "
            "Reviewed writes require explicit output_file and split_files=false. "
            "Set overwrite=true only to replace an existing file."
        ),
    ),
    ToolSpec(
        "cam_export_job_template",
        "Export CAM job template",
        "cam",
        "CAM tools",
        "Save job settings as FreeCAD job_*.json template",
        ("file_path",),
        "Save job settings as a FreeCAD job template.",
        file_target=("file_path", "write", "path"),
        call_summary=("Save settings to a job_*.json template."),
    ),
    ToolSpec(
        "cam_check_job",
        "Check CAM job",
        "cam",
        "CAM tools",
        "FreeCAD job check (Sanity): findings, HTML report",
        ("job_name", "report_file"),
        "Collect job findings with an optional report.",
        file_target=("report_file", "write", "path"),
        call_summary=(
            "Check tool controllers, material, operations and fixtures. Optional "
            "HTML report. Embedded images require GUI."
        ),
    ),
    ToolSpec(
        "cam_simulate",
        "Simulate CAM material removal",
        "cam",
        "CAM tools",
        "Voxel material removal simulation, gouge check",
        ("operations", "resolution", "show_result"),
        "Simulate material removal and check for cuts into the part.",
        file_target=("result_file", "write", "path"),
        call_summary=(
            "Vertical voxel simulation from above. Sampled gouge checks can miss "
            "narrow cuts. Inspect grid_step and inconclusive results. No "
            "collision or holder checks. show_result adds a mesh and hides stock "
            "in the GUI."
        ),
    ),
    ToolSpec(
        "cam_place_model",
        "Place CAM model",
        "cam",
        "CAM tools",
        "Turn/move the part in a job (second setup)",
        ("rotate", "face_up", "origin"),
        "Move or rotate a model in the job for a new setup.",
        call_summary=(
            "Move job clones for another setup and recompute operations. Choose "
            "a face to orient or rotate, not both."
        ),
    ),
    ToolSpec(
        "cam_import_tool_library",
        "Import CAM tool library",
        "cam",
        "CAM tools",
        "Import .fctl or Camotics .json tool library",
        ("file_path", "library_id"),
        "Import .fctl or Camotics JSON with its tool bits.",
        file_target=("file_path", "read", "path"),
        call_summary=(
            "Import FreeCAD .fctl or Camotics .json into the tool store. "
            "LinuxCNC .tbl is export-only. Overwrite replaces matching library "
            "and tool bit IDs."
        ),
    ),
    ToolSpec(
        "cam_export_tool_library",
        "Export CAM tool library",
        "cam",
        "CAM tools",
        "Export tool library as .fctl, .json or .tbl",
        ("library", "file_path"),
        "Choose .fctl, Camotics .json or LinuxCNC .tbl by file extension.",
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_step",
        "Export STEP",
        "export_import",
        "Export tools",
        (
            "Verify STEP geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to STEP format.",
        call_summary=(
            "Export STEP. Select a Body once to include its result. Verify geometry "
            "and nonempty output before replacement. Returns object_count and "
            "size_bytes."
        ),
        aliases=("save as step", "export solid to step file", "stp", "iso 10303"),
        extra_profiles=("manufacturing",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_stl",
        "Export STL",
        "export_import",
        "Export tools",
        (
            "Verify STL geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to STL format.",
        call_summary=(
            "Export STL. Select a Body once to include its result. Verify geometry "
            "and nonempty output before replacement. Returns object_count and "
            "size_bytes."
        ),
        aliases=("3d printing",),
        extra_profiles=("printing",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_3mf",
        "Export 3MF",
        "export_import",
        "Export tools",
        (
            "Verify 3MF geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to 3MF format.",
        call_summary=(
            "Export 3MF. Select a Body once to include its result. Verify geometry "
            "and nonempty output before replacement. Returns object_count and "
            "size_bytes."
        ),
        aliases=("3d printing",),
        extra_profiles=("printing",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_obj",
        "Export OBJ",
        "export_import",
        "Export tools",
        (
            "Verify OBJ geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to OBJ format.",
        call_summary=(
            "Export OBJ. Select a Body once to include its result. Verify geometry "
            "and nonempty output before replacement. Returns object_count and "
            "size_bytes."
        ),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_iges",
        "Export IGES",
        "export_import",
        "Export tools",
        (
            "Verify IGES geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to IGES format.",
        call_summary=(
            "Export IGES. Select a Body once to include its result. Verify geometry "
            "and nonempty output before replacement. Returns object_count and "
            "size_bytes."
        ),
        aliases=("igs",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "import_step",
        "Import STEP",
        "export_import",
        "Export tools",
        "Import STEP file",
        ("file_path",),
        "Import a STEP file into FreeCAD.",
        aliases=("stp",),
        file_target=("file_path", "read", "path"),
    ),
    ToolSpec(
        "import_stl",
        "Import STL",
        "export_import",
        "Export tools",
        "Import STL file",
        ("file_path",),
        "Import an STL file into FreeCAD.",
        extra_profiles=("printing",),
        file_target=("file_path", "read", "path"),
    ),
    ToolSpec(
        "list_macros",
        "List macros",
        "macros",
        "Macro tools",
        "List available macros",
        (),
        "List names, paths, descriptions and system status.",
    ),
    ToolSpec(
        "run_macro",
        "Run a reviewed macro",
        "macros",
        "Macro tools",
        "Execute a macro",
        ("macro_name",),
        "Execute the locally captured version with named arguments.",
        aliases=("run macro script",),
        unsafe=True,
        call_summary=(
            "Run a macro by name without .FCMacro with the FreeCAD user's full "
            "permissions. Review the captured source. Saved approval does not "
            "cover changed arguments or dependencies."
        ),
    ),
    ToolSpec(
        "create_macro",
        "Write a Python macro",
        "macros",
        "Macro tools",
        "Create new macro",
        ("name", "code", "description"),
        "Create a user macro with standard imports.",
        unsafe=True,
        file_target=("name", "write", "macro"),
        call_summary=(
            "Write a user macro with standard imports. Review code before "
            "running it separately."
        ),
    ),
    ToolSpec(
        "read_macro",
        "Read macro source",
        "macros",
        "Macro tools",
        "Read macro source code",
        ("macro_name",),
        "Read a user or system macro without running it.",
        file_target=("macro_name", "read", "macro"),
        read_only_hint=True,
        call_summary=(
            "Read user or system macro source without executing it. Contents may "
            "be sensitive."
        ),
    ),
    ToolSpec(
        "delete_macro",
        "Delete a user macro",
        "macros",
        "Macro tools",
        "Delete a macro",
        ("macro_name",),
        "Delete a user macro. System macros are protected.",
        file_target=("macro_name", "delete", "macro"),
        call_summary=("Delete a user macro permanently. System macros are protected."),
    ),
    ToolSpec(
        "create_macro_from_template",
        "Write a macro from a template",
        "macros",
        "Macro tools",
        "Create macro from predefined template",
        ("name", "template", "description"),
        "Create a new macro from a predefined template.",
        unsafe=True,
        file_target=("name", "write", "macro"),
        call_summary=(
            "Create a user macro from a template such as basic, part or sketch. "
            "Does not execute it."
        ),
    ),
    ToolSpec(
        "list_parts_library",
        "List parts library",
        "parts_library",
        "Utility tools",
        "List parts in library",
        (),
        "List available parts from the FreeCAD parts library.",
    ),
    ToolSpec(
        "insert_part_from_library",
        "Insert part from library",
        "parts_library",
        "Utility tools",
        "Insert part from library",
        ("part_path",),
        "Insert a part from the parts library into the document.",
        file_target=("part_path", "read", "path"),
    ),
    ToolSpec(
        "validate_object",
        "Validate object",
        "validation",
        "Validation tools",
        "Check object health (shape validity, errors, state)",
        ("object_name", "doc_name"),
        "Check the health and validity of a FreeCAD object.",
    ),
    ToolSpec(
        "validate_document",
        "Validate document",
        "validation",
        "Validation tools",
        "Check health of all objects in document",
        ("doc_name",),
        "Check the health of all objects in a FreeCAD document.",
        aliases=(
            "diagnose document",
            "broken references",
            "diagnostics",
        ),
    ),
    ToolSpec(
        "undo_if_invalid",
        "Undo if invalid",
        "validation",
        "Validation tools",
        "Check the document and attempt an undo if invalid",
        ("doc_name",),
        "Attempt to undo the latest operation if the document is invalid.",
        call_summary=(
            "Check document validity and attempt undo if invalid. Verify the "
            "latest undo step belongs to the intended change first."
        ),
    ),
    ToolSpec(
        "safe_execute",
        "Run Python with validation",
        "validation",
        "Validation tools",
        "Run optional reviewed Python with validation and an undo attempt on failure",
        ("code", "doc_name"),
        "Run reviewed Python with optional validation and undo on failure.",
        unsafe=True,
        call_summary=(
            "Python runs with the FreeCAD user's full permissions. Validation "
            "and transaction undo cannot reverse external effects. Return data "
            "via _result_. A lost response may mean execution started. Never "
            "retry blindly."
        ),
    ),
)
TOOLS = MappingProxyType({spec.name: spec for spec in _DEFINITIONS})
if len(TOOLS) != len(_DEFINITIONS):
    raise ValueError("Duplicate FreeCAD tool definition")


def catalog(*, allow_unsafe_code: bool = False) -> tuple[ToolSpec, ...]:
    """Select definitions for a registration mode before any discovery filters."""
    return tuple(
        spec for spec in TOOLS.values() if allow_unsafe_code or not spec.unsafe
    )


def capability_groups() -> dict[str, Any]:
    """Keep the complete resource compatible, including optional tools."""
    return {
        category: {
            "description": description,
            "tools": [
                {
                    "name": spec.name,
                    "description": spec.description,
                    "key_params": list(spec.key_params),
                }
                for spec in TOOLS.values()
                if spec.category == category
            ],
        }
        for category, description in CATEGORY_DESCRIPTIONS.items()
    }


def workflow_steps(*templates: str) -> list[str]:
    """Resolve trusted resource references against default tools only."""
    names = {spec.name: spec.name for spec in catalog()}
    return [step.format_map(names) for step in templates]
