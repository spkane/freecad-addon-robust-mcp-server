# MCP tool reference

Use this catalog to choose a FreeCAD tool, check its inputs and see when it
needs a GUI, explicit registration or local review. For a sequence of calls,
see [modeling workflows](workflows.md). For read-only context and reusable
instructions, see [resources and prompts](resources.md).

## Tool categories

The server registers **176 tools by default** and **181 with unsafe tools
enabled**. Optional [tool profiles](../getting-started/configuration.md#tool-profiles)
select a subset of this catalog. A client can query `tools/list` for the exact schema of the
running installation. For keyword search and one schema at a time, see
[session discovery](resources.md#session-discovery). Availability also depends on the connected workbench,
FreeCAD version and session type. Clients may show a short display title
beside each tool. Call the exact name in the tables below. For example,
use `part_loft` for standalone wires or faces and `loft_sketches` for
an additive feature through sketches in a PartDesign Body.

| Category                                            | Default | Additional | Use                                            |
| --------------------------------------------------- | ------: | ---------: | ---------------------------------------------- |
| [Execution tools](#execution-tools)                 | 9       | 1          | Check runtime, view logs and run Python        |
| [Document tools](#document-tools)                   | 8       | 0          | Open, save and recompute                       |
| [Object tools](#object-tools)                       | 13      | 0          | Inspect, edit, transform and select            |
| [Primitive tools](#primitive-tools)                 | 12      | 0          | Create solids, faces and curves                |
| [Part workbench tools](#part-workbench-tools)       | 15      | 0          | Build profiles, combine and section shapes     |
| [PartDesign tools](#partdesign-tools)               | 21      | 0          | Create bodies, attached sketches and features  |
| [Sketcher geometry tools](#sketcher-geometry-tools) | 14      | 0          | Draw, reference and inspect geometry           |
| [Sketcher constraints](#sketcher-constraints)       | 15      | 0          | Constrain geometry and dimensions              |
| [Spreadsheet tools](#spreadsheet-tools)             | 10      | 0          | Drive geometry with cells and expressions      |
| [Draft tools](#draft-tools)                         | 6       | 0          | Turn text into profiles or solids              |
| [Validation tools](#validation-tools)               | 3       | 1          | Check the model and recover from failures      |
| [View tools](#view-tools)                           | 12      | 0          | Control the camera, appearance and workbench   |
| [Export tools](#export-tools)                       | 7       | 0          | Exchange files with other applications         |
| [CAM tools](#cam-tools)                             | 23      | 0          | Build, inspect, simulate and post-process jobs |
| [Macro tools](#macro-tools)                         | 3       | 3          | Inspect, create and review macros              |
| [Utility tools](#utility-tools)                     | 5       | 0          | Inspect undo history and use the parts library |
| **Total**                                           | **176** | **5**      |                                                |

### Reading the tables

- A bare argument is required. `=` gives a default and `?` means the
  argument can be omitted or set to null. `number[]` means an array of
  numbers. A slash separates alternatives. Send arguments by name.
- Use internal document and object names returned by FreeCAD. The display
  label can differ. Most `doc_name` arguments default to the active document.
  Pass the name explicitly if multiple documents are open.
- **Optional** tools require `FREECAD_ALLOW_UNSAFE_CODE=true` at server
  startup. Running code or a macro requires the current GUI/socket review
  protocol. This includes `safe_execute`.
- **File** identifies a registered file target. Review applies when the tool
  uses a supported target, including a macro name or a nested tool-bit path.
  Saving through `close_document` also uses the save review path. Other tools
  may still have file effects. See [review rules and overrides](security.md#tools-files-and-approvals).
- **GUI** identifies operations that need the FreeCAD GUI to have their
  intended effect. Check `gui_available` with `get_connection_status`.
  A view call can succeed without changing anything in headless mode.
  Some CAM options have additional GUI requirements.
- A dash means no arguments or no listed flags in that column. It does
  not imply that an operation is read-only or reversible.

## Execution tools

| Tool                         | Arguments                                                                                                      | Flags    | Purpose                                                                        |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------- | -------- | ------------------------------------------------------------------------------ |
| `execute_python`             | `code: string`, `timeout_ms?: integer`                                                                         | Optional | Run supplied Python after local review. Assign the return value to `_result_`. |
| `get_console_output`         | `lines: integer=100`                                                                                           | —        | Read the latest lines, oldest first.                                           |
| `get_console_log`            | `lines: integer=50`                                                                                            | —        | Return messages plus lines containing “warning” or “error”.                    |
| `get_freecad_version`        | —                                                                                                              | —        | Get FreeCAD version and build information.                                     |
| `prepare_operation`          | `tool_name: string`, `queue_timeout_ms?: integer`, `wait_timeout_ms?: integer`, `retain_result: boolean=false` | —        | Reserve an operation ID before submission.                                     |
| `get_operation_status`       | `operation_id?: string`                                                                                        | —        | Inspect one operation or the ten most recent operations.                       |
| `get_operation_result`       | `operation_id: string`, `stream: string="result"`, `offset: integer=0`, `limit: integer=4096`                  | —        | Read one [retained page](#reading-operation-results) without executing again.  |
| `cancel_operation`           | `operation_id: string`                                                                                         | —        | Cancel queued work before execution starts.                                    |
| `get_connection_status`      | —                                                                                                              | —        | Check connection, mode, version, GUI, latency and [health](#bridge-health).    |
| `get_mcp_server_environment` | —                                                                                                              | —        | Identify the server process, OS, Python, environment and connection.           |

Console tools accept 1–1,000 lines. They use Report view in GUI sessions.
Headless sessions need console history support. Embedded mode does not
provide it. Missing history can raise an error even if the bridge is healthy.

`get_mcp_server_environment` includes `instance_id`, `hostname`, `os_name`,
`os_version`, `platform`, `python_version`, connection details under `freecad`
and selected host, port and mode settings under `env_vars`.

For example, these `execute_python` arguments measure a temporary box
without adding a document object. The reply includes `result`, `stdout`
and `stderr`. The per-call timeout accepts 1,000–600,000 ms. When omitted,
`FREECAD_TIMEOUT_MS` applies with a default of 30,000 ms.

```json
{"code": "import Part\nbox = Part.makeBox(10, 20, 30)\n_result_ = {'volume': box.Volume}"}
```

### Operation identity and outcome

With an updated socket or XML-RPC workbench, reserve an ID **before**
submitting a change if you need to monitor it while the call is in flight.

1. Call `prepare_operation` with `{"tool_name":"create_document"}`.
1. Use the returned `operation_id` once in the MCP `tools/call` parameters.
   Keep it outside the tool arguments.

   ```json
   {
     "name": "create_document",
     "arguments": {"name": "Fixture"},
     "_meta": {"freecad-mcp.org/operationId": "<operation_id>"}
   }
   ```

1. Call `get_operation_status` with that ID, or omit it for the ten most
   recent operations on this bridge for the same caller. A duplicate
   submission or a different tool name fails before execution. Normal
   tool validation, permission checks and local review still apply.

After tracking is negotiated, ordinary tool calls also receive an ID in
result `_meta` under the same key. Health, environment and operation controls
are excluded. Older workbenches and embedded mode can still run ordinary
calls. Require a successful reservation when tracking is essential.

A stdio process serves one caller. Over HTTP send the same private
`X-FreeCAD-Operation-Key` on every request, generated separately for each
caller with `secrets.token_hex(32)`. Protect it like a password and redact
it from logs. Sharing it shares operation access. The HTTP API key and
FreeCAD pairing alone grant no lookup rights. Ordinary HTTP calls without
a valid operation key run without tracking.

- `reserved` means unused. `awaiting_approval` requires a local decision.
- `cancel_operation` can cancel only a `queued` first dispatch. Only
  `cancelled` confirms cancellation. A call already `running`, including a
  multi-step tool past its first dispatch, cannot be interrupted.
- `succeeded`, `failed` and `denied` summarize the tool outcome. Failure
  does not guarantee rollback. Status never returns output or review tickets.
- Reservations and final outcomes expire after five minutes. An `expired`
  marker lasts up to five more minutes. The server holds up to 512 entries
  in memory and can evict completed records earlier under pressure.
- `unknown` includes foreign IDs, restarts, lost replies and unavailable
  evidence. Inspect the document before retrying. A new ID can repeat a
  change that already took effect.

### Reading operation results

When `health.operation_results` is true, opt in **before** submitting a
tool. Ordinary calls keep their synchronous response and do not retain
pages. For example, reserve with the following arguments.

```json
{"tool_name":"get_freecad_version","retain_result":true}
```

Submit once with the [operation ID](#operation-identity-and-outcome).
Call `get_operation_result` with the same caller key and arguments like these.

```json
{"operation_id":"<operation_id>","stream":"result","offset":0,"limit":4096}
```

- `result` contains JSON for the completed tool's structured response,
  falling back to its public content blocks. Intermediate bridge values
  are excluded. With `execute_python` and `run_macro`, the workbench
  instead retains the successful JSON `_result_` and separate `stdout`
  and `stderr` streams. Normal review and permission requirements apply.
- For those two tools, poll either text stream during execution, including
  after a client timeout. Only writes on the execution thread are captured
  for paging. A failed execution can have output without a result.
  Use `get_operation_status` to determine the outcome.
- Append `data` and pass `next_offset` as the next zero-based character
  offset. Each reader has its own position. Request 1–8,192 characters.
  At `retained_chars`, wait before polling again if `complete` is false.
  Offsets beyond the retained prefix fail. When `complete` is true and
  the offset reaches `retained_chars`, stop. Parse the joined JSON only
  if it is nonempty and `truncated` is false.
- Each text stream retains the first 65,536 characters. JSON retains
  262,144 characters. Larger output sets `truncated`. The existing
  execution and serialization limits still apply.
- After a timeout, poll `get_operation_status` well before five minutes
  elapse, for example every 30 seconds. A queued or running status or
  an incomplete page refreshes the server's five-minute window for an
  unresolved dispatch. Fetch completed pages promptly and reconcile
  status. Completed reads never extend access. Without reconciliation,
  the server can lose access shortly after completion.
- Pages may contain sensitive model data. The server expires completed
  tool results after five minutes. The workbench separately expires
  execution output five minutes after the dispatch finishes. Either
  side can evict completed entries earlier.
  The server and workbench each keep up to 16 results in
  memory. A full set of active captures blocks new retained executions.
  The server periodically clears expired data. FreeCAD also checks expiry
  on reads and admissions, but a busy execution thread can delay its
  background cleanup. Neither side writes pages to disk.
- `available: false` can indicate pending approval, missing output, another
  caller, expiry, eviction, a failed probe or restart. Poll status before
  deciding what to do. Reading pages never resubmits a call.

### Recovering after a timeout

When `health.operation_recovery` is true, call `get_operation_status` with
the **original ID** after a timeout, dropped connection or lost reply.
Poll while the state is `queued` or `running`. This reads evidence from
FreeCAD without executing the tool again. A transient probe failure can
return `unknown`. Retry the lookup, and inspect the model before considering
another mutation.

For example, reserve with
`{"tool_name":"create_document","queue_timeout_ms":5000,"wait_timeout_ms":2000}`.
Submit once using the metadata above. The caller can stop waiting after two
seconds while the work still has up to five seconds to start. If it misses
the queue deadline, the worker refuses to execute it. If it starts in time,
the ordinary execution budget starts at that point.

- Both optional values accept 1,000–600,000 ms. The queue limit defaults to
  the execution timeout. The ordinary response wait defaults to that timeout
  plus one second. These are per-dispatch limits. Local approval keeps its
  own deadline. Reviewed socket calls use the execution timeout as the
  default post-commit wait and withdraw unclaimed reviews on disconnect.
- After reconciliation, `dispatch_state` reports one FreeCAD dispatch.
  A successful preliminary lookup does not prove an entire file operation
  succeeded. For multi-dispatch tools and potentially preliminary file
  operations the overall `state` can remain `unknown`. Status cannot recover the response.
  [Opted-in execution output](#reading-operation-results) can still be
  available after a timeout.
- The workbench retains up to 512 dispatch records, with completed evidence
  expiring after five minutes or earlier under pressure. The MCP server
  expires unresolved lookups after five minutes without fresh evidence.
  A queued or running response renews that window. Neither side persists
  history across restarts. Reconnect to the same running HTTP server with
  the same private key. A new stdio process cannot recover the prior session.
- Older workbenches lack late evidence. Custom budgets require an updated
  workbench. A timeout never authorizes a second submission.

### Bridge health

Call `get_connection_status` or read `freecad://status` while another call
is outstanding. The socket and XML-RPC clients allow up to two seconds
for a fresh authenticated ping, including signing. MCP transport time is
additional. `connected: true` means the configured listener answered.
The GUI can still be busy. Check the following fields under `health`.

- `instance_id` identifies this bridge and changes on restart. The MCP
  server has a separate ID.
- `listeners` gives the state of each listener (`socket` and `xmlrpc`).
  One can fail while the other responds.
- `queue_depth` counts ordinary requests waiting in the queue, including
  cancelled entries until drained.
- `last_gui_tick_age_ms` measures milliseconds since the GUI last polled
  the queue. It is null before the first poll and in headless mode.
- `work_elapsed_ms` measures milliseconds spent in the current ordinary
  or reviewed operation. It is null when idle.
- `pending_review` reports whether any request awaits a local decision.
  It is null when the review index is busy.

Increasing tick age and elapsed work together suggest the GUI is busy.
If review is pending, check FreeCAD for a dialog. These are bridge-wide
observations. They omit code, paths, dialog titles and request IDs.
They cannot establish the outcome of a particular edit. Check the model
before retrying, especially if the instance changed.

A failed probe returns `connected: false`, a short error and null `health`.
A saturated listener or native code holding the Python interpreter lock
can prevent a timely reply. Embedded mode and older workbenches lack
these diagnostics. A legacy ping reports an unknown version and null
GUI availability. Use `get_freecad_version` once the GUI responds.

## Document tools

| Tool                  | Arguments                                          | Flags | Purpose                                                                             |
| --------------------- | -------------------------------------------------- | ----- | ----------------------------------------------------------------------------------- |
| `list_documents`      | —                                                  | —     | List all open FreeCAD documents.                                                    |
| `get_active_document` | —                                                  | —     | Get the currently active FreeCAD document.                                          |
| `create_document`     | `name: string="Unnamed"`, `label?: string`         | —     | Create a new FreeCAD document.                                                      |
| `open_document`       | `path: string`                                     | File  | Open an existing FreeCAD document from file.                                        |
| `save_document`       | `doc_name?: string`, `path?: string`               | File  | Save a FreeCAD document.                                                            |
| `close_document`      | `doc_name?: string`, `save_changes: boolean=false` | —     | Close without saving by default. Setting `save_changes=true` requests a save first. |
| `recompute_document`  | `doc_name?: string`                                | —     | Recompute and report errors, references and dependents.                             |
| `recompute`           | `doc_name?: string`                                | —     | Touch all objects, recompute and compare failures.                                  |

Use a path for the first save. FreeCAD uses the existing location when a
path is omitted on a previously saved document. The server appends
`.FCStd` if the path lacks that exact suffix. Before closing with
`save_changes=true`, save a new document to an explicit path first.

## Object tools

| Tool              | Arguments                                                                                                     | Flags | Purpose                                                            |
| ----------------- | ------------------------------------------------------------------------------------------------------------- | ----- | ------------------------------------------------------------------ |
| `list_objects`    | `doc_name?: string`                                                                                           | —     | List all objects in a FreeCAD document.                            |
| `inspect_object`  | `object_name: string`, `doc_name?: string`, `include_properties: boolean=true`, `include_shape: boolean=true` | —     | Read type, properties, links, visibility and available shape data. |
| `create_object`   | `type_id: string`, `name?: string`, `properties?: object`, `doc_name?: string`                                | —     | Create an object by FreeCAD type ID.                               |
| `edit_object`     | `object_name: string`, `properties: object`, `doc_name?: string`                                              | —     | Edit properties together and return their stored values.           |
| `delete_object`   | `object_name: string`, `doc_name?: string`                                                                    | —     | Delete an object from a FreeCAD document.                          |
| `set_placement`   | `object_name: string`, `position?: number[]`, `rotation?: number[]`, `doc_name?: string`                      | —     | Set position [x, y, z] and rotation [yaw, pitch, roll] in degrees. |
| `scale_object`    | `object_name: string`, `scale: number/number[]`, `result_name?: string`, `doc_name?: string`                  | —     | Create a scaled copy using a factor or three axis factors.         |
| `rotate_object`   | `object_name: string`, `axis: number[]`, `angle: number`, `center?: number[]`, `doc_name?: string`            | —     | Rotate an object around an axis.                                   |
| `copy_object`     | `object_name: string`, `new_name?: string`, `offset?: number[]`, `doc_name?: string`                          | —     | Create a copy of an object.                                        |
| `mirror_object`   | `object_name: string`, `plane: string="XY"`, `result_name?: string`, `doc_name?: string`                      | —     | Mirror an object across a plane.                                   |
| `get_selection`   | `doc_name?: string`                                                                                           | GUI   | Get the current selection in FreeCAD.                              |
| `set_selection`   | `object_names: string[]`, `clear_existing: boolean=true`, `doc_name?: string`                                 | GUI   | Set the selection in FreeCAD.                                      |
| `clear_selection` | —                                                                                                             | GUI   | Clear the current selection in FreeCAD.                            |

### Atomic property edits

Use `edit_object` to change several properties of one object in one
transaction. For example, to reverse a Pad and set its length, call
`edit_object` with these arguments.

```json
{
  "object_name": "Pad",
  "properties": {"Length": "2.5 cm", "Reversed": true}
}
```

The response retains `name`, `label` and `type_id`. Its `properties` field
contains only the requested values, read from FreeCAD after recompute and
before commit. Here the stored result is `{"Length": 25.0, "Reversed": true}`.
Quantities use FreeCAD’s internal units, including millimetres for lengths.
Integer sets return sorted lists. An existing non-finite value can be
replaced with a finite one. A non-finite result fails read-back before commit.
An empty edit returns an empty property map.

Use exact property names from `inspect_object`. A request containing
`{"Length": 25, "ReversedX": true}` fails before opening a transaction.
Unknown names, methods, read-only fields and direct writes to
`ExpressionEngine` are rejected.

- **Expressions.** Change the driving dimension or spreadsheet cell to
  preserve a formula. A direct edit to an expression-driven property is
  refused. To explicitly remove its expressions and store a literal, pass
  `{"Length": {"value": 25, "replace_expression": true}}` as `properties`.
  Replacing a compound property clears bindings on its components too,
  including `.Placement.Base.x`. Other properties keep their expressions.
  Only the exact two-key wrapper with Boolean `true` requests replacement.
  In a string map, `{"replace_expression": "true", "value": "x"}` stores
  both keys literally.
- **Placement.** Supply both `position` in millimetres and `rotation` in
  degrees, for example `{"Placement": {"position": [4, 5, 6], "rotation": [30, 0, 0]}}`.
  Rotation uses yaw, pitch and roll. FreeCAD may return equivalent angles.
  Use `set_placement` for a partial change to an unbound placement.
- **Links.** Use internal object names in the same document. A link accepts
  `"Box"` or `{"name": "Box", "document": "Part1"}` and returns that mapping.
  A subelement link accepts `["Box", ["Face1"]]` and returns the mapping
  and subelement names as a pair. For link lists, supply a list of the
  corresponding entries. Missing objects and foreign documents are rejected.

A setter failure, an invalid or error state on the edited object, or a
read-back failure triggers an abort while the bridge owns the transaction.
The bridge compares the requested properties and their bindings with the
pre-edit snapshot. If rollback cannot be verified, inspect the object and
undo history before retrying. A successful read-back does not verify every
dependent feature. Use `validate_document` and check the affected geometry.

### Edit transaction ownership

Finish or cancel any open FreeCAD transaction before calling `edit_object`
over socket or XML-RPC. Both transports refuse even an empty request while
a transaction is active, including one in another document or one with no
writes yet. A pending change, an undo or redo in progress, or a reserved
transaction ID in any document also blocks the edit. Missing transaction
state prevents a safe edit.

The bridge checks ownership inside one FreeCAD request. It compares the
numeric transaction ID before each setter, before recomputing and before
commit or abort. FreeCAD 1.1.4 uses an application-wide ID. When editing
an inactive document, the bridge temporarily activates it to keep FreeCAD
from clearing redo history in the original document. It restores the
original document on success or failure unless the active document has
changed again. Builds that reserve IDs per document use the target
document's ID directly. A setter or recompute exception triggers an abort attempt
only while the bridge owns the transaction. If the ID changes or disappears,
inspect the documents and undo history before proceeding. The bridge never
uses a compensating `undo()`.

Enable undo recording in the GUI. In FreeCADCmd with recording disabled
and empty undo and redo histories, the bridge temporarily enables recording
so that abort can restore changes. It turns recording off after a confirmed
close when no other transaction is active. This leaves no persistent undo
entry. If ownership or closure is uncertain, recording may remain enabled.

**Redo history in the target document can be lost.** A refusal before
starting the transaction preserves history. Once a setter writes to the
target, FreeCAD can clear that document's redo stack even if a later setter
fails and abort restores the original values. Finish any intended redo
before editing. In FreeCAD 1.1.4 GUI and FreeCADCmd, the redo entry survived
opening the transaction and disappeared on the first write.

The same transaction boundary protects Booleans, fillets, chamfers,
Pad and Pocket, sketch creation and
geometry edits, ShapeString creation, extrusion and conversion to sketches or faces,
text on surfaces, XML-RPC object creation and transactional CAM commands in
FreeCADCmd. The GUI CAM factory manages its own transactions. Other tools
can still leave a transaction open in FreeCADCmd with recording disabled.
If a tool reports an active transaction, inspect it before continuing.
Rollback cannot guarantee recovery from arbitrary callbacks, changes to
other documents or external effects.

#### Reproducing the checks

Run `uv run pytest tests/integration/test_transaction_ownership.py -v -rs`
against an idle, paired instance with both ports configured. Run it separately
in GUI and headless mode. The tests close only their own documents.
They skip an occupied instance locally. CI sets `FREECAD_REQUIRE_IDLE=1` to fail
if another test has already opened a document or transaction.

On macOS with FreeCAD 1.1.4, the original socket edit left a box at 25 mm
after a write to its read-only `Name` failed. XML-RPC could commit an open
user edit by starting another transaction. In FreeCADCmd with recording
off, abort left the new length and an active transaction. Checking only
`HasPendingTransaction` missed transactions before their first write.

With the guard, consecutive 11 mm and 12 mm edits had separate undo entries
with recording enabled. Undo restored 11 mm and redo restored 12 mm. An
empty request added no entry. Assigning 12 mm again could add one without
changing the length. The failed second setter restored the previous length.
Both documents retained their values and histories during refused edits,
and the user could still abort their own transaction. After a failed edit
and a successful edit to the inactive document, redo in the original
document still restored 12 mm.

The property tests use a Pad made from a closed 10 mm square. Both RPC
transports rejected `ReversedX` without changing its 10 mm length or volume.
A valid 2.5 cm edit returned 25 mm and produced a volume of 2,500 mm³.
A failing final setter restored earlier changes to a box's dimension,
link, placement and component expressions. One undo reversed the successful
compound edit.

### Object inspection

The bridge converts property values for XML-RPC and JSON. A link to a FreeCAD
document object is represented by a dictionary containing `name`, `label`,
`type_id`, and `document`. Link lists and subelement references retain their
list structure. Other FreeCAD-specific values are represented as strings.
Integers outside XML-RPC's signed 32-bit range and non-finite floats are also
represented as strings. Invalid XML characters become the Unicode replacement
character (U+FFFD).

Property inspection is bounded to 100 entries per collection, eight levels of
nesting, 512 values, and 2,048 total text characters. Individual strings are
limited to 512 characters. Truncated collections or strings include a
`<truncated>` marker, cycles are marked `<cycle>`, excessive depth is marked
`<max depth>`, and an unreadable property is marked `<unreadable>`. Disable
`include_properties` or `include_shape` to avoid reading those sections in
FreeCAD. Shape details are omitted if the shape is missing, null or unreadable. Other
object information remains available.

## Primitive tools

| Tool                     | Arguments                                                                                                                                                                                                                                           | Flags | Purpose                                         |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ----------------------------------------------- |
| `create_box`             | `length: number=10.0`, `width: number=10.0`, `height: number=10.0`, `name?: string`, `doc_name?: string`                                                                                                                                            | —     | Create a Part Box primitive.                    |
| `create_cylinder`        | `radius: number=5.0`, `height: number=10.0`, `angle: number=360.0`, `name?: string`, `doc_name?: string`                                                                                                                                            | —     | Create a Part Cylinder primitive.               |
| `create_sphere`          | `radius: number=5.0`, `name?: string`, `doc_name?: string`                                                                                                                                                                                          | —     | Create a Part Sphere primitive.                 |
| `create_cone`            | `radius1: number=5.0`, `radius2: number=0.0`, `height: number=10.0`, `angle: number=360.0`, `name?: string`, `doc_name?: string`                                                                                                                    | —     | Use `radius2=0` for a pointed cone.             |
| `create_torus`           | `radius1: number=10.0`, `radius2: number=2.0`, `angle1: number=-180.0`, `angle2: number=180.0`, `angle3: number=360.0`, `name?: string`, `doc_name?: string`                                                                                        | —     | Create a torus with major and minor radii.      |
| `create_wedge`           | `xmin: number=0.0`, `ymin: number=0.0`, `zmin: number=0.0`, `x2min: number=2.0`, `z2min: number=2.0`, `xmax: number=10.0`, `ymax: number=10.0`, `zmax: number=10.0`, `x2max: number=8.0`, `z2max: number=8.0`, `name?: string`, `doc_name?: string` | —     | Create a tapered wedge from two sets of bounds. |
| `create_helix`           | `pitch: number=5.0`, `height: number=20.0`, `radius: number=5.0`, `angle: number=0.0`, `left_handed: boolean=false`, `name?: string`, `doc_name?: string`                                                                                           | —     | Create a Part Helix curve.                      |
| `create_line`            | `point1: number[]`, `point2: number[]`, `name?: string`, `doc_name?: string`                                                                                                                                                                        | —     | Create a Part Line (edge) between two points.   |
| `create_plane`           | `length: number=10.0`, `width: number=10.0`, `name?: string`, `doc_name?: string`                                                                                                                                                                   | —     | Create a Part Plane (flat rectangular face).    |
| `create_ellipse`         | `major_radius: number=10.0`, `minor_radius: number=5.0`, `angle1: number=0.0`, `angle2: number=360.0`, `name?: string`, `doc_name?: string`                                                                                                         | —     | Create a Part Ellipse curve.                    |
| `create_prism`           | `polygon_sides: integer=6`, `circumradius: number=5.0`, `height: number=10.0`, `name?: string`, `doc_name?: string`                                                                                                                                 | —     | Create a Part Prism (extruded regular polygon). |
| `create_regular_polygon` | `polygon_sides: integer=6`, `circumradius: number=5.0`, `name?: string`, `doc_name?: string`                                                                                                                                                        | —     | Create a Part Regular Polygon (2D wire).        |

## Part workbench tools

| Tool                | Arguments                                                                                                                                      | Flags | Purpose                                                     |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ----------------------------------------------------------- |
| `boolean_operation` | `operation: string`, `object1_name: string`, `object2_name: string`, `result_name?: string`, `doc_name?: string`                               | —     | Use `fuse`, `cut` (second from first) or `common`.          |
| `fuse_all`          | `object_names: string[]`, `result_name?: string`, `doc_name?: string`                                                                          | —     | Fuse multiple shapes.                                       |
| `common_all`        | `object_names: string[]`, `result_name?: string`, `doc_name?: string`                                                                          | —     | Find the common (intersection) of multiple shapes.          |
| `shell_object`      | `object_name: string`, `thickness: number`, `faces_to_remove?: string[]`, `result_name?: string`, `doc_name?: string`                          | —     | Remove named faces or try the largest face if omitted.      |
| `offset_3d`         | `object_name: string`, `offset: number`, `result_name?: string`, `doc_name?: string`                                                           | —     | Create a 3D offset of a shape.                              |
| `slice_shape`       | `object_name: string`, `plane_point: number[]`, `plane_normal: number[]`, `result_name?: string`, `doc_name?: string`                          | —     | Slice a shape with a plane, returning the cross-section.    |
| `section_shape`     | `object_name: string`, `plane: string="XY"`, `offset: number=0.0`, `result_name?: string`, `doc_name?: string`                                 | —     | Create a cross-section of a shape at a standard plane.      |
| `make_compound`     | `object_names: string[]`, `result_name?: string`, `doc_name?: string`                                                                          | —     | Combine multiple shapes into a single compound.             |
| `explode_compound`  | `object_name: string`, `doc_name?: string`                                                                                                     | —     | Separate a compound into individual shape objects.          |
| `make_wire`         | `points: number[][]`, `closed: boolean=false`, `name?: string`, `doc_name?: string`                                                            | —     | Create a wire (polyline) from a list of points.             |
| `make_face`         | `object_name: string`, `result_name?: string`, `doc_name?: string`                                                                             | —     | Create a face from a closed wire.                           |
| `extrude_shape`     | `object_name: string`, `direction: number[]`, `result_name?: string`, `doc_name?: string`                                                      | —     | Extrude a wire or face along a direction vector.            |
| `revolve_shape`     | `object_name: string`, `axis_point: number[]`, `axis_direction: number[]`, `angle: number=360.0`, `result_name?: string`, `doc_name?: string`  | —     | Revolve a wire or face around an axis.                      |
| `part_loft`         | `profile_names: string[]`, `solid: boolean=true`, `ruled: boolean=false`, `closed: boolean=false`, `result_name?: string`, `doc_name?: string` | —     | Create a loft (transition shape) between multiple profiles. |
| `part_sweep`        | `profile_name: string`, `spine_name: string`, `solid: boolean=true`, `frenet: boolean=true`, `result_name?: string`, `doc_name?: string`       | —     | Sweep a profile along a spine path.                         |

For a Boolean cut, supply the solid to keep as `object1_name` and the
cutting tool as `object2_name`. Use a Part loft or sweep for existing
shapes. For features in a PartDesign body, use the sketch-based tools below.

### Verified Booleans, fillets and chamfers

`boolean_operation`, `fuse_all`, `common_all`, `fillet_edges` and
`chamfer_edges` recompute pending inputs and check the resulting feature
inside an [owned transaction](#edit-transaction-ownership). All five
reject empty geometry, including a valid compound with no contents.

- A solid cut must remove material and leave a solid. Cutting a
  12 × 10 × 10 mm block with a tool that removes 8 mm across the full
  section returns `volume_before=1200`, `volume_removed=800` and
  `volume_after=400`. A miss or complete removal raises a tool error.
  Volume comparisons use a relative tolerance of 1e-9 and an absolute
  tolerance of 1e-9 mm³. For material removed, the absolute tolerance
  is at least eight floating-point steps at the original volume. This
  accounts for rounding when subtracting two large, similar volumes.
- An intersection of solids must produce solid geometry. Disjoint inputs
  fail for both `common` and `common_all`. A union may contain several
  disconnected solids. Check `solid_count` before assuming one part.
- For fillets and chamfers, select a Part object or the current feature
  at the tip of a single-solid PartDesign body. Pass distinct edge names
  such as `["Edge1", "Edge2"]` or omit `edges` for all edges. An empty
  list is rejected. Use a positive radius or size in mm. The new feature
  must become the body tip and match the body's solid volume.

Success includes `committed: true`, the result name, `solid_count` and
`volume` in mm³. Nonempty geometry without solids can have
`volume: null`. Solid cuts, fillets and chamfers also return
`volume_before`, `volume_after` and the signed `volume_change`.

On failure the tool attempts to abort only its own transaction. Check
the document before retrying or undoing. An extra undo after rollback
can remove an earlier valid edit.

## PartDesign tools

| Tool                     | Arguments                                                                                                                                                                                                                      | Flags | Purpose                                                      |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----- | ------------------------------------------------------------ |
| `create_partdesign_body` | `name?: string`, `doc_name?: string`                                                                                                                                                                                           | —     | Create a container for PartDesign features.                  |
| `create_sketch`          | `body_name?: string`, `plane: string="XY_Plane"`, `name?: string`, `doc_name?: string`                                                                                                                                         | —     | Create a standalone sketch or attach it to a body.           |
| `pad_sketch`             | `sketch_name: string`, `length: number`, `symmetric: boolean=false`, `reversed: boolean=false`, `name?: string`, `doc_name?: string`                                                                                           | —     | Create a Pad (extrusion) from a sketch.                      |
| `pocket_sketch`          | `sketch_name: string`, `length: number`, `type: string="Length"`, `name?: string`, `doc_name?: string`, `reversed: boolean=false`, `symmetric: boolean=false`                                                                  | —     | Create a Pocket (cut extrusion) from a sketch.               |
| `revolution_sketch`      | `sketch_name: string`, `angle: number=360.0`, `axis: string="Base_X"`, `symmetric: boolean=false`, `reversed: boolean=false`, `name?: string`, `doc_name?: string`                                                             | —     | Create a Revolution (rotational extrusion) from a sketch.    |
| `groove_sketch`          | `sketch_name: string`, `angle: number=360.0`, `axis: string="Base_X"`, `symmetric: boolean=false`, `reversed: boolean=false`, `name?: string`, `doc_name?: string`                                                             | —     | Create a Groove (subtractive revolution) from a sketch.      |
| `loft_sketches`          | `sketch_names: string[]`, `ruled: boolean=false`, `closed: boolean=false`, `name?: string`, `doc_name?: string`                                                                                                                | —     | Create a Loft (additive) through multiple sketches.          |
| `subtractive_loft`       | `sketch_names: string[]`, `ruled: boolean=false`, `closed: boolean=false`, `name?: string`, `doc_name?: string`                                                                                                                | —     | Create a subtractive loft (cut) through multiple sketches.   |
| `sweep_sketch`           | `profile_sketch: string`, `spine_sketch: string`, `transition: string="Transformed"`, `name?: string`, `doc_name?: string`                                                                                                     | —     | Create a Sweep (additive) along a spine path.                |
| `subtractive_pipe`       | `profile_sketch: string`, `spine_sketch: string`, `transition: string="Transformed"`, `name?: string`, `doc_name?: string`                                                                                                     | —     | Create a subtractive pipe (sweep cut) along a spine path.    |
| `create_hole`            | `sketch_name: string`, `diameter: number=6.0`, `depth: number=10.0`, `hole_type: string="Dimension"`, `threaded: boolean=false`, `thread_type: string="ISO"`, `thread_size: string="M6"`, `name?: string`, `doc_name?: string` | —     | Create a Hole feature with optional threading.               |
| `fillet_edges`           | `object_name: string`, `radius: number`, `edges?: string[]`, `name?: string`, `doc_name?: string`                                                                                                                              | —     | Round selected edges such as `Edge1`.                        |
| `chamfer_edges`          | `object_name: string`, `size: number`, `edges?: string[]`, `name?: string`, `doc_name?: string`                                                                                                                                | —     | Bevel selected edges.                                        |
| `draft_feature`          | `object_name: string`, `angle: number`, `plane: string="XY"`, `faces?: string[]`, `name?: string`, `doc_name?: string`                                                                                                         | —     | Add draft angle to faces of an object.                       |
| `thickness_feature`      | `object_name: string`, `thickness: number`, `faces_to_remove: string[]`, `name?: string`, `doc_name?: string`                                                                                                                  | —     | Create a thickness (shell) feature in PartDesign.            |
| `create_datum_plane`     | `body_name: string`, `offset: number=0.0`, `base_plane: string="XY_Plane"`, `name?: string`, `doc_name?: string`                                                                                                               | —     | Create a datum plane in a PartDesign body.                   |
| `create_datum_line`      | `body_name: string`, `base_axis: string="X_Axis"`, `name?: string`, `doc_name?: string`                                                                                                                                        | —     | Create a datum line (axis) in a PartDesign body.             |
| `create_datum_point`     | `body_name: string`, `position?: number[]`, `name?: string`, `doc_name?: string`                                                                                                                                               | —     | Create a datum point in a PartDesign body.                   |
| `linear_pattern`         | `feature_name: string`, `direction: string="X"`, `length: number=50.0`, `occurrences: integer=3`, `name?: string`, `doc_name?: string`                                                                                         | —     | Create a Linear Pattern from a PartDesign feature.           |
| `polar_pattern`          | `feature_name: string`, `axis: string="Z"`, `angle: number=360.0`, `occurrences: integer=6`, `name?: string`, `doc_name?: string`                                                                                              | —     | Create a Polar (circular) Pattern from a PartDesign feature. |
| `mirrored_feature`       | `feature_name: string`, `plane: string="XY"`, `name?: string`, `doc_name?: string`                                                                                                                                             | —     | Create a Mirrored feature from a PartDesign feature.         |

For `create_hole`, place a circle at each intended center and set `diameter`
for plain holes. Use `Dimension` or `ThroughAll` for the depth type.
[FreeCAD 1.0.2](https://github.com/FreeCAD/FreeCAD/blob/1.0.2/src/Mod/PartDesign/App/FeatureHole.cpp#L2020-L2036)
uses circular edges. In [FreeCAD 1.1.4](https://github.com/FreeCAD/FreeCAD/blob/1.1.4/src/Mod/PartDesign/App/FeatureHole.cpp#L2193-L2229)
the feature's `BaseProfileType` controls whether points, circles or arcs
are used. The tool leaves that setting to FreeCAD. Verify the result.

Revolution and groove axes include `Base_X`, `Base_Y`, `Base_Z`, `Sketch_H`
and `Sketch_V`.

### Sketch support and orientation

Use `create_sketch(body_name="Body001", plane="XZ_Plane")` to sketch on
that body's front plane. Standard roles `XY_Plane`, `XZ_Plane` and
`YZ_Plane` (also `XY`, `XZ`, `YZ`) follow the selected body even when
FreeCAD numbers its origin planes. Without a body, these choices place a
standalone sketch on the corresponding world plane without a support link.

- To use a datum or origin plane, pass its internal name or a unique
  document label. Internal names take precedence over labels. Choose a
  plane in the same body, or a top-level plane for a standalone sketch.
- For an offset, call `create_datum_plane` with the body name, base plane
  and signed offset in mm. Pass the returned datum name to `create_sketch`.
- For a planar face, pass the body name and a reference such as `Face6`.
  The link targets the current tip feature. Recheck face numbering after
  changes to the solid. Curved faces cannot support a flat sketch.

Both tools check the attachment and placement after recompute before
committing. Missing, ambiguous or incompatible references fail without
leaving a new sketch. Inspect these fields before adding geometry.

- `attached_to` identifies the support by name, label, type ID and
  optional face in `sub_element`. Standalone standard planes return null.
- `map_mode` is `FlatFace` for a linked sketch or datum and `Deactivated`
  for a placement alone.
- `origin` gives world coordinates `[x, y, z]` in mm. A face attachment
  can start away from the face center.
- `normal` is the world unit vector along the sketch's positive Z axis.

For example, a body translated to `[10, 20, 30]` and rotated 90 degrees
about Z has an XZ sketch origin of `[10, 20, 30]` and normal `[1, 0, 0]`.
A 6 mm datum offset along that normal moves the origin to `[16, 20, 30]`.

### Verified Pad and Pocket results

Check `committed` before using the returned feature name. Both tools
recompute pending edits inside an [owned transaction](#edit-transaction-ownership)
before measuring the Body. An empty Body starts at zero for its first Pad.
After recompute, the sketch, feature and Body must be free of error and
pending recompute flags. The feature must be the Body Tip. Its shape and
the Body shape must each contain one valid solid with matching finite,
positive volume. These checks focus on the operation. Use
[`validate_document`](#recompute-diagnostics) for unrelated failures.

A committed Pad adds material. A committed Pocket removes material. Both
return `name`, `label`, `type_id`, `committed`, `solid_count`, `volume_before`,
`volume_after` and `volume_change` (after minus before, in mm³). A Pocket
also returns `volume_removed` (before minus after).

**Compatibility change for missed cuts.** A Pocket with an absolute volume
change below 0.000001 mm³ still returns the existing `warning` and measurements.
The tool now rolls it back and returns `committed: false`. The name and
measurements describe the discarded candidate. Check sketch placement and
cut direction before retrying. For example, reversing a Pocket on the top
of a Pad can point it away from the material even when FreeCAD reports
`Valid`. The previous Tip remains in place.

Other failed checks, including an open Pad profile, raise a tool error.
After an abort the tools check that the previous Tip is back and the new
feature is absent. Inspect the model and undo history if the tool cannot
confirm ownership or rollback. A successful volume check cannot verify the
intended location or dimensions of the cut.

!!! note "Symmetric Operations"
    `pad_sketch`, `pocket_sketch`, `revolution_sketch`, and `groove_sketch`
    accept `symmetric=true` to distribute the operation on both sides of the
    sketch plane. The tools use FreeCAD's `SideType` property when available
    (1.1+) and fall back to `Midplane`/`Symmetric` on older releases.
    When `pocket_sketch` uses the `Midplane` fallback, symmetric pockets only
    support `Length` and `ThroughAll`. Other termination modes are rejected
    because FreeCAD would otherwise make a one-sided cut.

## Sketcher geometry tools

| Tool                     | Arguments                                                                                                                                                                                             | Flags | Purpose                                                            |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ------------------------------------------------------------------ |
| `add_sketch_rectangle`   | `sketch_name: string`, `x: number`, `y: number`, `width: number`, `height: number`, `doc_name?: string`                                                                                               | —     | Add a rectangle to a sketch.                                       |
| `add_sketch_circle`      | `sketch_name: string`, `center_x: number`, `center_y: number`, `radius: number`, `doc_name?: string`                                                                                                  | —     | Add a circle to a sketch.                                          |
| `add_sketch_line`        | `sketch_name: string`, `x1: number`, `y1: number`, `x2: number`, `y2: number`, `construction: boolean=false`, `doc_name?: string`                                                                     | —     | Add a line to a sketch.                                            |
| `add_sketch_arc`         | `sketch_name: string`, `center_x: number`, `center_y: number`, `radius: number`, `start_angle: number`, `end_angle: number`, `doc_name?: string`                                                      | —     | Add an arc to a sketch.                                            |
| `add_sketch_point`       | `sketch_name: string`, `x: number`, `y: number`, `doc_name?: string`                                                                                                                                  | —     | Add a point to a sketch.                                           |
| `add_sketch_ellipse`     | `sketch_name: string`, `center_x: number`, `center_y: number`, `major_radius: number`, `minor_radius: number`, `doc_name?: string`                                                                    | —     | Add an ellipse to a sketch.                                        |
| `add_sketch_arc_ellipse` | `sketch_name: string`, `center_x: number`, `center_y: number`, `major_angle: number`, `major_radius: number`, `minor_radius: number`, `start_angle: number`, `end_angle: number`, `doc_name?: string` | —     | Add an elliptical arc to a sketch.                                 |
| `add_sketch_polygon`     | `sketch_name: string`, `center_x: number`, `center_y: number`, `radius: number`, `sides: integer=6`, `doc_name?: string`                                                                              | —     | Add a regular polygon to a sketch.                                 |
| `add_sketch_slot`        | `sketch_name: string`, `center1_x: number`, `center1_y: number`, `center2_x: number`, `center2_y: number`, `radius: number`, `doc_name?: string`                                                      | —     | Draw a slot between two centers.                                   |
| `add_sketch_bspline`     | `sketch_name: string`, `points: number[][]`, `closed: boolean=false`, `doc_name?: string`                                                                                                             | —     | Add a B-spline curve to a sketch.                                  |
| `add_external_geometry`  | `sketch_name: string`, `object_name: string`, `element: string`, `doc_name?: string`                                                                                                                  | —     | Reference a subelement such as `Edge1` on another object.          |
| `delete_sketch_geometry` | `sketch_name: string`, `geometry_index: integer`, `doc_name?: string`                                                                                                                                 | —     | Delete a geometry element from a sketch.                           |
| `get_sketch_info`        | `sketch_name: string`, `doc_name?: string`                                                                                                                                                            | —     | Read geometry and constraint counts, degrees of freedom and state. |
| `toggle_construction`    | `sketch_name: string`, `geometry_index: integer`, `doc_name?: string`                                                                                                                                 | —     | Toggle construction mode for a sketch geometry.                    |

For an elliptical arc, provide positive semi-axis lengths with
`major_radius > minor_radius`. The start and end parameters are degrees
from the rotated major axis. Use `add_sketch_ellipse` for a full ellipse.

After recomputing, inspect `state` as well as `fully_constrained` and
`dof`. A null degree-of-freedom count means the value is unavailable.
It can be stale before recomputation.

## Sketcher constraints

| Tool                       | Arguments                                                                                                                                                                          | Flags | Purpose                                                       |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ------------------------------------------------------------- |
| `add_sketch_constraint`    | `sketch_name: string`, `constraint_type: string`, `geometry1: integer`, `point1: integer=-1`, `geometry2: integer=-2`, `point2: integer=-1`, `value?: number`, `doc_name?: string` | —     | Add a constraint to a sketch.                                 |
| `constrain_horizontal`     | `sketch_name: string`, `geometry_index: integer`, `doc_name?: string`                                                                                                              | —     | Constrain a line to be horizontal.                            |
| `constrain_vertical`       | `sketch_name: string`, `geometry_index: integer`, `doc_name?: string`                                                                                                              | —     | Constrain a line to be vertical.                              |
| `constrain_coincident`     | `sketch_name: string`, `geometry1: integer`, `point1: integer`, `geometry2: integer`, `point2: integer`, `doc_name?: string`                                                       | —     | Constrain two points to be coincident (same location).        |
| `constrain_parallel`       | `sketch_name: string`, `geometry1: integer`, `geometry2: integer`, `doc_name?: string`                                                                                             | —     | Constrain two lines to be parallel.                           |
| `constrain_perpendicular`  | `sketch_name: string`, `geometry1: integer`, `geometry2: integer`, `doc_name?: string`                                                                                             | —     | Constrain two lines to be perpendicular.                      |
| `constrain_tangent`        | `sketch_name: string`, `geometry1: integer`, `geometry2: integer`, `doc_name?: string`                                                                                             | —     | Constrain two curves to be tangent.                           |
| `constrain_equal`          | `sketch_name: string`, `geometry1: integer`, `geometry2: integer`, `doc_name?: string`                                                                                             | —     | Constrain two elements to have equal size (length or radius). |
| `constrain_distance`       | `sketch_name: string`, `geometry1: integer`, `distance: number`, `point1: integer=-1`, `geometry2: integer=-2`, `point2: integer=-1`, `doc_name?: string`                          | —     | Add a distance constraint.                                    |
| `constrain_distance_x`     | `sketch_name: string`, `geometry: integer`, `point: integer`, `distance: number`, `doc_name?: string`                                                                              | —     | Constrain horizontal distance from origin or between points.  |
| `constrain_distance_y`     | `sketch_name: string`, `geometry: integer`, `point: integer`, `distance: number`, `doc_name?: string`                                                                              | —     | Constrain vertical distance from origin or between points.    |
| `constrain_radius`         | `sketch_name: string`, `geometry_index: integer`, `radius: number`, `doc_name?: string`                                                                                            | —     | Constrain the radius of a circle or arc.                      |
| `constrain_angle`          | `sketch_name: string`, `geometry1: integer`, `angle: number`, `geometry2: integer=-2`, `doc_name?: string`                                                                         | —     | Constrain angle of a line or between two lines.               |
| `constrain_fix`            | `sketch_name: string`, `geometry_index: integer`, `point_index: integer=-1`, `doc_name?: string`                                                                                   | —     | Fix (lock) a point or geometry in place.                      |
| `delete_sketch_constraint` | `sketch_name: string`, `constraint_index: integer`, `doc_name?: string`                                                                                                            | —     | Delete a constraint from a sketch.                            |

Use geometry indices returned by the sketch tools. Point indices 1, 2 and
3 identify start, end and center where applicable. The default −1 refers
to the whole geometry. For a diameter constraint, pass
`constraint_type="Diameter"` with the geometry index and a numeric
`value` to `add_sketch_constraint`.

## Spreadsheet tools

| Tool                         | Arguments                                                                                                                                                 | Flags | Purpose                                                    |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---------------------------------------------------------- |
| `spreadsheet_create`         | `name?: string`, `doc_name?: string`                                                                                                                      | —     | Create a new Spreadsheet object.                           |
| `spreadsheet_set_cell`       | `spreadsheet_name: string`, `cell: string`, `value: string/integer/number`, `doc_name?: string`                                                           | —     | Set the value of a cell in a spreadsheet.                  |
| `spreadsheet_get_cell`       | `spreadsheet_name: string`, `cell: string`, `doc_name?: string`                                                                                           | —     | Get the value of a cell in a spreadsheet.                  |
| `spreadsheet_set_alias`      | `spreadsheet_name: string`, `cell: string`, `alias: string`, `doc_name?: string`                                                                          | —     | Set an alias for a cell in a spreadsheet.                  |
| `spreadsheet_get_aliases`    | `spreadsheet_name: string`, `doc_name?: string`                                                                                                           | —     | Get all aliases defined in a spreadsheet.                  |
| `spreadsheet_clear_cell`     | `spreadsheet_name: string`, `cell: string`, `doc_name?: string`                                                                                           | —     | Clear a cell and its alias.                                |
| `spreadsheet_bind_property`  | `spreadsheet_name: string`, `alias: string`, `target_object: string`, `target_property: string`, `doc_name?: string`                                      | —     | Drive a property from an alias using a FreeCAD expression. |
| `spreadsheet_get_cell_range` | `spreadsheet_name: string`, `start_cell: string`, `end_cell: string`, `doc_name?: string`                                                                 | —     | Get values from a range of cells in a spreadsheet.         |
| `spreadsheet_import_csv`     | `spreadsheet_name: string`, `file_path: string`, `delimiter: string=","`, `start_cell: string="A1"`, `doc_name?: string`                                  | File  | Import data from a CSV file into a spreadsheet.            |
| `spreadsheet_export_csv`     | `spreadsheet_name: string`, `file_path: string`, `delimiter: string=","`, `max_row_limit: integer=1000`, `max_col_limit: integer=52`, `doc_name?: string` | File  | Export spreadsheet data to a CSV file.                     |

### Aliases and computed values

1. Set `A1` to `25 mm` with `spreadsheet_set_cell`. Its `computed` result
   is `{"value": 25.0, "unit": "mm"}`.
2. Assign `BoxLength` to `A1` with `spreadsheet_set_alias`. Check
   `spreadsheet_get_aliases` for `{"BoxLength": "A1"}` in `aliases`.
3. Set `B1` to `=BoxLength * 2`. Reading it with `spreadsheet_get_cell`
   returns the stored formula in `value` and
   `{"value": 50.0, "unit": "mm"}` in `computed`.
4. Bind `BoxLength` to a box's `Length` with `spreadsheet_bind_property`.
   Write `3 cm` to `BoxLength`. The box length becomes 30 mm and the
   formula recalculates to 60 mm.

Read, write or clear a cell by address or existing alias. Clearing removes
the alias. A lookup error fails the tool. An unaliased cell has `alias: null`
and a blank cell has `computed: null`. If a cell write cannot read back or
convert its result, the tool attempts to roll back its own transaction.

Single cells and ranges use the same computed values. Quantities use
FreeCAD's internal units regardless of display preferences. For example,
`12.5 deg` returns `{"value": 12.5, "unit": "deg"}`. Ordinary numbers and
text remain scalars. Integers outside the signed 32-bit XML-RPC range use
decimal strings. For literal text inside a formula use FreeCAD's double
angle brackets, as in `=<<steel>>`.

## Draft tools

| Tool                          | Arguments                                                                                                                                                                                                                  | Flags | Purpose                                                        |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | -------------------------------------------------------------- |
| `draft_shapestring`           | `text: string`, `font_path?: string`, `size: number=10.0`, `position?: number[]`, `name?: string`, `doc_name?: string`                                                                                                     | File  | Create a ShapeString (3D text geometry) using Draft workbench. |
| `draft_list_fonts`            | —                                                                                                                                                                                                                          | —     | List available font files on the system.                       |
| `draft_shapestring_to_sketch` | `shapestring_name: string`, `body_name?: string`, `plane: string="XY_Plane"`, `sketch_name?: string`, `doc_name?: string`                                                                                                  | —     | Convert a ShapeString to a Sketch for use with PartDesign.     |
| `draft_shapestring_to_face`   | `shapestring_name: string`, `name?: string`, `doc_name?: string`                                                                                                                                                           | —     | Convert text outlines to a face for Part operations.           |
| `draft_text_on_surface`       | `text: string`, `target_face: string`, `target_object: string`, `depth: number=2.0`, `font_path?: string`, `size: number=10.0`, `position?: number[]`, `operation: string="engrave"`, `name?: string`, `doc_name?: string` | File  | Engrave or emboss text on the selected face.                   |
| `draft_extrude_shapestring`   | `shapestring_name: string`, `height: number=10.0`, `direction?: number[]`, `name?: string`, `doc_name?: string`                                                                                                            | —     | Extrude a ShapeString to create a 3D solid text object.        |

`draft_shapestring` returns the internal object `name` for use with other tools. `draft_shapestring_to_sketch` accepts that
internal name or an unambiguous label, preserves closed text contours, and
reports conversion failures instead of returning an incomplete sketch. The
converted sketch is a snapshot. Editing the original ShapeString does not
update it. Check placement and view direction before cutting or embossing.
Use `recompute_document` and inspect any reported invalid objects before
saving or exporting.

For a 100 × 50 × 20 mm box, inspect the face names and use the intended
face for engraving. For example, if the top face is `Face6`, pass these
arguments to `draft_text_on_surface`.

```json
{"text":"SAMPLE","target_face":"Face6","target_object":"Box","depth":1.5,"size":8,"operation":"engrave"}
```

Use `"emboss"` for raised text.

## Validation tools

| Tool                | Arguments                                                                                                 | Flags    | Purpose                                                           |
| ------------------- | --------------------------------------------------------------------------------------------------------- | -------- | ----------------------------------------------------------------- |
| `validate_object`   | `object_name: string`, `doc_name?: string`                                                                | —        | Check the health and validity of a FreeCAD object.                |
| `validate_document` | `doc_name?: string`                                                                                       | —        | Check the health of all objects in a FreeCAD document.            |
| `undo_if_invalid`   | `doc_name?: string`                                                                                       | —        | Attempt to undo the latest operation if the document is invalid.  |
| `safe_execute`      | `code: string`, `doc_name?: string`, `validate_after: boolean=true`, `auto_undo_on_failure: boolean=true` | Optional | Run reviewed Python with optional validation and undo on failure. |

### Recompute diagnostics

Use `recompute_document` to process pending changes. Use `recompute` to
touch every local object first. Its `touch_count` counts explicit touches.
Both tools return `success: false` when recompute fails or the resulting
model has detected errors, including errors that were already present.
Check `error` even when the bridge request completed.

`validate_document` and `validate_object` inspect current state without
touching or recomputing the model. A touched object may still have a valid
old shape. Check `recompute_needed` separately.

All four tools return a `diagnostics` list. Each failing object has a
document-qualified identity, label, type, FreeCAD `state` flags,
`status_text`, `error_messages` and these details.

- `change` distinguishes a newly observed failure or FreeCAD error state
  (`new`) from an existing failure with different details (`changed`) or
  the same details (`pre_existing`). A switch between `Invalid` and `Error`
  counts as a change even when the status text stays the same. A change
  to `Touched` alone does not. Read-only validation reports `current`.
- `broken_references` gives the property and reason, with the target and
  subelement when known. Checks cover missing inputs on failed Cuts,
  Fuses, Commons, Pads and Pockets, and direct numbered Face, Edge and
  Vertex references in subelement links.
- `affected_dependents` lists direct and transitive consumers from FreeCAD's
  incoming links. Inspect these objects after repairing the source. A
  consumer can still be valid. Each list stops at 128 distinct objects.
  Document results share a limit of 1,024 entries across all lists.
  When `dependents_truncated` is true, the list is incomplete and may
  be empty. Use `validate_object` for that source to inspect it separately.

For example, if a Cut already lacks a Tool and a Pad fails during recompute,
inspect the Pad's `new` entry and the Cut's `pre_existing` entry separately.
A sketch containing only construction geometry can be valid without an
output shape. The Pad still needs usable geometry. Inspect its status and
profile, then validate the affected objects after fixing the sketch.

The comparison spans one recompute call. For a longer editing session, run
`validate_document` before editing too. Timing alone does not establish
which operation caused an error. Do not undo an unrelated edit to fix an
older failure. These diagnostics do not verify feature intent, every mapped
subelement path or arbitrary expressions.

Document checks include upstream dependencies in other documents. The
validation counts and legacy name lists cover the selected document only.
A broken reference can fail validation even when FreeCAD reports `Valid`
and the old shape is valid. Read `diagnostics` for the complete set of
detected failures. The recompute tools retain compact `invalid_objects`
records. If inspection itself fails, check the tool error or validation
summary before interpreting an empty list.

Check undo history before using `undo_if_invalid`. Existing errors can
predate the last action. A document transaction cannot undo files or
network access. Code in `safe_execute` runs with the FreeCAD user's privileges.

## View tools

| Tool                    | Arguments                                                                                          | Flags | Purpose                                                         |
| ----------------------- | -------------------------------------------------------------------------------------------------- | ----- | --------------------------------------------------------------- |
| `get_screenshot`        | `view_angle: string="Isometric"`, `width: integer=800`, `height: integer=600`, `doc_name?: string` | GUI   | Return a base64 PNG in `data` with status and dimensions.       |
| `get_screenshot_image`  | `view_angle: string="Isometric"`, `width: integer=800`, `height: integer=600`, `doc_name?: string` | GUI   | Return an image block and metadata for an image-capable client. |
| `set_view_angle`        | `view_angle: string`, `doc_name?: string`                                                          | GUI   | Set the 3D view angle.                                          |
| `fit_all`               | `doc_name?: string`                                                                                | GUI   | Fit all objects in the current view.                            |
| `zoom_in`               | `factor: number=1.5`, `doc_name?: string`                                                          | GUI   | Zoom in the 3D view.                                            |
| `zoom_out`              | `factor: number=1.5`, `doc_name?: string`                                                          | GUI   | Zoom out the 3D view.                                           |
| `set_camera_position`   | `position: number[]`, `look_at?: number[]`, `doc_name?: string`                                    | GUI   | Set the camera position and orientation.                        |
| `set_object_visibility` | `object_name: string`, `visible: boolean`, `doc_name?: string`                                     | GUI   | Show or hide the object.                                        |
| `set_display_mode`      | `object_name: string`, `mode: string`, `doc_name?: string`                                         | GUI   | Set the display mode of a FreeCAD object.                       |
| `set_object_color`      | `object_name: string`, `color: number[]`, `doc_name?: string`                                      | GUI   | Set the color of a FreeCAD object.                              |
| `list_workbenches`      | —                                                                                                  | —     | List all available FreeCAD workbenches.                         |
| `activate_workbench`    | `workbench_name: string`                                                                           | GUI   | Activate a FreeCAD workbench.                                   |

For `view_angle`, choose `Isometric`, `Front`, `Back`, `Top`, `Bottom`,
`Left`, `Right` or `FitAll`. Screenshots fit the model and restore the
camera after capture. Both tools take pixel dimensions and neither writes
to a caller-specified path. For visual inspection, call
`get_screenshot_image` with `{"view_angle":"Front"}`. A failed capture
returns a tool error there. Check `success` and `error` on `get_screenshot`.

Choose a name from `list_workbenches`, such as `PartWorkbench`,
`PartDesignWorkbench`, `SketcherWorkbench`, `DraftWorkbench` or
`MeshWorkbench`. A headless list may contain fallback names.

## Export tools

| Tool          | Arguments                                                                                         | Flags | Purpose                          |
| ------------- | ------------------------------------------------------------------------------------------------- | ----- | -------------------------------- |
| `export_step` | `file_path: string`, `object_names?: string[]`, `doc_name?: string`                               | File  | Export objects to STEP format.   |
| `export_stl`  | `file_path: string`, `object_names?: string[]`, `doc_name?: string`, `mesh_tolerance: number=0.1` | File  | Export objects to STL format.    |
| `export_3mf`  | `file_path: string`, `object_names?: string[]`, `doc_name?: string`, `mesh_tolerance: number=0.1` | File  | Export objects to 3MF format.    |
| `export_obj`  | `file_path: string`, `object_names?: string[]`, `doc_name?: string`, `mesh_tolerance: number=0.1` | File  | Export objects to OBJ format.    |
| `export_iges` | `file_path: string`, `object_names?: string[]`, `doc_name?: string`                               | File  | Export objects to IGES format.   |
| `import_step` | `file_path: string`, `doc_name?: string`                                                          | File  | Import a STEP file into FreeCAD. |
| `import_stl`  | `file_path: string`, `doc_name?: string`                                                          | File  | Import an STL file into FreeCAD. |

### Verified exports

STEP, IGES, STL, OBJ and 3MF exports recompute the document and reject
missing, empty or invalid selections. They check dependency states too.
A failed fillet can leave a Body with a valid but stale shape.
Mesh formats require triangles for each selected object and a finite
positive `mesh_tolerance`.

Use internal names in `object_names`. The GUI defaults to visible shapes.
Headless sessions include hidden shapes too. Automatic selection skips
reference axes, planes and points. A selected PartDesign Body takes
precedence over its children, even if its Tip is visible. To export a
child alone, name it without the Body. Select the final result explicitly
to exclude unrelated shapes or intermediate Part operations.

The destination is on the FreeCAD host. Review the intended path and
document. The directory must exist and allow creation and replacement.
The tool writes in a private subdirectory of the destination directory, checks
for fresh nonempty output and replaces the destination atomically.
It checks STEP and IGES end markers, binary STL length and facet count,
OBJ face count and final newline, and the 3MF archive and checksums.
A failed check leaves the previous file in place. An existing symlink
continues to point to the resolved file. New files use the writer's normal
creation permissions. On POSIX, replacements retain the existing read,
write and execute bits. Replacement can change ownership and ACLs or
break hard links. Avoid concurrent writers.
The tool checks for changes before replacement but cannot lock out
another process.

Check `path`, `object_count` and `size_bytes` on success. A nonempty file
does not establish geometric fidelity. For critical exchanges, reopen
the file in the target application and verify the dimensions and solids.

## CAM tools

Build CAM jobs without the interactive job editor. Available operations and dressups
depend on the FreeCAD version and GUI availability. Use `cam_get_capabilities`
and `cam_describe_type` to discover the options. CAM requires a compatible
Robust MCP Bridge workbench. The simulation and path inspection fixes below
require workbench 0.8.2 or later. After updating, restart FreeCAD.

| Tool                         | Arguments                                                                                                                                                                                                                                                                                              | Flags | Purpose                                                                    |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----- | -------------------------------------------------------------------------- |
| `cam_get_capabilities`       | —                                                                                                                                                                                                                                                                                                      | —     | List what the CAM workbench offers in the connected FreeCAD.               |
| `cam_list_tool_library`      | `library?: string`                                                                                                                                                                                                                                                                                     | —     | List FreeCAD's tool libraries, their tool bits and the tool shapes.        |
| `cam_analyze_model`          | `object_name: string`, `doc_name?: string`, `face_types?: string[]`                                                                                                                                                                                                                                    | —     | List a model's faces and drillable holes, to choose operation Base faces.  |
| `cam_create_job`             | `model_objects: string[]`, `doc_name?: string`, `label?: string`, `template?: string`, `model_offset?: number[]`, `stock?: object`, `default_tool_controller: boolean=true`, `properties?: object`                                                                                                     | File  | Create a CAM job with optional template, offset and stock.                 |
| `cam_set_stock`              | `kind?: string`, `job_name?: string`, `doc_name?: string`, `extent_neg?: number[]`, `extent_pos?: number[]`, `size?: number[]`, `radius?: number`, `height?: number`, `placement?: object`, `material?: string`                                                                                        | —     | Replace a job's stock and/or assign the stock material.                    |
| `cam_add_tool_controller`    | `tool: object`, `job_name?: string`, `doc_name?: string`, `tool_number?: integer`, `label?: string`, `spindle_speed?: number`, `spindle_dir?: string`, `horiz_feed?: string`, `vert_feed?: string`, `properties?: object`, `expressions?: object`, `feeds_speeds: string="preset"`, `op_type?: string` | File  | Add a bit and configure feeds and speeds using presets or explicit values. |
| `cam_feeds_speeds`           | `job_name?: string`, `doc_name?: string`, `tool_controllers?: string[]`, `mode: string="preset"`, `op_type?: string`, `apply: boolean=false`                                                                                                                                                           | —     | Compare against presets and optionally apply them.                         |
| `cam_remove_tool_controller` | `tool_controller: string`, `doc_name?: string`                                                                                                                                                                                                                                                         | —     | Remove a tool controller (and its tool bit) that no operation uses.        |
| `cam_add_operation`          | `op_type: string`, `job_name?: string`, `tool_controller?: string`, `base?: object[]`, `properties?: object`, `expressions?: object`, `name?: string`, `label?: string`, `doc_name?: string`, `source_operations?: string[]`                                                                           | —     | Add an operation such as Profile, Pocket or Drilling.                      |
| `cam_add_dressup`            | `dressup_type: string`, `base_operation: string`, `properties?: object`, `expressions?: object`, `tag_count?: integer`, `label?: string`, `doc_name?: string`                                                                                                                                          | —     | Add a dressup to an operation (or to another dressup).                     |
| `cam_describe_type`          | `type_name: string`, `kind: string="operation"`, `groups?: string[]`, `include_hidden: boolean=false`                                                                                                                                                                                                  | —     | List every option of an operation or dressup type with its defaults.       |
| `cam_get_properties`         | `object_name: string`, `groups?: string[]`, `include_hidden: boolean=false`, `doc_name?: string`                                                                                                                                                                                                       | —     | Read all properties of a CAM object with their metadata.                   |
| `cam_set_properties`         | `object_name: string`, `values?: object`, `expressions?: object`, `recompute: boolean=true`, `doc_name?: string`                                                                                                                                                                                       | —     | Set properties of any CAM object, with validation.                         |
| `cam_set_operation_order`    | `order: string[]`, `job_name?: string`, `doc_name?: string`                                                                                                                                                                                                                                            | —     | Reorder the operations for posting.                                        |
| `cam_inspect_job`            | `job_name?: string`, `doc_name?: string`                                                                                                                                                                                                                                                               | —     | Inspect models, stock, controllers, operations and postprocessor.          |
| `cam_inspect_path`           | `object_name: string`, `gcode_lines: integer=0`, `doc_name?: string`                                                                                                                                                                                                                                   | —     | Summarize the toolpath of one operation or dressup.                        |
| `cam_post_process`           | `job_name?: string`, `post_processor?: string`, `post_args?: string`, `output_file?: string`, `split_files: boolean=true`, `use_job_output: boolean=false`, `return_lines: integer=0`, `doc_name?: string`, `overwrite: boolean=false`                                                                 | File  | Post-process a job to G-code and optionally write it to a file.            |
| `cam_export_job_template`    | `file_path: string`, `job_name?: string`, `include_tool_controllers: boolean=true`, `include_stock: boolean=true`, `include_setup_sheet: boolean=true`, `include_post: boolean=true`, `doc_name?: string`                                                                                              | File  | Save job settings as a FreeCAD job template.                               |
| `cam_check_job`              | `job_name?: string`, `report_file?: string`, `images: boolean=false`, `doc_name?: string`                                                                                                                                                                                                              | File  | Collect job findings with an optional report.                              |
| `cam_simulate`               | `job_name?: string`, `operations?: string[]`, `resolution?: number`, `compare_with_model: boolean=true`, `result_file?: string`, `show_result: boolean=false`, `doc_name?: string`                                                                                                                     | File  | Simulate material removal and check for cuts into the part.                |
| `cam_place_model`            | `job_name?: string`, `rotate?: object`, `face_up?: object`, `origin?: object`, `move?: number[]`, `doc_name?: string`                                                                                                                                                                                  | —     | Move or rotate a model in the job for a new setup.                         |
| `cam_import_tool_library`    | `file_path: string`, `library_id?: string`, `label?: string`, `overwrite: boolean=false`                                                                                                                                                                                                               | File  | Import .fctl or Camotics JSON with its tool bits.                          |
| `cam_export_tool_library`    | `library: string`, `file_path: string`                                                                                                                                                                                                                                                                 | File  | Choose .fctl, Camotics .json or LinuxCNC .tbl by file extension.           |

For reviewed G-code output, set `output_file` explicitly and pass
`split_files=false`. Job-defined paths and split output cannot currently
be reviewed as individual targets. The job and split behaviors described
below apply only with the explicit server-side file review override.

Always independently review generated G-code and verify it in a suitable machine
simulator before running it. The included voxel simulation is top-down and
three-axis only. It does not model feeds, tool holders, or machine collisions.
Explicit output files are protected from overwrite unless `overwrite=true`.
On POSIX systems, new output files respect the process umask and are never
world-writable. Replacing an existing file preserves its permission bits.
Replacement creates a new file and does not guarantee preservation of its
previous owner, group, or access-control list. Review those settings when they
matter to your workflow.

For secure staging, the POSIX output directory and its ancestors must be owned
by the current user or root and must not be writable by other users unless the
sticky bit is set. If needed, export to a private directory and copy the
verified program to the destination.

Split output is prepared before publication. Publication is not atomic as a
group. If publication fails partway through, some files may already exist.
Inspect the output directory before using any of the files.
If a filesystem cannot publish a new file atomically without replacing an
existing one, select another output location and copy the verified program.

With `use_job_output=true`, `cam_post_process` writes files where FreeCAD's Post
Process command would, named by the job's output pattern
(`Job.PostProcessorOutputFile`, e.g. `%D/%S-%t-%d.nc`). On FreeCAD 26.3+ a job
with a machine (`Job.Machine`, a `.fcm` file in `CamAssets/Machines`) gets its
post processor and options from the machine.

In FreeCAD 26.3+, a tool bit can carry presets (cutting speed
and chipload per stock material and operation type, the tool editor's
"Presets" tab). `cam_add_tool_controller` applies the preset matching the
job's stock material (`cam_set_stock(material=...)`, choices in
`cam_get_capabilities` `stock_materials`), as the tool controller's "Feeds
and Speeds Wizard" does. `feeds_speeds="resolver"` also allows FreeCAD's
fallback to the material's generic surface speed. `"none"` turns it off.

Pass explicit units for `horiz_feed` and `vert_feed` in
`cam_add_tool_controller`. A bare feed value means mm/s. For a value in
millimetres per minute, include the unit, for example `"800 mm/min"`.
`cam_inspect_path` returns raw path G-code in FreeCAD internal units
(mm and mm/s) and a separate `feeds_mm_per_min` summary in mm/min.

`cam_add_operation` also creates Comment, Stop, Copy, Array and SimpleCopy
(`source_operations=[...]`). `cam_add_dressup` supports Boundary2, Mirror and
PlungeMilling (FreeCAD 26.3+, GUI only). LeadInOut, RampEntry, Dragknife,
AxisMap and ZCorrect also require the GUI.

The CAM tools are tested with FreeCAD 1.0, 1.1, 26.3 and
the weekly builds. FreeCAD 1.0 keeps tool bits as files, so it takes
`tool={"shape": ...}` or `{"bit_file": ...}`. Library bits and tool library
import/export need FreeCAD 1.1+. Known FreeCAD bugs are reported in
`known_freecad_issues`. Without the GUI,
FreeCAD before 26.3 cannot add an operation to a job with several tool
controllers (`tc-console-mode`), and FreeCAD 1.0 cannot create hole
operations such as Drilling from a script (`hole-op-create`).

### Checking CAM paths and simulated cuts

1. Run `cam_inspect_job` or `cam_inspect_path`. The tool follows active
   operations in job order to recover the starting position, plane, feed and
   drill retract mode. `cut_bound_box` covers the tool center along feed moves,
   including arc extrema. Investigate any incomplete analysis or rapid XY
   move below the stock top. A low traverse may pass through a cleared pocket.
2. Run `cam_simulate` on the whole job first. It starts at X0 Y0 at the stock
   top and estimates removed volume in mm³ by comparing uncut and cut voxel
   meshes. When selecting operations, each starts with the position and modes
   it would have in the full job. Skipped operations leave the stock intact,
   so a pocket cleared by an earlier operation may still contain material.
3. Read `model_check.status` and `checked_points` before interpreting
   `gouge.found`. An `inconclusive` check had no comparable samples. Check
   placement and `model_points_outside_stock`. Points outside stock or near
   outlines and steps are excluded from both gouge and material-left results.
   Even a `checked` result can cover only part of the model. Overlapping parts
   share a single top surface. `material_left_on_part_max` reports the largest
   excess height.
4. For small features, rerun with finer `resolution`. A gouge must exceed
   `model_check.tolerance` (1.25 times the voxel size). At 0.2 mm resolution,
   the vertical threshold is 0.25 mm. Narrow cuts can fall between samples.
   The grid is capped at 250,000 points, so reducing the voxel size may leave
   the horizontal spacing (`grid_step`) unchanged on large models.
   `gouge.worst` lists up to ten locations in mm.

FreeCAD simulates a vertical tool from above. XY, ZX and YZ arcs and helices
are approximated with line segments. Drilling cycles model the hole envelope,
including G98/G99 retract heights, without individual pecks or dwell time.
Unsupported motion stops simulation. The comparison cannot assess undercuts,
internal voids, tool holders or machine collisions. Verify the posted program
separately before machining. Update the Robust MCP Bridge in FreeCAD's Addon
Manager and restart FreeCAD to pick up changes to the simulation engine.

## Macro tools

| Tool                         | Arguments                                                            | Flags          | Purpose                                                    |
| ---------------------------- | -------------------------------------------------------------------- | -------------- | ---------------------------------------------------------- |
| `list_macros`                | —                                                                    | —              | List names, paths, descriptions and system status.         |
| `run_macro`                  | `macro_name: string`, `args?: object`                                | Optional       | Execute the locally captured version with named arguments. |
| `create_macro`               | `name: string`, `code: string`, `description: string=""`             | Optional, File | Create a user macro with standard imports.                 |
| `read_macro`                 | `macro_name: string`                                                 | File           | Read a user or system macro without running it.            |
| `delete_macro`               | `macro_name: string`                                                 | File           | Delete a user macro. System macros are protected.          |
| `create_macro_from_template` | `name: string`, `template: string="basic"`, `description: string=""` | Optional, File | Create a new macro from a predefined template.             |

Supply macro names without paths or the `.FCMacro` extension. Templates are
`basic` (imports), `part` (Part operations), `sketch` (Sketcher),
`gui` (dialog) and `selection` (selected objects).

To develop a macro, ask your assistant to read and explain the existing
version first. For example, ask it to inspect `ExportSTL` and propose a
version that also exports STEP. Create a separately named copy and review
the source and arguments before testing it on a disposable document. Check
the console for errors. A new selection macro might compute a combined
bounding box and add 5 mm of clearance on each side.

FreeCAD reviews a captured copy before execution by default. Unsupported
connections return `ReviewUnavailable`. Saved approvals
apply to a path and exact contents. Arguments and imported files can change.
See [macro review and saved versions](security.md#macro-review-and-saved-versions)
for local settings, timed bypasses and limitations.

## Utility tools

| Tool                       | Arguments                                                                        | Flags | Purpose                                                 |
| -------------------------- | -------------------------------------------------------------------------------- | ----- | ------------------------------------------------------- |
| `undo`                     | `doc_name?: string`                                                              | —     | Undo the last operation.                                |
| `redo`                     | `doc_name?: string`                                                              | —     | Redo the last undone operation.                         |
| `get_undo_redo_status`     | `doc_name?: string`                                                              | —     | Get the current undo/redo status.                       |
| `list_parts_library`       | —                                                                                | —     | List available parts from the FreeCAD parts library.    |
| `insert_part_from_library` | `part_path: string`, `name?: string`, `position?: number[]`, `doc_name?: string` | File  | Insert a part from the parts library into the document. |

## Handling failures

For tool calls, check the result's `isError` flag (`is_error` in the Python
SDK). For example, a missing sketch returns `Error executing tool get_sketch_info: Sketch
not found: 'Base'`. Use `list_objects` to check the internal object name and
supply the intended `doc_name`. A failed list request does not mean the document
is empty. For tools with a structured status such as `get_screenshot`, also
check the returned `success` and `error` fields.

- **Connection failure** — Start the Robust MCP Bridge in FreeCAD, check the
  mode and pairing, and run `freecad-mcp --check`.
- **Timeout** — A request that expired before sending or was cancelled while
  queued did not execute. [Check the original ID](#recovering-after-a-timeout)
  if execution may have started. Inspect the model and
  any output files before retrying. The server cannot guarantee a rollback.
- **Unexpected failure** — Check the server logs. Ordinary tool failures omit
  Python traceback frames. Explicit code and macro execution tools can return
  diagnostic output, including local paths.
