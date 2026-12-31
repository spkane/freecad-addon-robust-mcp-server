"""Shared FreeCAD tool metadata. Typed handlers own signatures and MCP help."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

FileTarget = tuple[str, Literal["read", "write", "delete"], Literal["path", "macro"]]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Describe one handler and its distinct resource and guide presentations."""

    name: str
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
        """Return candidate groupings without changing session availability."""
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
        aliases=("python console",),
        unsafe=True,
    ),
    ToolSpec(
        "get_console_output",
        "execution",
        "Execution tools",
        "Get recent FreeCAD console output for debugging",
        ("lines",),
        "Read the latest lines, oldest first.",
        aliases=("log",),
    ),
    ToolSpec(
        "get_console_log",
        "execution",
        "Execution tools",
        "Alternative console log access",
        ("lines",),
        "Return messages plus lines containing “warning” or “error”.",
    ),
    ToolSpec(
        "get_freecad_version",
        "execution",
        "Execution tools",
        "Get FreeCAD version, build date, Python version",
        (),
        "Get FreeCAD version and build information.",
    ),
    ToolSpec(
        "prepare_operation",
        "execution",
        "Execution tools",
        "Reserve a caller-bound ID before submitting a tool call.",
        ("tool_name", "queue_timeout_ms", "wait_timeout_ms", "retain_result"),
        "Reserve an operation ID before submission.",
    ),
    ToolSpec(
        "get_operation_status",
        "execution",
        "Execution tools",
        "Poll the original ID after timeout or inspect recent outcomes.",
        ("operation_id",),
        "Inspect one operation or the ten most recent operations.",
    ),
    ToolSpec(
        "get_operation_result",
        "execution",
        "Execution tools",
        (
            "Read caller-bound JSON or live execution output after opting in with "
            "retain_result. Check truncated and complete."
        ),
        ("operation_id", "stream", "offset", "limit"),
        "Read one [retained page](#reading-operation-results) without executing again.",
    ),
    ToolSpec(
        "cancel_operation",
        "execution",
        "Execution tools",
        "Withdraw queued work before it starts.",
        ("operation_id",),
        "Cancel queued work before execution starts.",
    ),
    ToolSpec(
        "get_connection_status",
        "execution",
        "Execution tools",
        "Check MCP bridge connection status and latency",
        (),
        "Check connection, mode, version, GUI, latency and [health](#bridge-health).",
        aliases=("bridge health", "ping"),
        extra_profiles=("core",),
    ),
    ToolSpec(
        "get_mcp_server_environment",
        "execution",
        "Execution tools",
        (
            "Get Robust MCP Server environment info (instance_id, OS, hostname, "
            "FreeCAD connection)"
        ),
        (),
        "Identify the server process, OS, Python, environment and connection.",
    ),
    ToolSpec(
        "list_documents",
        "documents",
        "Document tools",
        "List all open FreeCAD documents",
        (),
        "List all open FreeCAD documents.",
    ),
    ToolSpec(
        "get_active_document",
        "documents",
        "Document tools",
        "Get info about currently active document",
        (),
        "Get the currently active FreeCAD document.",
    ),
    ToolSpec(
        "create_document",
        "documents",
        "Document tools",
        "Create a new FreeCAD document",
        ("name",),
        "Create a new FreeCAD document.",
        aliases=("new document",),
    ),
    ToolSpec(
        "open_document",
        "documents",
        "Document tools",
        "Open an existing .FCStd file",
        ("path",),
        "Open an existing FreeCAD document from file.",
        file_target=("path", "read", "path"),
    ),
    ToolSpec(
        "save_document",
        "documents",
        "Document tools",
        "Save document to disk",
        ("doc_name", "path"),
        "Save a FreeCAD document.",
        file_target=("path", "write", "path"),
    ),
    ToolSpec(
        "close_document",
        "documents",
        "Document tools",
        "Close a document",
        ("doc_name",),
        (
            "Close without saving by default. Setting `save_changes=true` requests "
            "a save first."
        ),
        review_save=True,
    ),
    ToolSpec(
        "recompute_document",
        "documents",
        "Document tools",
        "Force recomputation of document features",
        ("doc_name",),
        "Recompute and report errors, references and dependents.",
        aliases=("rebuild", "refresh"),
    ),
    ToolSpec(
        "list_objects",
        "objects",
        "Object tools",
        "List all objects in a document",
        ("doc_name",),
        "List all objects in a FreeCAD document.",
        extra_profiles=("core",),
    ),
    ToolSpec(
        "inspect_object",
        "objects",
        "Object tools",
        "Get detailed info about an object",
        ("object_name", "doc_name"),
        "Read type, properties, links, visibility and available shape data.",
        aliases=("properties",),
        extra_profiles=("core",),
    ),
    ToolSpec(
        "create_object",
        "objects",
        "Object tools",
        "Create generic FreeCAD object by type",
        ("type_id", "name", "properties"),
        "Create an object by FreeCAD type ID.",
    ),
    ToolSpec(
        "create_box",
        "objects",
        "Primitive tools",
        "Create Part::Box primitive",
        ("length", "width", "height"),
        "Create a Part Box primitive.",
        aliases=("cuboid", "block"),
    ),
    ToolSpec(
        "create_cylinder",
        "objects",
        "Primitive tools",
        "Create Part::Cylinder primitive",
        ("radius", "height"),
        "Create a Part Cylinder primitive.",
    ),
    ToolSpec(
        "create_sphere",
        "objects",
        "Primitive tools",
        "Create Part::Sphere primitive",
        ("radius",),
        "Create a Part Sphere primitive.",
    ),
    ToolSpec(
        "create_cone",
        "objects",
        "Primitive tools",
        "Create Part::Cone primitive",
        ("radius1", "radius2", "height"),
        "Use `radius2=0` for a pointed cone.",
    ),
    ToolSpec(
        "create_torus",
        "objects",
        "Primitive tools",
        "Create Part::Torus primitive",
        ("radius1", "radius2"),
        "Create a torus with major and minor radii.",
    ),
    ToolSpec(
        "create_wedge",
        "objects",
        "Primitive tools",
        "Create Part::Wedge primitive",
        ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax"),
        "Create a tapered wedge from two sets of bounds.",
    ),
    ToolSpec(
        "create_helix",
        "objects",
        "Primitive tools",
        "Create Part::Helix primitive",
        ("pitch", "height", "radius"),
        "Create a Part Helix curve.",
    ),
    ToolSpec(
        "create_line",
        "objects",
        "Primitive tools",
        "Create Part::Line (edge between two points)",
        ("point1", "point2"),
        "Create a Part Line (edge) between two points.",
    ),
    ToolSpec(
        "create_plane",
        "objects",
        "Primitive tools",
        "Create Part::Plane (rectangular face)",
        ("length", "width"),
        "Create a Part Plane (flat rectangular face).",
    ),
    ToolSpec(
        "create_ellipse",
        "objects",
        "Primitive tools",
        "Create Part ellipse (2D shape)",
        ("major_radius", "minor_radius"),
        "Create a Part Ellipse curve.",
    ),
    ToolSpec(
        "create_prism",
        "objects",
        "Primitive tools",
        "Create Part::Prism (extruded polygon)",
        ("polygon_sides", "circumradius", "height", "name"),
        "Create a Part Prism (extruded regular polygon).",
    ),
    ToolSpec(
        "create_regular_polygon",
        "objects",
        "Primitive tools",
        "Create regular polygon face",
        ("polygon_sides", "circumradius", "name"),
        "Create a Part Regular Polygon (2D wire).",
    ),
    ToolSpec(
        "boolean_operation",
        "objects",
        "Part workbench tools",
        (
            "Verified union, cut or intersection. Reject empty results and missed "
            "solid cuts. Check solid_count and volume"
        ),
        ("operation", "object1_name", "object2_name", "result_name"),
        "Use `fuse`, `cut` (second from first) or `common`.",
        aliases=("union", "difference", "intersection", "cut"),
    ),
    ToolSpec(
        "fuse_all",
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
        "objects",
        "Part workbench tools",
        "Create hollow shell from solid",
        ("object_name", "thickness", "faces_to_remove", "result_name"),
        "Remove named faces or try the largest face if omitted.",
    ),
    ToolSpec(
        "offset_3d",
        "objects",
        "Part workbench tools",
        "Offset object surface by distance",
        ("object_name", "offset"),
        "Create a 3D offset of a shape.",
    ),
    ToolSpec(
        "slice_shape",
        "objects",
        "Part workbench tools",
        "Slice object with a plane",
        ("object_name", "plane_point", "plane_normal", "result_name"),
        "Slice a shape with a plane, returning the cross-section.",
    ),
    ToolSpec(
        "section_shape",
        "objects",
        "Part workbench tools",
        "Get 2D section where plane intersects object",
        ("object_name", "plane"),
        "Create a cross-section of a shape at a standard plane.",
    ),
    ToolSpec(
        "make_compound",
        "objects",
        "Part workbench tools",
        "Group objects into a compound",
        ("object_names",),
        "Combine multiple shapes into a single compound.",
    ),
    ToolSpec(
        "explode_compound",
        "objects",
        "Part workbench tools",
        "Split compound into individual objects",
        ("object_name",),
        "Separate a compound into individual shape objects.",
    ),
    ToolSpec(
        "make_wire",
        "objects",
        "Part workbench tools",
        "Create wire from edges/curves",
        ("points", "closed", "name"),
        "Create a wire (polyline) from a list of points.",
    ),
    ToolSpec(
        "make_face",
        "objects",
        "Part workbench tools",
        "Create face from wire",
        ("object_name", "result_name"),
        "Create a face from a closed wire.",
    ),
    ToolSpec(
        "extrude_shape",
        "objects",
        "Part workbench tools",
        "Extrude shape along vector",
        ("object_name", "direction", "result_name"),
        "Extrude a wire or face along a direction vector.",
        aliases=("part extrude",),
    ),
    ToolSpec(
        "revolve_shape",
        "objects",
        "Part workbench tools",
        "Revolve shape around axis",
        ("object_name", "axis_point", "axis_direction", "angle", "result_name"),
        "Revolve a wire or face around an axis.",
    ),
    ToolSpec(
        "part_loft",
        "objects",
        "Part workbench tools",
        "Create Part loft between shapes",
        ("profile_names", "solid", "ruled", "closed", "result_name"),
        "Create a loft (transition shape) between multiple profiles.",
    ),
    ToolSpec(
        "part_sweep",
        "objects",
        "Part workbench tools",
        "Sweep profile along path",
        ("profile_name", "spine_name", "solid", "frenet", "result_name"),
        "Sweep a profile along a spine path.",
    ),
    ToolSpec(
        "edit_object",
        "objects",
        "Object tools",
        "Modify object properties",
        ("object_name", "properties"),
        "Edit properties together and return their stored values.",
        aliases=("set property",),
    ),
    ToolSpec(
        "delete_object",
        "objects",
        "Object tools",
        "Delete an object",
        ("object_name",),
        "Delete an object from a FreeCAD document.",
    ),
    ToolSpec(
        "set_placement",
        "objects",
        "Object tools",
        "Set object position and rotation",
        ("object_name", "position", "rotation"),
        "Set position [x, y, z] and rotation [yaw, pitch, roll] in degrees.",
    ),
    ToolSpec(
        "scale_object",
        "objects",
        "Object tools",
        "Scale an object by a factor",
        ("object_name", "scale", "result_name"),
        "Create a scaled copy using a factor or three axis factors.",
    ),
    ToolSpec(
        "rotate_object",
        "objects",
        "Object tools",
        "Rotate object around an axis",
        ("object_name", "axis", "angle"),
        "Rotate an object around an axis.",
    ),
    ToolSpec(
        "copy_object",
        "objects",
        "Object tools",
        "Create a copy of an object",
        ("object_name",),
        "Create a copy of an object.",
    ),
    ToolSpec(
        "mirror_object",
        "objects",
        "Object tools",
        "Mirror object across a plane",
        ("object_name", "plane"),
        "Mirror an object across a plane.",
    ),
    ToolSpec(
        "get_selection",
        "selection",
        "Object tools",
        "Get currently selected objects",
        ("doc_name",),
        "Get the current selection in FreeCAD.",
        gui=True,
    ),
    ToolSpec(
        "set_selection",
        "selection",
        "Object tools",
        "Select specific objects",
        ("object_names",),
        "Set the selection in FreeCAD.",
        gui=True,
    ),
    ToolSpec(
        "clear_selection",
        "selection",
        "Object tools",
        "Clear current selection",
        (),
        "Clear the current selection in FreeCAD.",
        gui=True,
    ),
    ToolSpec(
        "create_partdesign_body",
        "partdesign",
        "PartDesign tools",
        "Create a PartDesign::Body container",
        ("name",),
        "Create a container for PartDesign features.",
        aliases=("new body",),
    ),
    ToolSpec(
        "create_sketch",
        "partdesign",
        "PartDesign tools",
        (
            "Verify sketch support by body plane role, internal name or label "
            "unique across the document, or planar tip FaceN. Check attached_to, "
            "world origin and normal"
        ),
        ("body_name", "plane"),
        "Create a standalone sketch or attach it to a body.",
    ),
    ToolSpec(
        "add_sketch_rectangle",
        "partdesign",
        "Sketcher geometry tools",
        "Add rectangle to sketch",
        ("sketch_name", "x", "y", "width", "height"),
        "Add a rectangle to a sketch.",
        aliases=("rectangle profile",),
    ),
    ToolSpec(
        "add_sketch_circle",
        "partdesign",
        "Sketcher geometry tools",
        "Add circle to sketch",
        ("sketch_name", "center_x", "center_y", "radius"),
        "Add a circle to a sketch.",
    ),
    ToolSpec(
        "add_sketch_line",
        "partdesign",
        "Sketcher geometry tools",
        "Add line to sketch",
        ("sketch_name", "x1", "y1", "x2", "y2"),
        "Add a line to a sketch.",
    ),
    ToolSpec(
        "add_sketch_arc",
        "partdesign",
        "Sketcher geometry tools",
        "Add arc to sketch",
        ("sketch_name", "center_x", "center_y", "radius", "start_angle", "end_angle"),
        "Add an arc to a sketch.",
    ),
    ToolSpec(
        "add_sketch_point",
        "partdesign",
        "Sketcher geometry tools",
        "Add a reference point to a sketch",
        ("sketch_name", "x", "y"),
        "Add a point to a sketch.",
    ),
    ToolSpec(
        "add_sketch_ellipse",
        "partdesign",
        "Sketcher geometry tools",
        "Add ellipse to sketch",
        ("sketch_name", "center_x", "center_y", "major_radius", "minor_radius"),
        "Add an ellipse to a sketch.",
    ),
    ToolSpec(
        "add_sketch_arc_ellipse",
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
    ),
    ToolSpec(
        "add_sketch_polygon",
        "partdesign",
        "Sketcher geometry tools",
        "Add regular polygon to sketch",
        ("sketch_name", "center_x", "center_y", "sides", "radius"),
        "Add a regular polygon to a sketch.",
    ),
    ToolSpec(
        "add_sketch_slot",
        "partdesign",
        "Sketcher geometry tools",
        "Add slot (rounded rectangle) to sketch",
        ("sketch_name", "center1_x", "center1_y", "center2_x", "center2_y", "radius"),
        "Draw a slot between two centers.",
    ),
    ToolSpec(
        "add_sketch_bspline",
        "partdesign",
        "Sketcher geometry tools",
        "Add B-spline curve to sketch",
        ("sketch_name", "points"),
        "Add a B-spline curve to a sketch.",
    ),
    ToolSpec(
        "pad_sketch",
        "partdesign",
        "PartDesign tools",
        "Extrude sketch (additive)",
        ("sketch_name", "length", "symmetric"),
        "Create a Pad (extrusion) from a sketch.",
        aliases=("additive extrusion", "partdesign pad"),
    ),
    ToolSpec(
        "pocket_sketch",
        "partdesign",
        "PartDesign tools",
        "Cut using sketch (subtractive)",
        ("sketch_name", "length", "symmetric"),
        "Create a Pocket (cut extrusion) from a sketch.",
        aliases=("subtractive extrusion", "cutout"),
    ),
    ToolSpec(
        "revolution_sketch",
        "partdesign",
        "PartDesign tools",
        "Revolve sketch around axis",
        ("sketch_name", "axis", "angle", "symmetric"),
        "Create a Revolution (rotational extrusion) from a sketch.",
    ),
    ToolSpec(
        "groove_sketch",
        "partdesign",
        "PartDesign tools",
        "Cut by revolving sketch (subtractive revolve)",
        ("sketch_name", "axis", "angle", "symmetric"),
        "Create a Groove (subtractive revolution) from a sketch.",
    ),
    ToolSpec(
        "loft_sketches",
        "partdesign",
        "PartDesign tools",
        "Create additive loft between sketches",
        ("sketch_names",),
        "Create a Loft (additive) through multiple sketches.",
    ),
    ToolSpec(
        "subtractive_loft",
        "partdesign",
        "PartDesign tools",
        "Create subtractive loft between sketches",
        ("sketch_names",),
        "Create a subtractive loft (cut) through multiple sketches.",
    ),
    ToolSpec(
        "sweep_sketch",
        "partdesign",
        "PartDesign tools",
        "Additive sweep sketch along path",
        ("profile_sketch", "spine_sketch"),
        "Create a Sweep (additive) along a spine path.",
    ),
    ToolSpec(
        "subtractive_pipe",
        "partdesign",
        "PartDesign tools",
        "Subtractive sweep sketch along path",
        ("profile_sketch", "spine_sketch"),
        "Create a subtractive pipe (sweep cut) along a spine path.",
    ),
    ToolSpec(
        "create_hole",
        "partdesign",
        "PartDesign tools",
        "Create a Hole feature. Use sketch circles for FreeCAD 1.0.2.",
        ("sketch_name", "diameter", "depth"),
        "Create a Hole feature with optional threading.",
    ),
    ToolSpec(
        "fillet_edges",
        "partdesign",
        "PartDesign tools",
        "Fillet Part or current Body Tip edges. Verify solid_count and volume",
        ("object_name", "radius", "edges"),
        "Round selected edges such as `Edge1`.",
        aliases=("round edges",),
    ),
    ToolSpec(
        "chamfer_edges",
        "partdesign",
        "PartDesign tools",
        "Chamfer Part or current Body Tip edges. Verify solid_count and volume",
        ("object_name", "size", "edges"),
        "Bevel selected edges.",
        aliases=("bevel",),
    ),
    ToolSpec(
        "draft_feature",
        "partdesign",
        "PartDesign tools",
        "Add draft angle to faces",
        ("object_name", "angle", "faces"),
        "Add draft angle to faces of an object.",
    ),
    ToolSpec(
        "thickness_feature",
        "partdesign",
        "PartDesign tools",
        "Shell solid to hollow with thickness",
        ("object_name", "thickness", "faces_to_remove"),
        "Create a thickness (shell) feature in PartDesign.",
    ),
    ToolSpec(
        "create_datum_plane",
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
        "partdesign",
        "PartDesign tools",
        "Create reference line/axis",
        ("body_name",),
        "Create a datum line (axis) in a PartDesign body.",
    ),
    ToolSpec(
        "create_datum_point",
        "partdesign",
        "PartDesign tools",
        "Create reference point",
        ("body_name",),
        "Create a datum point in a PartDesign body.",
    ),
    ToolSpec(
        "linear_pattern",
        "patterns",
        "PartDesign tools",
        "Create linear pattern",
        ("feature_name", "direction", "occurrences", "length"),
        "Create a Linear Pattern from a PartDesign feature.",
    ),
    ToolSpec(
        "polar_pattern",
        "patterns",
        "PartDesign tools",
        "Create circular/polar pattern",
        ("feature_name", "axis", "occurrences", "angle"),
        "Create a Polar (circular) Pattern from a PartDesign feature.",
    ),
    ToolSpec(
        "mirrored_feature",
        "patterns",
        "PartDesign tools",
        "Mirror feature across plane",
        ("feature_name", "plane"),
        "Create a Mirrored feature from a PartDesign feature.",
    ),
    ToolSpec(
        "spreadsheet_create",
        "spreadsheet",
        "Spreadsheet tools",
        "Create a new Spreadsheet object",
        ("name", "doc_name"),
        "Create a new Spreadsheet object.",
    ),
    ToolSpec(
        "spreadsheet_set_cell",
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
        "spreadsheet",
        "Spreadsheet tools",
        "Assign an alias to a cell address and verify both lookups",
        ("spreadsheet_name", "cell", "alias"),
        "Set an alias for a cell in a spreadsheet.",
        aliases=("named cell",),
    ),
    ToolSpec(
        "spreadsheet_get_aliases",
        "spreadsheet",
        "Spreadsheet tools",
        "Map aliases to used cell addresses. Lookup errors fail the call",
        ("spreadsheet_name",),
        "Get all aliases defined in a spreadsheet.",
    ),
    ToolSpec(
        "spreadsheet_clear_cell",
        "spreadsheet",
        "Spreadsheet tools",
        "Clear content and alias by address or existing alias",
        ("spreadsheet_name", "cell"),
        "Clear a cell and its alias.",
    ),
    ToolSpec(
        "spreadsheet_bind_property",
        "spreadsheet",
        "Spreadsheet tools",
        "Bind object property to spreadsheet cell",
        ("spreadsheet_name", "alias", "target_object", "target_property"),
        "Drive a property from an alias using a FreeCAD expression.",
    ),
    ToolSpec(
        "spreadsheet_get_cell_range",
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
        "spreadsheet",
        "Spreadsheet tools",
        "Import CSV data into spreadsheet",
        ("spreadsheet_name", "file_path"),
        "Import data from a CSV file into a spreadsheet.",
        file_target=("file_path", "read", "path"),
    ),
    ToolSpec(
        "spreadsheet_export_csv",
        "spreadsheet",
        "Spreadsheet tools",
        "Export spreadsheet to CSV file",
        ("spreadsheet_name", "file_path"),
        "Export spreadsheet data to a CSV file.",
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "draft_shapestring",
        "draft",
        "Draft tools",
        "Create 3D text geometry from string and font",
        ("text", "font_path", "size", "position"),
        "Create a ShapeString (3D text geometry) using Draft workbench.",
        file_target=("font_path", "read", "path"),
    ),
    ToolSpec(
        "draft_list_fonts",
        "draft",
        "Draft tools",
        "List available system fonts for ShapeString",
        (),
        "List available font files on the system.",
    ),
    ToolSpec(
        "draft_shapestring_to_sketch",
        "draft",
        "Draft tools",
        "Convert ShapeString to Sketch for PartDesign",
        ("shapestring_name", "body_name", "plane"),
        "Convert a ShapeString to a Sketch for use with PartDesign.",
    ),
    ToolSpec(
        "draft_shapestring_to_face",
        "draft",
        "Draft tools",
        "Convert ShapeString to Face for boolean ops",
        ("shapestring_name",),
        "Convert text outlines to a face for Part operations.",
    ),
    ToolSpec(
        "draft_text_on_surface",
        "draft",
        "Draft tools",
        "Emboss or engrave text on a surface",
        ("text", "target_face", "target_object", "depth", "operation"),
        "Engrave or emboss text on the selected face.",
        file_target=("font_path", "read", "path"),
    ),
    ToolSpec(
        "draft_extrude_shapestring",
        "draft",
        "Draft tools",
        "Extrude ShapeString to create 3D solid text",
        ("shapestring_name", "height", "direction"),
        "Extrude a ShapeString to create a 3D solid text object.",
    ),
    ToolSpec(
        "add_sketch_constraint",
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
    ),
    ToolSpec(
        "constrain_horizontal",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make line horizontal",
        ("sketch_name", "geometry_index"),
        "Constrain a line to be horizontal.",
    ),
    ToolSpec(
        "constrain_vertical",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make line vertical",
        ("sketch_name", "geometry_index"),
        "Constrain a line to be vertical.",
    ),
    ToolSpec(
        "constrain_coincident",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make two points coincident",
        ("sketch_name", "geometry1", "point1", "geometry2", "point2"),
        "Constrain two points to be coincident (same location).",
    ),
    ToolSpec(
        "constrain_parallel",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make lines parallel",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two lines to be parallel.",
    ),
    ToolSpec(
        "constrain_perpendicular",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make lines perpendicular",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two lines to be perpendicular.",
    ),
    ToolSpec(
        "constrain_tangent",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make curves tangent",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two curves to be tangent.",
    ),
    ToolSpec(
        "constrain_equal",
        "sketcher_constraints",
        "Sketcher constraints",
        "Make lengths/radii equal",
        ("sketch_name", "geometry1", "geometry2"),
        "Constrain two elements to have equal size (length or radius).",
    ),
    ToolSpec(
        "constrain_distance",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set distance between elements",
        ("sketch_name", "geometry1", "distance", "point1", "geometry2", "point2"),
        "Add a distance constraint.",
    ),
    ToolSpec(
        "constrain_distance_x",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set horizontal distance",
        ("sketch_name", "geometry", "point", "distance"),
        "Constrain horizontal distance from origin or between points.",
    ),
    ToolSpec(
        "constrain_distance_y",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set vertical distance",
        ("sketch_name", "geometry", "point", "distance"),
        "Constrain vertical distance from origin or between points.",
    ),
    ToolSpec(
        "constrain_radius",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set circle/arc radius",
        ("sketch_name", "geometry_index", "radius"),
        "Constrain the radius of a circle or arc.",
    ),
    ToolSpec(
        "constrain_angle",
        "sketcher_constraints",
        "Sketcher constraints",
        "Set angle between lines",
        ("sketch_name", "geometry1", "angle", "geometry2"),
        "Constrain angle of a line or between two lines.",
    ),
    ToolSpec(
        "constrain_fix",
        "sketcher_constraints",
        "Sketcher constraints",
        "Fix point at location",
        ("sketch_name", "geometry_index", "point_index"),
        "Fix (lock) a point or geometry in place.",
    ),
    ToolSpec(
        "add_external_geometry",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Reference external geometry in sketch",
        ("sketch_name", "object_name", "element"),
        "Reference a subelement such as `Edge1` on another object.",
    ),
    ToolSpec(
        "delete_sketch_geometry",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Delete geometry from sketch",
        ("sketch_name", "geometry_index"),
        "Delete a geometry element from a sketch.",
    ),
    ToolSpec(
        "delete_sketch_constraint",
        "sketcher_constraints",
        "Sketcher constraints",
        "Delete constraint from sketch",
        ("sketch_name", "constraint_index"),
        "Delete a constraint from a sketch.",
    ),
    ToolSpec(
        "get_sketch_info",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Get sketch geometry and constraint info",
        ("sketch_name",),
        "Read geometry and constraint counts, degrees of freedom and state.",
    ),
    ToolSpec(
        "toggle_construction",
        "sketcher_constraints",
        "Sketcher geometry tools",
        "Toggle geometry construction mode",
        ("sketch_name", "geometry_index"),
        "Toggle construction mode for a sketch geometry.",
    ),
    ToolSpec(
        "get_screenshot",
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
        "view",
        "View tools",
        "Inspect the 3D view as an MCP image (GUI only)",
        ("view_angle", "width", "height", "doc_name"),
        "Return an image block and metadata for an image-capable client.",
        gui=True,
    ),
    ToolSpec(
        "set_view_angle",
        "view",
        "View tools",
        "Set camera to standard views",
        ("view_angle",),
        "Set the 3D view angle.",
        gui=True,
    ),
    ToolSpec(
        "fit_all",
        "view",
        "View tools",
        "Zoom to fit all objects",
        (),
        "Fit all objects in the current view.",
        gui=True,
    ),
    ToolSpec(
        "zoom_in",
        "view",
        "View tools",
        "Zoom in",
        ("factor",),
        "Zoom in the 3D view.",
        gui=True,
    ),
    ToolSpec(
        "zoom_out",
        "view",
        "View tools",
        "Zoom out",
        ("factor",),
        "Zoom out the 3D view.",
        gui=True,
    ),
    ToolSpec(
        "set_camera_position",
        "view",
        "View tools",
        "Set exact camera position and orientation",
        ("position", "look_at"),
        "Set the camera position and orientation.",
        gui=True,
    ),
    ToolSpec(
        "set_object_visibility",
        "view",
        "View tools",
        "Show/hide objects (GUI only)",
        ("object_name", "visible"),
        "Show or hide the object.",
        gui=True,
    ),
    ToolSpec(
        "set_display_mode",
        "view",
        "View tools",
        "Set display mode (wireframe, shaded)",
        ("object_name", "mode"),
        "Set the display mode of a FreeCAD object.",
        gui=True,
    ),
    ToolSpec(
        "set_object_color",
        "view",
        "View tools",
        "Change object color (GUI only)",
        ("object_name", "color"),
        "Set the color of a FreeCAD object.",
        gui=True,
    ),
    ToolSpec(
        "list_workbenches",
        "view",
        "View tools",
        "List available workbenches",
        (),
        "List all available FreeCAD workbenches.",
    ),
    ToolSpec(
        "activate_workbench",
        "view",
        "View tools",
        "Switch workbench",
        ("workbench_name",),
        "Activate a FreeCAD workbench.",
        gui=True,
    ),
    ToolSpec(
        "recompute",
        "view",
        "Document tools",
        "Recompute document",
        ("doc_name",),
        "Touch all objects, recompute and compare failures.",
    ),
    ToolSpec(
        "undo",
        "undo_redo",
        "Utility tools",
        "Undo last operation",
        ("doc_name",),
        "Undo the last operation.",
    ),
    ToolSpec(
        "redo",
        "undo_redo",
        "Utility tools",
        "Redo undone operation",
        ("doc_name",),
        "Redo the last undone operation.",
    ),
    ToolSpec(
        "get_undo_redo_status",
        "undo_redo",
        "Utility tools",
        "Get available undo/redo operations",
        ("doc_name",),
        "Get the current undo/redo status.",
    ),
    ToolSpec(
        "cam_get_capabilities",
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
        "cam",
        "CAM tools",
        "List tool libraries, tool bits and tool shapes",
        ("library",),
        "List FreeCAD's tool libraries, their tool bits and the tool shapes.",
    ),
    ToolSpec(
        "cam_analyze_model",
        "cam",
        "CAM tools",
        "List model faces and drillable holes to choose Base features",
        ("object_name", "face_types"),
        "List a model's faces and drillable holes, to choose operation Base faces.",
    ),
    ToolSpec(
        "cam_create_job",
        "cam",
        "CAM tools",
        "Create a CAM job (no dialog), optional template, model offset, stock",
        ("model_objects", "template", "model_offset", "stock"),
        "Create a CAM job with optional template, offset and stock.",
        file_target=("template", "read", "path"),
    ),
    ToolSpec(
        "cam_set_stock",
        "cam",
        "CAM tools",
        "Replace job stock (from_base margins, box, cylinder) and/or set its material",
        ("kind", "extent_neg", "extent_pos", "size", "material"),
        "Replace a job's stock and/or assign the stock material.",
    ),
    ToolSpec(
        "cam_add_tool_controller",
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
    ),
    ToolSpec(
        "cam_feeds_speeds",
        "cam",
        "CAM tools",
        (
            "Compare tool controllers with FreeCAD's feeds & speeds presets; "
            "optionally apply"
        ),
        ("tool_controllers", "mode", "op_type", "apply"),
        "Compare against presets and optionally apply them.",
    ),
    ToolSpec(
        "cam_remove_tool_controller",
        "cam",
        "CAM tools",
        "Remove an unused tool controller",
        ("tool_controller",),
        "Remove a tool controller (and its tool bit) that no operation uses.",
    ),
    ToolSpec(
        "cam_add_operation",
        "cam",
        "CAM tools",
        "Add any CAM operation (Profile, Pocket, Adaptive, Drilling, Helix, ...)",
        ("op_type", "tool_controller", "base", "properties"),
        "Add an operation such as Profile, Pocket or Drilling.",
    ),
    ToolSpec(
        "cam_add_dressup",
        "cam",
        "CAM tools",
        "Add a dressup (Tags, Boundary, Dogbone, LeadInOut, RampEntry, ...)",
        ("dressup_type", "base_operation", "properties", "tag_count"),
        "Add a dressup to an operation (or to another dressup).",
    ),
    ToolSpec(
        "cam_describe_type",
        "cam",
        "CAM tools",
        "List every option of an operation/dressup type with defaults",
        ("type_name", "kind"),
        "List every option of an operation or dressup type with its defaults.",
    ),
    ToolSpec(
        "cam_get_properties",
        "cam",
        "CAM tools",
        "Read all properties of a CAM object with metadata",
        ("object_name", "groups"),
        "Read all properties of a CAM object with their metadata.",
    ),
    ToolSpec(
        "cam_set_properties",
        "cam",
        "CAM tools",
        "Set validated properties/expressions on a CAM object",
        ("object_name", "values", "expressions"),
        "Set properties of any CAM object, with validation.",
    ),
    ToolSpec(
        "cam_set_operation_order",
        "cam",
        "CAM tools",
        "Reorder job operations (G-code order)",
        ("order",),
        "Reorder the operations for posting.",
    ),
    ToolSpec(
        "cam_inspect_job",
        "cam",
        "CAM tools",
        "Describe job: stock, tools, operations with path checks",
        ("job_name",),
        "Inspect models, stock, controllers, operations and postprocessor.",
    ),
    ToolSpec(
        "cam_inspect_path",
        "cam",
        "CAM tools",
        "Toolpath summary and warnings of one operation",
        ("object_name", "gcode_lines"),
        "Summarize the toolpath of one operation or dressup.",
    ),
    ToolSpec(
        "cam_post_process",
        "cam",
        "CAM tools",
        "Post-process to G-code without dialogs, write file",
        ("post_processor", "output_file", "use_job_output"),
        "Post-process a job to G-code and optionally write it to a file.",
        aliases=("g-code", "nc"),
        file_target=("output_file", "write", "path"),
    ),
    ToolSpec(
        "cam_export_job_template",
        "cam",
        "CAM tools",
        "Save job settings as FreeCAD job_*.json template",
        ("file_path",),
        "Save job settings as a FreeCAD job template.",
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "cam_check_job",
        "cam",
        "CAM tools",
        "FreeCAD job check (Sanity): findings, HTML report",
        ("job_name", "report_file"),
        "Collect job findings with an optional report.",
        file_target=("report_file", "write", "path"),
    ),
    ToolSpec(
        "cam_simulate",
        "cam",
        "CAM tools",
        "Voxel material removal simulation, gouge check",
        ("operations", "resolution", "show_result"),
        "Simulate material removal and check for cuts into the part.",
        file_target=("result_file", "write", "path"),
    ),
    ToolSpec(
        "cam_place_model",
        "cam",
        "CAM tools",
        "Turn/move the part in a job (second setup)",
        ("rotate", "face_up", "origin"),
        "Move or rotate a model in the job for a new setup.",
    ),
    ToolSpec(
        "cam_import_tool_library",
        "cam",
        "CAM tools",
        "Import .fctl or Camotics .json tool library",
        ("file_path", "library_id"),
        "Import .fctl or Camotics JSON with its tool bits.",
        file_target=("file_path", "read", "path"),
    ),
    ToolSpec(
        "cam_export_tool_library",
        "cam",
        "CAM tools",
        "Export tool library as .fctl, .json or .tbl",
        ("library", "file_path"),
        "Choose .fctl, Camotics .json or LinuxCNC .tbl by file extension.",
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_step",
        "export_import",
        "Export tools",
        (
            "Verify STEP geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to STEP format.",
        aliases=("stp", "iso 10303"),
        extra_profiles=("manufacturing",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_stl",
        "export_import",
        "Export tools",
        (
            "Verify STL geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to STL format.",
        aliases=("3d printing",),
        extra_profiles=("printing",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_3mf",
        "export_import",
        "Export tools",
        (
            "Verify 3MF geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to 3MF format.",
        aliases=("3d printing",),
        extra_profiles=("printing",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_obj",
        "export_import",
        "Export tools",
        (
            "Verify OBJ geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to OBJ format.",
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "export_iges",
        "export_import",
        "Export tools",
        (
            "Verify IGES geometry and nonempty output before replacement. Return "
            "object_count and size_bytes."
        ),
        ("object_names", "file_path"),
        "Export objects to IGES format.",
        aliases=("igs",),
        file_target=("file_path", "write", "path"),
    ),
    ToolSpec(
        "import_step",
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
        "macros",
        "Macro tools",
        "List available macros",
        (),
        "List names, paths, descriptions and system status.",
    ),
    ToolSpec(
        "run_macro",
        "macros",
        "Macro tools",
        "Execute a macro",
        ("macro_name",),
        "Execute the locally captured version with named arguments.",
        unsafe=True,
    ),
    ToolSpec(
        "create_macro",
        "macros",
        "Macro tools",
        "Create new macro",
        ("name", "code", "description"),
        "Create a user macro with standard imports.",
        unsafe=True,
        file_target=("name", "write", "macro"),
    ),
    ToolSpec(
        "read_macro",
        "macros",
        "Macro tools",
        "Read macro source code",
        ("macro_name",),
        "Read a user or system macro without running it.",
        file_target=("macro_name", "read", "macro"),
        read_only_hint=True,
    ),
    ToolSpec(
        "delete_macro",
        "macros",
        "Macro tools",
        "Delete a macro",
        ("macro_name",),
        "Delete a user macro. System macros are protected.",
        file_target=("macro_name", "delete", "macro"),
    ),
    ToolSpec(
        "create_macro_from_template",
        "macros",
        "Macro tools",
        "Create macro from predefined template",
        ("name", "template", "description"),
        "Create a new macro from a predefined template.",
        unsafe=True,
        file_target=("name", "write", "macro"),
    ),
    ToolSpec(
        "list_parts_library",
        "parts_library",
        "Utility tools",
        "List parts in library",
        (),
        "List available parts from the FreeCAD parts library.",
    ),
    ToolSpec(
        "insert_part_from_library",
        "parts_library",
        "Utility tools",
        "Insert part from library",
        ("part_path",),
        "Insert a part from the parts library into the document.",
        file_target=("part_path", "read", "path"),
    ),
    ToolSpec(
        "validate_object",
        "validation",
        "Validation tools",
        "Check object health (shape validity, errors, state)",
        ("object_name", "doc_name"),
        "Check the health and validity of a FreeCAD object.",
    ),
    ToolSpec(
        "validate_document",
        "validation",
        "Validation tools",
        "Check health of all objects in document",
        ("doc_name",),
        "Check the health of all objects in a FreeCAD document.",
        aliases=("diagnostics",),
    ),
    ToolSpec(
        "undo_if_invalid",
        "validation",
        "Validation tools",
        "Check the document and attempt an undo if invalid",
        ("doc_name",),
        "Attempt to undo the latest operation if the document is invalid.",
    ),
    ToolSpec(
        "safe_execute",
        "validation",
        "Validation tools",
        "Run optional reviewed Python with validation and an undo attempt on failure",
        ("code", "doc_name"),
        "Run reviewed Python with optional validation and undo on failure.",
        unsafe=True,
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
