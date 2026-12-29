# MCP resources and prompts

Use this reference to read FreeCAD state and request reusable instructions
from a connected MCP client. Resources return data. Prompts return guidance
for a task. To perform an operation, see the [tool catalog](tools.md).

## Discovery

The server registers **10 fixed resources**, **3 resource templates** and
**12 prompts**. How you request them depends on the client. A client may
expose a resource browser, a prompt menu or only a subset of MCP features.

| MCP request                | What to use it for                                      |
| -------------------------- | ------------------------------------------------------- |
| `resources/list`           | Discover fixed resource URIs.                           |
| `resources/templates/list` | Find URI patterns that accept document or object names. |
| `resources/read`           | Fetch JSON text at a concrete URI.                      |
| `prompts/list`             | Discover prompt names and argument requirements.        |
| `prompts/get`              | Request prepared messages for a prompt.                 |

The `freecad://capabilities` resource describes the full catalog, including
optional tools. Check `tools/list` for the tools enabled in the current
session. Reading resource data can involve a FreeCAD query through the
bridge. Some results include local paths, document properties or console
output. Review [what leaves the machine](security.md#data-leaving-the-machine)
before sharing results with an external service.

## Fixed resources

| URI                            | JSON content                                                                                            |
| ------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `freecad://capabilities`       | Tool categories, names and key parameters, resource URIs, prompts and example workflows.                |
| `freecad://best-practices`     | API patterns, compatibility notes, validation guidance and common pitfalls.                             |
| `freecad://version`            | FreeCAD version, build details, Python version and GUI availability.                                    |
| `freecad://status`             | Connection state, mode, FreeCAD version, GUI availability, last ping latency and error.                 |
| `freecad://documents`          | Open documents with internal names, labels, paths, object counts, modification state and active object. |
| `freecad://active-document`    | Active document details including object names, or `null` if none is active.                            |
| `freecad://workbenches`        | Workbench names, labels and active flags. Headless results can include fallback names.                  |
| `freecad://workbenches/active` | Active workbench name and label, or `null`.                                                             |
| `freecad://macros`             | Macro names, file paths, descriptions and system flags.                                                 |
| `freecad://console`            | Up to 100 recent lines and their count, or an error if history is unavailable.                          |

## Resource templates

Replace the placeholders with the internal `name` values returned by FreeCAD.
A display label may differ from the name.

| URI template                              | JSON content                                                               |
| ----------------------------------------- | -------------------------------------------------------------------------- |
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
