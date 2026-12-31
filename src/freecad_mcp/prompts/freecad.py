"""FreeCAD Robust MCP prompts for common CAD tasks.

MCP clients request these instructions for session setup, modeling,
import, export, validation, macro development and troubleshooting.
See docs/guide/resources.md for names and arguments.
"""

from typing import Any

_OPERATIONS = """When tracking is available, call `prepare_operation(tool_name=...)`
before a change. Submit the tool once with the returned `operation_id` in
`tools/call` metadata `_meta["freecad-mcp.org/operationId"]`. Normal approvals
still apply. Use `get_operation_status(operation_id=...)` from the same caller.
After a timeout, poll the original ID without resubmitting. A late
`dispatch_state` describes one dispatch. Check the overall `state` and
inspect the document if it remains unknown.
For sensitive output, leave retention off unless needed. Set `retain_result=true`
at reservation to use `get_operation_result`. Follow `next_offset` until complete
and fully read. Never parse truncated JSON. Python and macro output can be
read during execution via `stdout` or `stderr`.
Only the first queued dispatch can be cancelled with `cancel_operation`.
Require `cancelled` as confirmation. Inspect the document before retrying
an unknown or expired operation."""

_UNDO = """Check `get_undo_redo_status()` before using `undo()` or `redo()`.
Finish open transactions in all documents before editing objects, building
profiles, applying Booleans, fillets or chamfers, or calling `pad_sketch`
or `pocket_sketch`. Check `committed` before
using a feature name. A missed Pocket is rolled back.
Booleans, fillets and chamfers reject empty results. Check `solid_count`
and `volume` before relying on a solid.
For `edit_object`, check the returned `properties` in FreeCAD units.
Preserve driving expressions
unless explicitly asked to replace them. A write can clear redo history.
Only recorded document transactions can be undone. A failed operation may
already have rolled back. Verify the latest change before undoing it.
Undo cannot reverse file writes or other external effects."""

_EXECUTION = """Check `tools/list` first. The server hides Python execution and macro
creation and execution unless started with `FREECAD_ALLOW_UNSAFE_CODE=true`.
Running code or macros requires a compatible GUI/socket bridge and local
review by default. Code runs with the FreeCAD user's permissions."""

_FILE_REVIEW = """Paths refer to the FreeCAD host. File review requires a compatible
GUI/socket bridge by default. Check the target and any overwrite before approval."""


def register_prompts(mcp: Any, get_bridge: Any) -> None:  # noqa: ARG001
    """Register FreeCAD prompts with the Robust MCP Server.

    Args:
        mcp: The MCPServer instance.
        get_bridge: Async function to get the active bridge (unused but kept
            for interface consistency with other register functions).
    """
    # =========================================================================
    # Session initialization prompt
    # =========================================================================

    @mcp.prompt()
    async def freecad_startup() -> str:
        """Essential startup guidance for AI assistants.

        **RECOMMENDED**: Configure your MCP client to automatically invoke
        this prompt when connecting to the FreeCAD MCP server. This provides
        critical context for reliable FreeCAD operations.

        This prompt provides:
        - Session initialization checklist
        - Critical patterns to follow
        - Version compatibility notes
        - Quick reference for common operations

        Returns:
            Essential startup guidance for FreeCAD MCP sessions.

        Example:
            Invoke via MCP prompt mechanism::

                # In an MCP client
                guidance = await mcp.get_prompt("freecad_startup")
                print(guidance)  # Displays session initialization checklist
        """
        return f"""# FreeCAD MCP Session Initialized

## IMPORTANT: Read Before Starting

You are connected to the FreeCAD Robust MCP Server. Follow these guidelines for reliable operations.

---

## Session Checklist (Do These First)

1. **Verify connection**: Call `get_connection_status()` to confirm FreeCAD is responding
2. Read `freecad://best-practices` for workflow guidance.
3. Check `gui_available` in the connection status before requesting a view.

## Critical Rules

### Tracking changes
{_OPERATIONS}

### Transaction Support (Undo/Redo)
{_UNDO}

### Optional tools and approvals
{_EXECUTION}

{_FILE_REVIEW}

### For Parametric Parts (PartDesign)
```
1. ALWAYS create Body first: create_partdesign_body(name="Body")
2. Create sketches ON the body: create_sketch(body_name="Body", plane="XY_Plane")
3. Check `attached_to`, world `origin` and `normal` before drawing the profile.
4. Extrude with: pad_sketch(sketch_name="...", length=...)
5. VALIDATE after each feature: validate_object(object_name="...")
```

### Spreadsheet parameters
Set `A1` to `25 mm` with `spreadsheet_set_cell`, assign `BoxLength` with
`spreadsheet_set_alias` and use `=BoxLength * 2` in another cell.
Read, write or clear by address or existing alias. Clearing removes the alias.
Use `computed` for single cells and `cells` for ranges. Quantities carry
`value` and `unit` in FreeCAD internal units. Preserve both. A blank returns
null. Treat lookup failures as errors.

### For Error Prevention
- Use internal object names returned by the tools. FreeCAD may append a suffix.
- Check `validate_document()` after complex operations.
- Check `get_freecad_version()` for version-dependent features.

## Quick Reference

| Task | Tool(s) |
|------|---------|
| Create parametric part | `create_partdesign_body` → `create_sketch` → `pad_sketch` |
| Verify spreadsheet parameters | `spreadsheet_get_aliases` → `spreadsheet_get_cell` |
| Sketch on an offset plane | `create_datum_plane` → `create_sketch` with the returned plane name |
| Simple primitive | `create_box`, `create_cylinder`, `create_sphere` |
| Combine shapes | `boolean_operation(operation="cut", object1_name="Box", object2_name="Cylinder")` or `fuse_all` |
| Add sketch constraints | `constrain_horizontal`, `constrain_distance`, etc. |
| Check for errors | `validate_object` or `validate_document` |
| Debug issues | `get_console_output(lines=50)` |
| Read retained pages | `get_operation_result` after `prepare_operation(retain_result=true)` |
| Track a change | `prepare_operation` → submit once → `get_operation_status` |
| Cancel queued work | `cancel_operation` |
| Check undo history | `get_undo_redo_status()` |
| Optional reviewed Python | `safe_execute(code="...", validate_after=True)` |

---

## GUI-Only Tools (Skip in Headless Mode)

Skip screenshots, object display, selection, camera controls and workbench
activation in headless sessions. A view command may succeed without changing
the display. Check `cam_get_capabilities()` before using CAM.

For detailed guidance, request the `freecad_guidance` prompt with:
- `task_type="partdesign"` - Parametric modeling workflow
- `task_type="sketching"` - 2D sketch creation
- `task_type="boolean"` - Boolean operations
- `task_type="export"` - File export
- `task_type="cam"` - CAM jobs, toolpaths and G-code
- `task_type="debugging"` - Troubleshooting
- `task_type="validation"` - Checking model health

Or read the full `freecad://best-practices` resource for comprehensive documentation.
"""

    # =========================================================================
    # AI Guidance Prompts
    # =========================================================================

    @mcp.prompt()
    async def freecad_guidance(task_type: str = "general") -> str:
        """Get AI guidance for specific FreeCAD task types.

        This prompt provides targeted best practices and reminders
        for different types of FreeCAD operations. Use at the start
        of a task to get relevant guidance.

        Args:
            task_type: Type of task - one of:
                - "general": Overall best practices
                - "partdesign": Parametric part creation
                - "sketching": 2D sketch creation
                - "boolean": Boolean operations
                - "export": File export operations
                - "cam": CAM jobs, toolpaths and G-code
                - "debugging": Troubleshooting issues
                - "validation": Checking model health

        Returns:
            Targeted guidance for the task type.

        Example:
            Get PartDesign workflow guidance::

                guidance = await freecad_guidance(task_type="partdesign")
        """
        guidance = {
            "general": f"""# FreeCAD AI Assistant Guidance

## Before Starting Any Task
1. **Check connection**: Use `get_connection_status()` to verify FreeCAD connection
2. Check `gui_available` in that response before using view, selection or workbench tools.
3. Use `get_active_document()` or create one with `create_document(name="MyPart")`.
4. Use `get_freecad_version()` to check version compatibility.

{_OPERATIONS}

## Key Principles
- Check each new feature with `validate_object(object_name="Pad")`, using its actual name.
- Check `validate_document()` for existing issues before a batch of edits.
- When available, use `get_console_output()` to diagnose errors.

## Undo/Redo Support
{_UNDO}

## Optional tools
{_EXECUTION}

{_FILE_REVIEW}""",
            "partdesign": f"""# PartDesign Workflow Guidance

## Undo Support
{_UNDO}

## Critical Rules
1. **Always create a Body first** - PartDesign features MUST be inside a Body
2. **Use body.newObject()** - Don't use doc.addObject() for PartDesign objects
3. **Attach sketches to planes** - use an origin role, datum plane or planar tip face

## Correct Workflow
```
1. create_document(name="MyPart")
2. create_partdesign_body(name="Body")
3. create_sketch(body_name="Body", plane="XY_Plane", name="BaseSketch")
4. add_sketch_rectangle(sketch_name="BaseSketch", x=-10, y=-10, width=20, height=20)
5. pad_sketch(sketch_name="BaseSketch", length=15)
6. validate_object(object_name="Pad")  # Check the result
```

## Version Compatibility
FreeCAD 1.x changed sketch attachment:
- Old: `sketch.Support = (plane, [''])`
- New: `sketch.AttachmentSupport = [(plane, '')]`
The MCP tools handle this automatically.

## Adding Features
- **Additive**: pad_sketch, revolution_sketch, loft_sketches, sweep_sketch
- **Subtractive**: pocket_sketch, groove_sketch, create_hole, subtractive_loft, subtractive_pipe
- **Modifiers**: fillet_edges, chamfer_edges, draft_feature, thickness_feature
- For fillets and chamfers use the current Body Tip. Supply distinct EdgeN names
  or omit edges for all. Check committed and volume_change before continuing.
- **Patterns**: linear_pattern, polar_pattern, mirrored_feature
- **Datums**: create_datum_plane, create_datum_line, create_datum_point
- **Symmetric**: pad_sketch, pocket_sketch, revolution_sketch, and groove_sketch accept symmetric=True to distribute the operation on both sides of the sketch plane (property selection order: SideType, then Midplane, then Symmetric)
- Check committed before using a Pad or Pocket name. A missed Pocket returns a warning with committed=false and is rolled back. Check placement and direction before retrying.
- When pocket_sketch uses the Midplane fallback, symmetric=True supports only Length and ThroughAll; other termination modes are rejected rather than producing a one-sided cut.

## Sketch Constraints
Use constraints to fully define sketches:
- Geometric: constrain_horizontal, constrain_vertical, constrain_parallel, constrain_perpendicular
- Dimensional: constrain_distance, constrain_radius, constrain_angle
- Special: constrain_coincident, constrain_tangent, constrain_equal, constrain_fix

## Common Mistakes
- Creating sketch without a body (will fail on pad)
- Guessing numbered plane names. Both create_sketch and create_datum_plane accept XY, XZ and YZ as aliases for XY_Plane, XZ_Plane and YZ_Plane.
- Not closing sketch contour (pad requires closed profile)
- Not constraining sketches (use get_sketch_info to check degrees of freedom)""",
            "sketching": f"""# Sketch Creation Guidance

## Undo Support
{_UNDO}

## Basic Workflow
1. Create sketch attached to plane or face
2. Add geometry (rectangle, circle, line, arc, point, ellipse, polygon, slot, bspline)
3. Add constraints to fully define the geometry
4. Ensure sketch is closed for Pad/Pocket operations

## Available Sketch Geometry Tools
- `add_sketch_rectangle(sketch_name, x, y, width, height)`
- `add_sketch_circle(sketch_name, center_x, center_y, radius)`
- `add_sketch_line(sketch_name, x1, y1, x2, y2)`
- `add_sketch_arc(sketch_name, center_x, center_y, radius, start_angle, end_angle)`
- `add_sketch_point(sketch_name, x, y)` - reference location
- `add_sketch_ellipse(sketch_name, center_x, center_y, major_radius, minor_radius)`
- `add_sketch_arc_ellipse(sketch_name, center_x, center_y, major_angle, major_radius, minor_radius, start_angle, end_angle)`
- `add_sketch_polygon(sketch_name, center_x, center_y, radius, sides)`
- `add_sketch_slot(sketch_name, center1_x, center1_y, center2_x, center2_y, radius)` - rounded rectangle
- `add_sketch_bspline(sketch_name, points)` - smooth curve through points

## Constraint Tools
- `constrain_horizontal(sketch_name, geometry_index)` - make line horizontal
- `constrain_vertical(sketch_name, geometry_index)` - make line vertical
- `constrain_distance(sketch_name, geometry1, distance, point1, geometry2, point2)` - set distance
- `constrain_radius(sketch_name, geometry_index, radius)` - set radius
- `constrain_coincident(sketch_name, geometry1, point1, geometry2, point2)` - join points
- `constrain_parallel(sketch_name, geometry1, geometry2)` - make lines parallel
- `constrain_perpendicular(sketch_name, geometry1, geometry2)` - make lines perpendicular
- `get_sketch_info(sketch_name)` - check degrees of freedom

## Coordinate System
- X, Y coordinates are in the sketch plane
- Origin (0, 0) is at plane center
- Use negative values for left/down from center

## Closed Profiles
For Pad/Pocket operations, sketches must be closed:
- Rectangle, Circle, Ellipse, Polygon: automatically closed
- Lines/Arcs: must connect to form closed loop

## Tips
- Start simple: rectangle or circle first
- Build complex shapes with multiple sketch elements
- For `create_hole`, use `add_sketch_circle` to locate hole centers on FreeCAD 1.0.2.
  On newer versions check the Hole profile settings before using isolated points.
- Recompute before reading `get_sketch_info`. Check `state`, `fully_constrained` and `dof` (may be null).
- Use `toggle_construction` for reference geometry""",
            "boolean": """# Boolean Operations Guidance

## Available Operations
- **fuse** (union): Combines shapes into one
- **cut** (difference): Removes second shape from first
- **common** (intersection): Keeps only overlapping region

## Tool Usage
```
boolean_operation(
    operation="fuse",  # or "cut" or "common"
    object1_name="Box",     # Base shape
    object2_name="Cylinder", # Tool shape
    result_name="FusedShape"  # Optional result name
)
```

## Prerequisites
- Finish open transactions in all documents before Boolean operations.
- Failed edits may already have rolled back. Inspect before undoing.
- Convert meshes to shapes first.
- Empty intersections fail. A solid cut must remove material and leave a solid.
- Disjoint fusions may have `solid_count` greater than one. Check `volume_removed` after a solid cut.
- Both objects must have **valid geometry**

## Validation Pattern
```
# Before boolean
validate_object(object_name="Box")
validate_object(object_name="Cylinder")

# Perform operation
result = boolean_operation(operation="fuse", object1_name="Box", object2_name="Cylinder")

# After boolean
validate_object(object_name=result["name"])  # Check result is valid
```

## Common Issues
- **Empty result**: Shapes don't overlap - check positions
- **Invalid result**: Source shape has bad geometry
- **Fails completely**: Wrong shape type (mesh vs solid)

## Recovery
If boolean fails:
1. Check the current state and `get_undo_redo_status()`. Failed transactions may already have rolled back.
2. Check each source shape with `validate_object`
3. Ensure shapes actually intersect
4. Try simplifying geometry""",
            "export": f"""# Export Operations Guidance

## Available Formats
| Format | Tool | Best For |
|--------|------|----------|
| STEP | `export_step` | CAD interchange, precise geometry |
| STL | `export_stl` | 3D printing (mesh format) |
| 3MF | `export_3mf` | 3D printing (mesh format) |
| OBJ | `export_obj` | Graphics, rendering, games |
| IGES | `export_iges` | Legacy CAD systems |

## Pre-Export Checklist
1. `recompute_document()` - Refresh the model
2. `validate_document()` - Check for errors
3. `list_objects()` - Verify internal names for export

## Export Tips
- Specify `object_names` list to export specific objects
- By default, GUI sessions export visible objects with shapes and headless
  sessions include hidden shapes. A selected Body takes precedence over its children.
- Check `object_count` and `size_bytes`. Verify geometry in the target application.
- Use an absolute `file_path`. {_FILE_REVIEW}

## Import Formats
- `import_step` - Preserves precise CAD geometry
- `import_stl` - Imports as mesh (may need conversion for CAD ops)

## Common Issues
- **Export fails**: Object has invalid shape
- **Missing objects**: Object not visible or wrong document
- **Wrong file**: Path error or permission issue""",
            "cam": """# CAM (Toolpath / G-code) Guidance

## Workflow
1. `cam_get_capabilities()` - types, post processors, templates, known issues
2. `cam_analyze_model(object_name)` - faces and holes for operation Base
3. `cam_create_job(model_objects, template=...)`
   On FreeCAD 26.3+, stock material can be selected from `stock_materials`
   using `cam_set_stock(material=...)`.
4. `cam_add_tool_controller(tool=..., op_type=...)`: speeds and feeds from
   the tool bit's preset for the stock material (FreeCAD 26.3+ feeds &
   speeds); explicit `horiz_feed="800 mm/min"` etc. override. Check the
   result's `feeds_speeds`. A template already holds tool controllers;
   `cam_feeds_speeds()` compares them with the presets.
5. `cam_add_operation(op_type, tool_controller=..., base=..., properties=...)`
6. `cam_add_dressup("Tags", base_operation, tag_count=4)` etc.
7. `cam_inspect_job()` - check every path summary: warnings and notes
8. `cam_check_job()` - FreeCAD's job check (missing feeds, speeds, ...)
9. `cam_simulate()` - cut the stock, report gouges into the part
10. For file review use `cam_post_process(output_file="/path/to/job.nc", split_files=False)`.
   Job-defined paths (`use_job_output=True`) and split files require the
   server-side file review override. With a machine
   (FreeCAD 26.3+, Job.Machine) the machine sets post processor and
   options; otherwise pass a legacy `post_processor`.

## Program Flow and Copies
- `cam_add_operation("Comment", properties={"Comment": "..."})`,
  `cam_add_operation("Stop", properties={"Stop": "Mandatory"})` (M0/M1)
- `cam_add_operation("Copy"|"Array"|"SimpleCopy", source_operations=[...])`
- New operations are appended; `cam_set_operation_order` moves them.

## Setups and Fixtures
- Second side: a second job for the same model, then
  `cam_place_model(job_name=second_job_name, rotate={"axis": "x", "angle": 180},
  origin={"x": "min", "y": "min", "z": "top"})` (or `face_up=`).
- Several workpieces/fixtures: Job.Fixtures (e.g. ["G54", "G55"]) and
  Job.OrderOutputBy ("Fixture", "Tool", "Operation") via cam_set_properties.

## Tool Libraries
- `cam_import_tool_library(file_path)`: .fctl or Camotics .json.
- `cam_export_tool_library(library, file_path)`: .fctl, .json or LinuxCNC .tbl.

## Options
- `cam_describe_type(type_name, kind)` lists every option with defaults,
  allowed enumeration values and tooltips. Use it instead of guessing.
- Depths are expressions by default; a value replaces the expression.
- Quantities take units: "5 mm", "800 mm/min", "90 °". Bare feed numbers
  are mm/s.

## Safety
- Read every path warning (feed 0, rapids below stock top, cuts outside
  stock) before posting.
- G-code must be checked in a simulator before it runs on a machine;
  `cam_simulate` is a first check (3-axis, from above), not a replacement.
- Machine/material defaults belong in job templates
  (`cam_export_job_template`), not in ad-hoc values.

## Known FreeCAD Issues
`cam_add_dressup` fails (and is undone) if FreeCAD leaves the dressed
operation in the job, which would cut it twice. That is a FreeCAD bug,
reported in `cam_get_capabilities()` under known_freecad_issues.""",
            "debugging": f"""# Debugging Guidance

## First Steps
1. `get_console_output(lines=50)` - Check for errors if console history is available
2. `validate_document()` - Find all invalid objects
3. `list_objects()` - See document structure

## Object Investigation
```
inspect_object(object_name="ProblemObject")
```
Check these fields:
- Check `state` from `validate_object(object_name="ProblemObject")` for "Error" or "Invalid"
- `is_valid` in shape_info: Geometry validity
- `type_id`: Ensure correct object type

## Common Problems

### "Object not found"
- Wrong name (case-sensitive)
- Wrong document (check `get_active_document()`)
- Object was deleted

### Invalid Shape
- Geometry computation failed
- Check parent objects (sketch, body)
- Check the last recorded edit before considering undo

### Recompute Errors
- Circular dependencies
- Invalid parent objects
- `recompute_document()` after fixing

## Recovery Steps
{_UNDO}

Fix the affected inputs, then recompute and validate again.

## Optional Python diagnostics
{_EXECUTION}

`safe_execute` can roll back its document transaction on validation failure.
Inspect `success`, `execution_success` and `rolled_back` before retrying.""",
            "validation": f"""# Validation Guidance

## Check the document
Use `validate_document()` before and after changes. Read `valid` and `summary`.
- Use `diagnostics` to identify the document and failing object. Check
  `status_text`, `broken_references` and `affected_dependents`.
- After `recompute_document`, compare `new` and `changed` entries with
  `pre_existing` failures before considering an undo.
- `total_objects` and `valid_objects` count local objects.
- `invalid_objects` lists objects with invalid or unreadable shapes.
- `objects_with_errors` lists objects with Error or Invalid state flags.
- Check `recompute_needed` and `objects_needing_recompute` separately.
  A touched object can pass validation. Recompute and check again.

## Check a feature
```
result = validate_object(object_name="NewFeature")
if not result["valid"]:
    print(result["state"], result["error_messages"])
```
Check `shape_valid`, `has_errors`, `recompute_needed` and `warnings`.
An object without geometry can pass validation. For a solid, also inspect
the expected volume and area.

## Recovery
{_UNDO}

`undo_if_invalid()` attempts to undo the last change if the document has
errors, even if those errors predate the change. Check `was_valid`,
`undone` and `validation_after`.

## Optional Python execution
{_EXECUTION}

`safe_execute(code="...", validate_after=True, auto_undo_on_failure=True)`
wraps code in a transaction and attempts rollback on execution or validation
failure. Inspect `success`, `execution_error`, `validation` and `rolled_back`.
If `execution_success` or `rolled_back` is null, the outcome is unknown.
Inspect the document and any external effects before retrying.""",
        }

        return guidance.get(task_type, guidance["general"])

    # =========================================================================
    # Design Workflow Prompts
    # =========================================================================

    @mcp.prompt()
    async def design_part(
        description: str,
        units: str = "mm",
    ) -> str:
        """Generate a guided workflow for designing a parametric part.

        Use this prompt when a user wants to create a new part from scratch.
        It provides step-by-step guidance for the PartDesign workflow.

        Args:
            description: Natural language description of the desired part.
            units: Unit system to use (mm, cm, m, in).

        Returns:
            Structured prompt guiding through part design.
        """
        return f"""# FreeCAD Part Design Workflow

## Part Description
{description}

## Recommended Approach

### 1. Create a New Document
First, create a new document for this part:
- Use `create_document` with a descriptive name

### 2. Set Up PartDesign Body
Create a PartDesign body to contain the parametric features:
- Use `create_partdesign_body` to create the body container
- This enables the parametric workflow with features

### 3. Create Base Sketch
Design the base profile:
- Pass the body name to `create_sketch(body_name="Body", plane="XY_Plane")`
- Add geometry with `add_sketch_rectangle`, `add_sketch_circle`, etc.
- Close the sketch when complete

### 4. Extrude the Base
Create the base 3D shape:
- Use `pad_sketch` to extrude the sketch
- Convert lengths from {units} to millimeters before calling the tool

### 5. Add Features
Add additional features as needed:
- `pocket_sketch` for cuts/holes
- `fillet_edges` for rounded edges
- `chamfer_edges` for beveled edges

### 6. Verify and Export
When complete:
- Use `inspect_object` to verify dimensions
- In GUI sessions use `get_screenshot_image` to visualize the result
- Export with `export_step` or `export_stl` as needed

{_FILE_REVIEW}

## Units
Report dimensions in **{units}**. Numeric length inputs use millimeters.
"""

    @mcp.prompt()
    async def create_sketch_guide(
        shape_type: str = "rectangle",
        plane: str = "XY",
    ) -> str:
        """Guide for creating 2D sketches for part design.

        Args:
            shape_type: Type of shape (rectangle, circle, polygon).
            plane: Standard plane, origin or datum reference, or planar FaceN.

        Returns:
            Sketch creation guidance.
        """
        if plane.upper() in {"XY", "XZ", "YZ"}:
            plane = f"{plane.upper()}_Plane"
        geometry = {
            "rectangle": "Use `add_sketch_rectangle` with corner `x`, `y`, `width` and `height`.",
            "circle": "Use `add_sketch_circle` with `center_x`, `center_y` and `radius`.",
            "polygon": (
                "Use `add_sketch_polygon` with `center_x`, `center_y`, `radius` and `sides` "
                "for a regular polygon. Connect lines for an irregular polygon."
            ),
        }
        return f"""# FreeCAD Sketch Creation Guide

## Target Shape: {shape_type}
## Sketch Plane: {plane}

### Step 1: Create Sketch
Create or reuse a PartDesign Body. Use its internal name in
`create_sketch(body_name="Body", plane="{plane}")`.

Use XY, XZ or YZ for the selected body's own origin planes, even when numbered.
Choose a datum in the same body. Use its internal name or a label unique across the document.
For a planar face use `FaceN` on the current body tip. Check `attached_to`
and `map_mode` after creation. Verify the world `origin` in mm and the
`normal` before adding geometry.

### Step 2: Add Geometry
Pass the returned name as `sketch_name`.
{geometry.get(shape_type.lower(), "Choose a geometry tool from tools/list.")}

### Step 3: Constrain the Sketch
For a fully constrained sketch:
- All geometry should have defined positions
- No free degrees of freedom

### Step 4: Close and Use
The sketch can then be:
- Padded (extruded) with `pad_sketch`
- Pocketed (cut) with `pocket_sketch`
- Revolved with `revolution_sketch`
"""

    @mcp.prompt()
    async def boolean_operations_guide() -> str:
        """Guide for performing boolean operations on shapes.

        Returns:
            Boolean operations guidance.
        """
        return """# FreeCAD Boolean Operations Guide

Boolean operations combine two or more shapes into a new shape.

## Available Operations

### 1. Fuse (Union)
Combines two shapes into one:
```
boolean_operation(
    object1_name="Box",
    object2_name="Cylinder",
    operation="fuse",
    result_name="FusedShape"
)
```

### 2. Cut (Difference)
Removes the second shape from the first:
```
boolean_operation(
    object1_name="Box",
    object2_name="Cylinder",
    operation="cut",
    result_name="CutShape"
)
```

### 3. Common (Intersection)
Keeps only the overlapping region:
```
boolean_operation(
    object1_name="Box",
    object2_name="Cylinder",
    operation="common",
    result_name="CommonShape"
)
```

## Tips
- Finish open transactions in all documents before Boolean operations.
- Empty intersections fail. Solid cuts must remove material and leave a solid.
- Check `solid_count` after a union and `volume_removed` after a solid cut.
- The original objects remain in the document
- In GUI sessions use `set_object_visibility` to hide originals after operation
- Failed edits may already have rolled back. Inspect before undoing.
"""

    # =========================================================================
    # Export/Import Prompts
    # =========================================================================

    @mcp.prompt()
    async def export_guide(target_format: str = "STEP") -> str:
        """Guide for exporting FreeCAD models to various formats.

        Args:
            target_format: Target export format (STEP, STL, 3MF, OBJ, IGES).

        Returns:
            Export guidance for the specified format.
        """
        format_info = {
            "STEP": {
                "tool": "export_step",
                "extension": ".step",
                "description": "Standard for exchanging 3D CAD data between systems",
                "best_for": "CAD interchange, preserves geometry precisely",
                "params": "file_path, object_names (optional)",
            },
            "STL": {
                "tool": "export_stl",
                "extension": ".stl",
                "description": "Triangulated mesh format",
                "best_for": "3D printing, mesh-based workflows",
                "params": "file_path, object_names (optional), mesh_tolerance (default 0.1)",
            },
            "3MF": {
                "tool": "export_3mf",
                "extension": ".3mf",
                "description": "3D Manufacturing Format",
                "best_for": "3D printing",
                "params": "file_path, object_names (optional), mesh_tolerance (default 0.1)",
            },
            "OBJ": {
                "tool": "export_obj",
                "extension": ".obj",
                "description": "Wavefront OBJ mesh format",
                "best_for": "3D graphics, rendering, game engines",
                "params": "file_path, object_names (optional), mesh_tolerance (default 0.1)",
            },
            "IGES": {
                "tool": "export_iges",
                "extension": ".iges",
                "description": "Initial Graphics Exchange Specification",
                "best_for": "Legacy CAD systems, surface data",
                "params": "file_path, object_names (optional)",
            },
        }

        if target_format.upper() not in format_info:
            return f"Choose a supported export format from {', '.join(format_info)}."
        info = format_info[target_format.upper()]

        return f"""# FreeCAD Export Guide: {target_format.upper()}

## Format: {target_format.upper()} ({info["extension"]})
{info["description"]}

**Best for:** {info["best_for"]}

## Export Command
{_FILE_REVIEW}

Select the final body explicitly. Without `object_names`, the GUI exports
visible shapes and headless sessions include hidden shapes. A selected Body
takes precedence over its children. The destination directory must exist.

Use the `{info["tool"]}` tool with parameters:
- {info["params"]}

## Example
```python
{info["tool"]}(
    file_path="/path/to/output{info["extension"]}",
    object_names=["Part1", "Part2"]
)
```

## Pre-Export Checklist
1. Check internal names and the target document with `list_objects`.
2. Recompute with `recompute_document`.
3. Verify the selected shapes with `validate_object` and `inspect_object`.
4. In GUI sessions use `fit_all` and `get_screenshot_image` for a visual check.

## Post-Export
- Check `path`, `object_count` and `size_bytes` after atomic replacement
- Test import in target application if possible
"""

    @mcp.prompt()
    async def import_guide(source_format: str = "STEP") -> str:
        """Guide for importing models into FreeCAD.

        Args:
            source_format: Source file format (STEP, STL).

        Returns:
            Import guidance for the specified format.
        """
        format_info = {
            "STEP": {
                "tool": "import_step",
                "description": "Imports precise CAD geometry",
                "notes": "Preserves feature boundaries, faces, and edges",
            },
            "STL": {
                "tool": "import_stl",
                "description": "Imports triangulated mesh",
                "notes": "Results in Mesh object, may need conversion for CAD operations",
            },
        }

        if source_format.upper() not in format_info:
            return f"Choose a supported import format from {', '.join(format_info)}."
        info = format_info[source_format.upper()]

        return f"""# FreeCAD Import Guide: {source_format.upper()}

## Format: {source_format.upper()}
{info["description"]}

**Notes:** {info["notes"]}

## Import Command
{_FILE_REVIEW}

Pass an existing `doc_name` or omit it to use the active document.
FreeCAD creates a document if none is active and the name is omitted.

Use the `{info["tool"]}` tool:
```python
{info["tool"]}(
    file_path="/path/to/file.{source_format.lower()}",
    doc_name="TargetDocument"  # Optional
)
```

## Post-Import Steps
1. List imported objects: `list_objects`
2. Inspect geometry: `inspect_object` on each object
3. In GUI sessions adjust the view with `fit_all` to see all imported geometry
4. In GUI sessions take a screenshot with `get_screenshot_image` to verify import

## Common Issues
- Large files may take time to process
- Complex geometry may create many objects
- STL meshes need conversion for boolean operations
"""

    # =========================================================================
    # Analysis Prompts
    # =========================================================================

    @mcp.prompt()
    async def analyze_shape() -> str:
        """Guide for analyzing shape geometry and properties.

        Returns:
            Shape analysis guidance.
        """
        return (
            """# FreeCAD Shape Analysis Guide

## Quick Analysis
Use `inspect_object` with `include_shape=True` to get:
- Volume
- Surface area
- Vertex/edge/face counts
- Validity status

If `shape_info` is missing, check that the object has a readable shape.

## Detailed Analysis with Python

"""
            + _EXECUTION
            + """

### Bounding Box
```python
execute_python('''
obj = FreeCAD.ActiveDocument.getObject("ObjectName")
bb = obj.Shape.BoundBox
_result_ = {
    "min": [bb.XMin, bb.YMin, bb.ZMin],
    "max": [bb.XMax, bb.YMax, bb.ZMax],
    "size": [bb.XLength, bb.YLength, bb.ZLength],
    "center": [bb.Center.x, bb.Center.y, bb.Center.z]
}
''')
```

### Center of Mass
```python
execute_python('''
obj = FreeCAD.ActiveDocument.getObject("ObjectName")
com = obj.Shape.CenterOfMass
_result_ = {"x": com.x, "y": com.y, "z": com.z}
''')
```

### Moments of Inertia
```python
execute_python('''
obj = FreeCAD.ActiveDocument.getObject("ObjectName")
moi = obj.Shape.MatrixOfInertia
_result_ = {
    "Ixx": moi.A11, "Iyy": moi.A22, "Izz": moi.A33,
    "Ixy": moi.A12, "Ixz": moi.A13, "Iyz": moi.A23
}
''')
```

## Validation
Check for geometry issues:
```python
execute_python('''
obj = FreeCAD.ActiveDocument.getObject("ObjectName")
shape = obj.Shape
_result_ = {
    "is_valid": shape.isValid(),
    "is_closed": shape.isClosed() if hasattr(shape, 'isClosed') else None,
    "is_null": shape.isNull()
}
''')
```
"""
        )

    @mcp.prompt()
    async def debug_model() -> str:
        """Guide for debugging FreeCAD model issues.

        Returns:
            Model debugging guidance.
        """
        return (
            """# FreeCAD Model Debugging Guide

Start with `validate_document`, `validate_object` and `get_sketch_info`.
The Python examples below are optional diagnostics.

"""
            + _EXECUTION
            + """

## Common Issues and Solutions

### 1. Recompute Errors
**Symptom:** Objects show error state, model remains stale
**Solution:**
```python
recompute_document()  # Process pending changes and inspect diagnostics
```

### 2. Invalid Shape
**Symptom:** Boolean operations fail, export errors
**Diagnosis:**
```python
execute_python('''
obj = FreeCAD.ActiveDocument.getObject("ObjectName")
_result_ = {
    "valid": obj.Shape.isValid(),
    "type": obj.Shape.ShapeType,
    "check": obj.Shape.check() if hasattr(obj.Shape, 'check') else "N/A"
}
''')
```

### 3. Sketch Not Fully Constrained
**Symptom:** Sketch geometry moves unexpectedly
**Check constraints:**
```python
execute_python('''
FreeCAD.ActiveDocument.recompute()  # Refresh the solver before inspecting DoF.
sketch = FreeCAD.ActiveDocument.getObject("SketchName")
_result_ = {
    "dof": getattr(sketch, "DoF", None),  # Degrees of freedom
    "constraint_count": sketch.ConstraintCount,
    "geometry_count": sketch.GeometryCount
}
''')
```

### 4. Object Dependencies
**Symptom:** An object cannot be removed or behaves unexpectedly
**Check dependencies:**
```python
inspect_object("ObjectName")  # Check children and parents
```

### 5. View Not Updating (GUI only)
**Symptom:** Display doesn't match model
**Solution:**
```python
fit_all()  # Reset view
get_screenshot()  # Inspect the current model
```

## Diagnostic Workflow
1. `list_objects` - Check object names, types and visibility
2. `inspect_object` on problematic objects
3. `get_console_output` - Check for error messages
4. `recompute_document` - Refresh the model
5. `get_screenshot_image` - Visual verification in GUI sessions
"""
        )

    # =========================================================================
    # Macro Development Prompts
    # =========================================================================

    @mcp.prompt()
    async def macro_development() -> str:
        """Guide for developing FreeCAD macros.

        Returns:
            Macro development guidance.
        """
        return f"""# FreeCAD Macro Development Guide

{_EXECUTION}

{_FILE_REVIEW}

Use a macro name without a directory or `.FCMacro` extension. Start with
`list_macros` and inspect existing code using `read_macro`.

## Macro Structure
A FreeCAD macro is a Python script that automates tasks.

### Basic Template
```python
# -*- coding: utf-8 -*-
# Macro: MacroName
# Description: What the macro does

import FreeCAD

def main():
    # Get active document
    doc = FreeCAD.ActiveDocument
    if doc is None:
        FreeCAD.Console.PrintError("No active document\\n")
        return

    # Your code here

    doc.recompute()
    FreeCAD.Console.PrintMessage("Macro completed\\n")

if __name__ == "__main__":
    main()
```

## Creating a Macro
Use `create_macro` to save a macro:
```python
create_macro(
    name="MyMacro",
    code="... macro code ...",
    description="What it does"
)
```

Or use a template:
```python
create_macro_from_template(
    name="MyPartMacro",
    template="part"
)
```

## Available Templates
- **basic**: Minimal template
- **part**: Part creation with primitives
- **sketch**: 2D sketch operations
- **gui**: GUI interaction with message boxes
- **selection**: Working with selected objects

## Running Macros
Review the captured source and any arguments before running a macro.
Saved approvals cover a path and exact contents. Arguments and dependencies may change.
```python
run_macro(macro_name="MyPartMacro")
```

## Best Practices
1. Always check for active document
2. Use FreeCAD.Console for output
3. Call doc.recompute() after changes
4. Handle exceptions gracefully
5. Add descriptive comments
"""

    @mcp.prompt()
    async def python_api_reference() -> str:
        """Quick reference for common FreeCAD Python API operations.

        Returns:
            Python API reference.
        """
        return f"""# FreeCAD Python API Quick Reference

These are Python fragments for use inside FreeCAD. For MCP execution:

{_EXECUTION}

## Document Operations
```python
# Create/get documents
doc = FreeCAD.newDocument("Name")
doc = FreeCAD.ActiveDocument
doc = FreeCAD.getDocument("Name")

# Document methods
doc.recompute()
doc.save()
doc.saveAs("/path/to/file.FCStd")
```

## Object Operations
```python
# Create objects
box = doc.addObject("Part::Box", "MyBox")
cyl = doc.addObject("Part::Cylinder", "MyCyl")

# Get objects
obj = doc.getObject("ObjectName")
all_objs = doc.Objects

# Modify properties
obj.Length = 100
obj.Placement = FreeCAD.Placement(
    FreeCAD.Vector(x, y, z),
    FreeCAD.Rotation(axis, angle)
)

# Delete
doc.removeObject("ObjectName")
```

## Part Module
```python
import Part

# Primitives
box = Part.makeBox(l, w, h)
cyl = Part.makeCylinder(r, h)
sphere = Part.makeSphere(r)

# Boolean operations
fused = shape1.fuse(shape2)
cut = shape1.cut(shape2)
common = shape1.common(shape2)

# Create from shape
Part.show(shape, "Name")
```

## Sketcher Module
```python
import Sketcher

# Create sketch
sketch = doc.addObject("Sketcher::SketchObject", "Sketch")

# Add geometry
sketch.addGeometry(Part.LineSegment(p1, p2))
sketch.addGeometry(Part.Circle(center, normal, radius))

# Add constraints
sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, 1, 3))
sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
```

## GUI Operations
```python
import FreeCADGui as Gui

# View control
view = Gui.ActiveDocument.ActiveView
view.viewIsometric()
view.fitAll()
view.saveImage("/path/to/image.png", 800, 600)

# Object visibility
obj.ViewObject.Visibility = True
obj.ViewObject.ShapeColor = (r, g, b)  # 0.0-1.0
```

## Vectors and Placement
```python
# Vector operations
v = FreeCAD.Vector(x, y, z)
v.Length
v.normalize()
v1.cross(v2)
v1.dot(v2)

# Placement
p = FreeCAD.Placement()
p.Base = FreeCAD.Vector(x, y, z)
p.Rotation = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 45)
```
"""

    # =========================================================================
    # Troubleshooting Prompts
    # =========================================================================

    @mcp.prompt()
    async def troubleshooting() -> str:
        """General troubleshooting guide for FreeCAD Robust MCP.

        Returns:
            Troubleshooting guidance.
        """
        return (
            """# FreeCAD Robust MCP Troubleshooting Guide

## Connection Issues

### Cannot Connect to FreeCAD
1. Verify FreeCAD is running (for socket/xmlrpc modes)
2. Check pairing and start the Robust MCP Bridge in FreeCAD
3. Verify port numbers match (default: 9876 socket, 9875 xmlrpc)

**Check status:**
```python
get_connection_status()
```

### Connection Drops
- FreeCAD may be busy with long operations
- Try increasing timeout values
- Check FreeCAD console for errors

## Execution Issues

"""
            + _EXECUTION
            + """

### Code Execution Timeout
- Check the document and any output files before retrying. Work may have started.
- For `execute_python`, `timeout_ms` accepts 1,000 to 600,000 milliseconds.
- Break complex operations into smaller steps
- Check for infinite loops in code

### No Result Returned
- Ensure you set `_result_ = value` in your code
- Check for exceptions in stderr

**Debug execution:**
```python
execute_python('''
try:
    # Your code
    _result_ = {"success": True, "data": result}
except Exception as e:
    _result_ = {"success": False, "error": str(e)}
''')
```

## GUI Issues

### Screenshots Fail
- Check `gui_available` in `get_connection_status()`
- Check for active document and view
- Verify view type supports screenshots

### View Not Updating
```python
recompute_document()
fit_all()
```

## Model Issues

### Boolean Operation Fails
- Check shapes are valid
- Ensure shapes overlap
- Try with simpler geometry first

### Export Fails
"""
            + _FILE_REVIEW
            + """
- Verify objects have valid shapes
- Check file path is writable
- Ensure correct format for geometry type

## Getting Help
1. Check `get_console_output()` where console history is available
2. Inspect problematic objects with `inspect_object(object_name="ProblemObject")`
3. Verify document state: `list_documents()`, `list_objects()`
"""
        )
