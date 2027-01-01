# Modeling workflows

Use these examples to describe a part, check intermediate geometry and save
the result. They assume a [connected assistant](../getting-started/installation.md).
For argument names and defaults, use the [tool reference](tools.md).

For a short sequence checked against the current session, read
[`freecad://discovery/workflows`](resources.md#workflow-guidance) and
choose `sketch-to-step` or `recompute-recovery`.

## Start a model

Ask the assistant to check `get_connection_status` and list open documents.
Give the new document a distinct name. Keep the internal names FreeCAD
returns, even when the labels in the tree look different. Specify units,
the origin and which dimensions should remain editable.

> Create a document called TestBlock. Make a box 20 mm long, 10 mm wide
> and 5 mm high with one corner at the origin. Report its dimensions and
> volume. Leave it open without saving.

The assistant can use `create_document`, `create_box`, `recompute_document`
and `inspect_object`. Expect **1,000 mm³**. If the GUI is available, ask
for an isometric view with `get_screenshot_image`. A screenshot helps check
orientation. Compare the measurements independently.

## Combine primitives

For a quick shape, use [Part tools](tools.md#part-workbench-tools).
Use `set_placement` to position the operands in the same document.
In `boolean_operation`, `cut` subtracts the second object from the first,
`fuse` joins them and `common` keeps their intersection.

> Make a 50 × 50 × 20 mm block at the origin with a centered 10 mm
> diameter hole through its thickness. Show the operand names before
> cutting and measure the final volume.

1. Create the box and a vertical cylinder of radius 5 mm and height 22 mm.
1. Put the cylinder base at (25, 25, −1) mm so it extends past both faces.
1. Cut the cylinder from the box. Recompute and run `validate_object`
   on the cut. Check `valid` and the measured volume. Removing a cylinder
   through 20 mm of material leaves about **48,429.2 mm³**.

Two variations use the same operations.

- For a 100 mm tube with 40 mm outside and 30 mm inside diameters,
  subtract a slightly longer coaxial cylinder of radius 15 mm from
  one of radius 20 mm. The wall should be 5 mm thick.
- For an L bracket, fuse a 100 × 50 × 5 mm base with a 5 × 50 × 80 mm
  upright at the same origin. They overlap by 5 mm in height. Check that
  the result is one connected solid.

## Build an editable mounting plate

Use a PartDesign Body for features that should update together. A sketch
defines the profile, a Pad adds material and a Pocket removes it.

> Make a 100 × 60 × 8 mm plate. Center four 5 mm diameter through holes
> 10 mm from each adjacent edge. Round the four outside vertical edges
> with a 2 mm radius. Keep the hole rims sharp.

1. Run `create_partdesign_body`. Use its name in `create_sketch` with
   `plane="XY_Plane"` and `name="PlateProfile"`.
1. Use `add_sketch_rectangle` starting at (0, 0), with width 100 and
   height 60. Constrain the origin and dimensions. Inspect the remaining
   degrees of freedom with `get_sketch_info`. A closed profile can pad
   even if some dimensions are still free to move.
1. Pass the sketch's returned `name` as `sketch_name` to `pad_sketch`
   with `length=8`.
   Check that the plate extends from z = 0 to z = 8 mm.
1. Create a second sketch on the Body's `XY_Plane`. Use `add_sketch_circle`
   with radius 2.5 mm at (10, 10), (90, 10), (10, 50) and (90, 50) mm.
1. Call `pocket_sketch` with the second sketch's name, `length=8`,
   `type="ThroughAll"` and `reversed=true` to cut upward from the bottom.
   The four holes should remove about **628.32 mm³**, leaving **47,371.68 mm³**
   before filleting. If you need a dedicated Hole feature, see
   [PartDesign profile compatibility](tools.md#partdesign-tools).
1. Identify the outside edges on the current feature before calling
   `fillet_edges`. Recompute and check the Body after the fillet.
   Edge numbers can change when earlier features change.

### Repeat a feature or revolve a profile

- To make six holes at 15 mm centers, create one hole and request a
  `linear_pattern` with six occurrences and a total length of 75 mm.
  For a 4 × 3 grid at 20 mm centers, check for 12 holes across spans
  of 60 mm and 40 mm. Use `polar_pattern` for a bolt circle.
- For a turned part, sketch a closed section on `XZ_Plane` on one side
  of the X axis. Use `revolution_sketch` with `axis="Base_X"` and
  `angle=360`. Check the outside diameter and axial length.

## Make a slotted mounting bracket

> Build an 80 × 60 × 5 mm base at the origin. Put two 6 mm through
> holes at (15, 30) and (65, 30) mm. At the x = 0 end, add an upright
> 5 mm thick and 60 mm wide, rising 50 mm above the base. Center a
> vertical through slot 10 mm wide and 20 mm tall in the upright.
> Round the two free top corners to a 3 mm radius. Pause for review
> before exporting.

Build the base and mounting holes as for the plate. Pad a 5 × 60 mm
rectangle from the top of the base. Check the overall height is **55 mm**.
On the upright, use `add_sketch_slot` with a 5 mm radius and end centers
10 mm apart. The slot center should be at y = 30 and z = 30 mm. Use
`pocket_sketch` toward the material with `type="ThroughAll"`. Supply
the required `length` argument even for a through cut. Check the opening
from both sides, then add the fillets.

For a smaller variant, try a 60 × 40 × 5 mm base, two 5 mm holes,
a 30 mm upright and 2 mm corner fillets. Check edge clearance again
after changing dimensions.

## Modify and export an existing part

> Open my_part.FCStd and list its objects. Inspect the Pad that controls
> the base thickness. If its Length is 10 mm, change it to 15 mm.
> Report any dependent features that fail. Save a new copy and export
> only the finished part to STEP and STL.

Check for a spreadsheet or expression driving the dimension before using
`edit_object`. Change the driving value where appropriate. Compare the
[stored properties](tools.md#atomic-property-edits) in the result with the
intended dimensions in FreeCAD units. After recomputing,
run `validate_document` and remeasure the changed part.

- Use `save_document` with a new absolute path for the editable FCStd file.
- Pass the final Body or Boolean result in `object_names` to `export_step`
  for CAD exchange or `export_stl` for printing. Exclude construction
  objects and earlier features. Check units and mesh tolerance in the slicer.
- By default, reviewed file operations require a socket connection to
  the FreeCAD GUI. Check each [file review](security.md#tools-files-and-approvals)
  against the intended path. For machining, also
  [inspect the paths and simulated cuts](tools.md#checking-cam-paths-and-simulated-cuts).

## Diagnose a failed step

| Symptom               | What to check                                                                                                                                            |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A feature disappears  | Confirm the active document, recompute it, then check the Body tip, visibility and view in the GUI.                                                      |
| A cut fails           | Validate both operands and check that they overlap in three dimensions.                                                                                  |
| A sketch will not pad | Check for gaps, duplicate edges, self-intersections and conflicting constraints.                                                                         |
| A macro fails         | Ask to read and explain `MyMacro`, then inspect recent console output. Follow the [macro review workflow](tools.md#macro-tools) before running it again. |
| A call times out      | Inspect the document before repeating a change. See [connection troubleshooting](connection-modes.md#troubleshooting).                                   |

Keep a saved copy before risky edits. Check `get_undo_redo_status` before
undoing anything. Verify the intended change is the latest transaction.
Undo cannot recover overwritten files. See [handling failures](tools.md#handling-failures).
