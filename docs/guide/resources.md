# MCP resources and prompts

Use this reference to read FreeCAD state and request reusable instructions
from a connected MCP client. Resources return data. Prompts return guidance
for a task. To perform an operation, see the [tool catalog](tools.md).

## Discovery

The server registers **12 fixed resources**, **6 resource templates** and
**12 prompts**. How you request them depends on the client. A client may
expose a resource browser, a prompt menu or only a subset of MCP features.

| MCP request                | What to use it for                                      |
| -------------------------- | ------------------------------------------------------- |
| `resources/list`           | Discover fixed resource URIs.                           |
| `resources/templates/list` | Find URI patterns that accept names or search terms.    |
| `resources/read`           | Fetch JSON text at a concrete URI.                      |
| `prompts/list`             | Discover prompt names and argument requirements.        |
| `prompts/get`              | Request prepared messages for a prompt.                 |

The `freecad://capabilities` resource describes the full catalog, including
optional tools. Check `tools/list` for the tools enabled in the current
session. Reading resource data can involve a FreeCAD query through the
bridge. Some results include local paths, document properties or console
output. Review [what leaves the machine](security.md#data-leaving-the-machine)
before sharing results with an external service.

## Session discovery

For a client with resource support, start at `freecad://discovery`. It
returns counts by category, bridge mode, connection, GUI and FreeCAD version,
plus search limits and URI templates. When configured, `profiles` lists
the [selected profiles](../getting-started/configuration.md#tool-profiles).
Each read checks current registrations.
Only a status check needs the bridge. Search runs locally without a model.

1. Read `freecad://discovery/search/stp` to find both STEP import and export.
   Use `round-edges` for a multiword alias. Case and punctuation are ignored.
   Exact names rank first, followed by exact aliases, name and title terms,
   then broader metadata. Search normalizes common plurals and verbs and
   skips filler words. A prefix of four or more characters can match a name
   or title (`sketch-rectang`). `Part` never expands to `PartDesign`.
   Try `Part-extrusion` for a standalone shape or `extrude-sketch-into-body`
   for Pad. For inspect, edit and delete, you can append an object name
   and optionally a document name, as in `inspect-object-Stock_001-in-Bench`.
   Search does not check whether either exists. `remove-material-from-sketch`
   finds Pocket. Removing a Body is a separate operation. `remove-sketch`
   looks for whole-object deletion, while `remove-geometry-from-sketch`
   finds the tool that deletes a geometry element.
1. When no single tool matches, search can combine complete multiword tool
   names or aliases that together cover all remaining terms. For example,
   `body-pad-pocket` finds both operations. Results are ranked by coverage
   with tool names breaking ties. Use `and` between complete names or
   aliases to preserve order, as in `import-step-and-export-stl`.
   Complete titles such as `inspect-object-properties-and-shape` stay
   together. Each clause must match independently. Operations needed to
   cover each clause appear before alternatives. Use object identifiers
   in standalone searches.
   Search never runs the operations.
1. Check `total` and `truncated`. Narrow broad searches with more words.
   A query accepts up to 96 characters and eight words in one URI segment.
   Longer queries return `query_too_long`. Unmatched or punctuation-only
   queries return an empty list. Results contain at most eight matches.
   A multiword miss includes a `hint` and may suggest up to three registered
   names in `refinements`. Use them to narrow the next search. They do not
   satisfy the request or authorize a substitute. For example, an empty
   `export-DXF` result should not lead to exporting another format.
1. Read `freecad://discovery/schema/export_step` for the complete `tool`
   entry from `tools/list`, including `inputSchema`. Only exact registered
   names work. Missing names, disabled tools and aliases return
   `{"registered": false}`.

Each hit and registered schema includes an `availability` estimate.
`ready` means known session prerequisites pass. `blocked` identifies a
missing requirement, such as GUI access or FreeCAD 26.3 for the CAM feeds
and speeds lookup. `unknown` means status or a required field is unavailable.
`conditional` depends on arguments, local review or CAM installation.
Operation preparation and retained results require bridge support.
Check `review` for code, file or argument-dependent review. By default
review needs a GUI socket connection. For CAM options check
`cam_get_capabilities`. Discovery cannot grant approval, verify document
state or guarantee that a call will succeed.

## Workflow guidance

Read `freecad://discovery/workflows` for a small map of task names to URIs.
The discovery summary links to this index. Read one URI to get ordered
`steps` with a tool name, guidance, availability and review requirements.

- `freecad://discovery/workflows/sketch-to-step` covers a rectangular
  sketch, Pad, validation and STEP export. Follow only the steps that
  apply to the requested document, Body and sketch.
- `freecad://discovery/workflows/recompute-recovery` starts with the failed
  document and its original diagnostics. Inspect the source, confirm any
  property correction, read it back and recheck dependents. Use the same
  source `doc_name` and `object_name` for inspection, correction and read-back.
  Recompute and validate the original failing document by name.

Only the requested guide is returned. Look up individual schemas through
[session discovery](#session-discovery). The server checks bridge status
once, only after finding the task and all required tools. Reading a guide
never runs the steps or grants approval. Recheck if the session changes.
Stop on denial, failure or an uncertain edit. Check the
[operation outcome](tools.md#recovering-after-a-timeout) before deciding
what to do next. Never replay an uncertain mutation.

No steps are returned for an `unknown_workflow`, for `missing_tools`
(see `missing`), or for `workflow_unavailable` (see `blockers` for blocked
or unknown prerequisites). For example, default file review requires a
GUI socket bridge, so check the guide before starting the sketch.
A conditional step still requires its normal runtime checks.

### Selecting sketch targets

Guide reads do not inspect your open documents. Use `list_documents` to
resolve the request and pass the internal `doc_name` on every document
operation, even if another document is active.

| Request                                            | Client action                                                                                                                                                                            |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Use an existing document                           | Match the requested name. Skip `create_document`.                                                                                                                                        |
| Start a new document                               | Create it once and use its returned internal name.                                                                                                                                       |
| A named target is missing or several targets match | Stop and ask which target to use. Never silently switch to the active document or create a replacement.                                                                                  |
| Reuse a Body or sketch                             | Resolve internal names with `list_objects`. Check the sketch with `get_sketch_info`. Skip creation and any geometry already present. Stop if ownership or dimensions cannot be verified. |

Use the requested plane, origin, dimensions, constraints and Pad direction.
Convert the user's units to millimeters for length arguments. For example,
a requested width of 2 cm becomes `width=20`. Use this value only for that width. If the requested shape needs constraints beyond the rectangle
step, apply and verify those separately before padding. Validate before
export and pass only the intended Body in `object_names`.

## Fixed resources

| URI                             | JSON content                                                                                            |
| ------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `freecad://discovery`           | Registered counts, session state, search limits and schema lookup.                                      |
| `freecad://discovery/workflows` | Workflow task names and guide URIs without steps.                                                       |
| `freecad://capabilities`        | Tool categories, names and key parameters, resource URIs, prompts and example workflows.                |
| `freecad://best-practices`      | API patterns, compatibility notes, validation guidance and common pitfalls.                             |
| `freecad://version`             | FreeCAD version, build details, Python version and GUI availability.                                    |
| `freecad://status`              | Connection state, mode, version, GUI, latency, error and [bridge health](tools.md#bridge-health).       |
| `freecad://documents`           | Open documents with internal names, labels, paths, object counts, modification state and active object. |
| `freecad://active-document`     | Active document details including object names, or `null` if none is active.                            |
| `freecad://workbenches`         | Workbench names, labels and active flags. Headless results can include fallback names.                  |
| `freecad://workbenches/active`  | Active workbench name and label, or `null`.                                                             |
| `freecad://macros`              | Macro names, file paths, descriptions and system flags.                                                 |
| `freecad://console`             | Up to 100 recent lines and their count, or an error if history is unavailable.                          |

## Resource templates

For documents and objects, replace the placeholders with the internal `name` values returned by FreeCAD.
A display label may differ from the name.

| URI template                              | JSON content                                                               |
| ----------------------------------------- | -------------------------------------------------------------------------- |
| `freecad://discovery/search/{query}`      | Ranked registered tools with availability and review requirements.         |
| `freecad://discovery/schema/{name}`       | Full registered tool definition and availability by exact tool name.       |
| `freecad://discovery/workflows/{task}`    | One ordered guide or details of unmet session prerequisites.               |
| `freecad://documents/{name}`              | Name, label, path, object names, modification state and active object.     |
| `freecad://documents/{name}/objects`      | Each object's internal name, label, type ID and visibility.                |
| `freecad://objects/{doc_name}/{obj_name}` | Object properties, available shape data, children, parents and visibility. |

For example, to investigate a feature in an open document, read
`freecad://documents` first. If the response contains the following entry,
read `freecad://documents/Bracket/objects` to locate the feature.

```json
[
  {
    "name": "Bracket",
    "label": "Mounting bracket",
    "path": null,
    "object_count": 3,
    "is_modified": true,
    "active_object": "Pad"
  }
]
```

If the feature's name is `Pad`, request its details with this MCP message.

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "resources/read",
  "params": {"uri": "freecad://objects/Bracket/Pad"}
}
```

Check for protocol errors before parsing the returned text as JSON.
In the Python SDK, `read_resource()` can raise `MCPError`. Also check for a
nonempty `error` field in the parsed resource. For example, a document
closed after discovery can return `{"error":"Document 'Bracket' not found"}`.
An unavailable console history differs from an empty history.

## Prompt catalog

Use the names returned by `prompts/list`. An argument with a default can be
omitted. Only `design_part` requires an argument. The guidance does not
execute any operations or grant permission to run code.

| Prompt                     | Arguments                              | Guidance                                                            |
| -------------------------- | -------------------------------------- | ------------------------------------------------------------------- |
| `freecad_startup`          | —                                      | Check the connection, inspect the session and plan the first calls. |
| `freecad_guidance`         | `task_type="general"`                  | Get advice for a specific task.                                     |
| `design_part`              | `description`, `units="mm"`            | Plan a parametric part from a description.                          |
| `create_sketch_guide`      | `shape_type="rectangle"`, `plane="XY"` | Set up a 2D sketch.                                                 |
| `boolean_operations_guide` | —                                      | Choose between union, cut and intersection.                         |
| `export_guide`             | `target_format="STEP"`                 | Select an export workflow.                                          |
| `import_guide`             | `source_format="STEP"`                 | Plan a file import.                                                 |
| `analyze_shape`            | —                                      | Inspect shape measurements and geometry.                            |
| `debug_model`              | —                                      | Investigate model and feature errors.                               |
| `macro_development`        | —                                      | Develop and debug FreeCAD macros.                                   |
| `python_api_reference`     | —                                      | Look up common FreeCAD Python patterns.                             |
| `troubleshooting`          | —                                      | Diagnose connection and usage issues.                               |

The `freecad_guidance` choices are `general`, `partdesign`, `sketching`,
`boolean`, `export`, `cam`, `debugging` and `validation`. For example, a
client can request PartDesign guidance before creating a body.

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "prompts/get",
  "params": {
    "name": "freecad_guidance",
    "arguments": {"task_type": "partdesign"}
  }
}
```

## Adding a resource

Register handlers in
[`src/freecad_mcp/resources/freecad.py`](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/resources/freecad.py).
For a URI template, match each placeholder to a handler argument, resolve
the bridge inside the handler, and return JSON text. Keep discovery metadata
and tests synchronized with the new URI. See [contributing](../development/contributing.md).
