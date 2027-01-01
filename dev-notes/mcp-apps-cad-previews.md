# CAD previews in chat with MCP Apps

**Proposal · [Roadmap V8](freecad-mcp-ecosystem-roadmap.md#ranked-backlog)**

After an agent changes a model, the user should be able to inspect the
result in the conversation. Start with a native FreeCAD screenshot. In a
compatible host, let the user orbit, pan and zoom a read-only 3D snapshot
without asking the agent to move the FreeCAD camera.

For example, ask the agent to move two mounting holes 8 mm farther apart.
The final response reports the measured center distance and shows the
updated plate. Rotate it to check the underside. After a second edit, the
first preview should still show the original hole positions. An explicit
refresh creates a new snapshot.

V8 covers one solid, the viewer and its fallbacks. The remaining ideas
below need separate prioritization. All proposed tool names are provisional.

## What works today

- [View tools](../src/freecad_mcp/tools/view.py) expose
  `get_screenshot_image` as MCP image content with capture metadata.
  Keep `get_screenshot` available for callers that expect a dictionary.
  Check where each host actually displays the image. A tool result visible
  to the model may be collapsed or hidden from the user.
- The [shared capture operation](../src/freecad_mcp/bridge/screenshot.py)
  needs a GUI 3D view. It fits the document, saves a PNG and attempts to
  restore the camera and animation state even on failure. A full viewport
  can include unrelated objects. Label its scope and avoid capturing other
  content when the user requested only one object.
- The [export tools](../src/freecad_mcp/tools/export.py) already use
  `MeshPart.meshFromShape`. Test that operation independently of file
  export in each FreeCAD environment. Headless tessellation and WebGL
  inside a particular host remain open compatibility questions.

## When to present a result

Use the workflow guidance and [discovery defaults](../docs/development/contributing.md#discovery-comparison-and-defaults). Offer
one preview at the end of a modeling task or on explicit request. Avoid
capturing every intermediate operation or expanding every tool response.

1. Finish the edit using existing transaction and recompute rules. Report
   validation results and requested dimensions from FreeCAD. Distinguish
   failed, unchecked and successful checks.
1. Resolve the intended document and object. Capture only a confirmed
   result. If the edit timed out, reconcile its outcome before presenting
   any preview as the result. Never retry an edit to recover a preview.
1. Choose the best supported presentation below. Always return a short
   text summary with object identity, units, checks and any omissions.
   Keep presentation failures separate from the edit outcome.

| Available capabilities | Presentation |
| --- | --- |
| MCP Apps, WebGL and a supported solid | Interactive snapshot with a GUI image fallback when available |
| GUI and image support, including when WebGL fails | Native PNG, isometric by default or a view that exposes the change |
| Headless FreeCAD with verified tessellation and a compatible viewer | Interactive snapshot without a GUI screenshot |
| No usable visual path | Measured summary and the reason a preview is unavailable |

Keep native images for sketches, annotations and workbench display modes
that the mesh cannot represent. For an internal feature, use an appropriate
section or measured result when an exterior view would hide the change.

## Proposed architecture

Use the [MCP Apps extension](https://modelcontextprotocol.io/extensions/apps/overview)
on the Python server. Keep the existing FreeCAD bridge and pairing model.
The [Three.js example](https://github.com/modelcontextprotocol/ext-apps/blob/main/examples/threejs-server/README.md)
is a useful rendering reference. Ship fixed viewer code that accepts data
only. Build the frontend during development or packaging and include it
in the wheel so local stdio users need no separate server or Node runtime.

### Tool and data flow

1. Register one model-visible `preview_model` tool through the
   [shared catalog](../src/freecad_mcp/tools/catalog.py). Accept a document,
   an optional object, a bounded quality preset and an initial view. Ask
   for a target if multiple solids are plausible. Verify SDK support and
   host capability negotiation before advertising the UI resource
   `ui://freecad/model-viewer.html` through `_meta.ui.resourceUri`.
1. Capture the shape and identifying metadata together on FreeCAD's owning
   thread. Transfer plain mesh data to the server. Keep Qt and document
   objects inside FreeCAD. Reject a mixed result if the document changes
   between separate image and mesh captures.
1. Encode an immutable binary glTF (GLB) snapshot on the server. Return
   a compact result with an opaque snapshot ID, object name and label,
   bounds in mm, validation status and warnings. Keep vertex arrays and
   encoded GLB out of model-visible content and structured results.
1. Have the host load the bundled viewer in its sandbox. Use an
   [app-only tool](https://apps.extensions.modelcontextprotocol.io/api/documents/overview.html)
   such as `get_preview_mesh` to fetch bounded chunks by ID through the
   host. Verify the data stays out of model context. Fall back if a host
   cannot provide that separation.
1. Render locally with Three.js. Orbit, pan, zoom, fit and standard views
   should generate zero tool calls after loading. Closing FreeCAD should
   leave an already loaded view usable. On reload, report an expired
   snapshot explicitly instead of substituting the current model.

### Geometry and fidelity

GLB can carry meshes, materials and a scene hierarchy in one asset. STL
would lose component identity and color. Keep the parametric document in
FreeCAD. Compare a known asymmetric fixture against its rendered bounds,
axis orientation, hole positions and winding. Convert millimeters to glTF
meters and FreeCAD Z-up to glTF Y-up once. Test a nonzero placement to
catch transforms applied twice.

Choose tessellation tolerance from model size and a quality preset. Measure
the effect on small holes and curved faces. Label mesh measurements as
approximate. Query FreeCAD for authoritative dimensions, volume and shape
validity. A plausible rendering cannot establish any of those properties.

### Resource limits and trust

- Bound tessellation work, triangle count, encoded bytes, chunk size,
  concurrent captures and cache size per session and in total. Measure
  both bridge and host transport overhead, including base64 expansion.
  Reject oversized requests early and report any reduction in quality.
- Start with an in-memory cache with expiration and eviction. Authorize
  every retrieval against the originating session. App-only visibility
  controls discovery, not access. Reject foreign IDs and invalid ranges.
  Disable retrieval when session ownership cannot be established.
- Bundle dependencies locally, restrict the viewer's content security
  policy and reject external asset references. Treat labels as untrusted
  text. Give the viewer no filesystem paths, bridge credentials, direct
  FreeCAD connection or arbitrary code execution.
- Explain that geometry delivered to a host leaves the FreeCAD process.
  Respect existing permissions and review rules. Avoid logging geometry
  or persisting snapshots by default. Server eviction cannot remove
  copies already retained by a client.

## V8 delivery and acceptance

Use the [V1 plate fixture](../docs/development/contributing.md#independent-plate-geometry-fixture)
for reproducible comparisons. Split delivery into reviewable steps.

1. **Image workflow.** Confirm the user can locate the final PNG. Test
   camera and animation restoration on success and capture failure.
   Exercise a missing GUI and verify the edit still reports accurately.
1. **Host integration.** Render a bundled image view first. Check UI
   negotiation, tool discovery under V5 defaults, sandbox restrictions,
   app-only retrieval and fallback with an older client. Verify the
   installed wheel contains all assets and works offline.
1. **Single-solid viewer.** Demonstrate rotation after a measured edit
   in at least one real host. Check a second edit leaves the first view
   unchanged. Exercise WebGL failure, interrupted transfer, cache expiry,
   cross-session access, oversized geometry and server restart.

Start with Codex Desktop over stdio, then test Claude Desktop, VS Code
and a client without Apps support. Record exact versions, MCP transport,
FreeCAD version, GUI or headless mode and socket or XML-RPC bridge.
Record untested combinations explicitly. For each run capture where the
image appeared, WebGL availability, time to first view, triangle count,
bytes transferred, model-visible payload size and reload behavior.
Use those results to set limits and publish compatibility guidance.

## Follow-up work

- **Assemblies.** Preserve object names, labels, colors and placements.
  Exercise nested containers, links, hidden objects and PartDesign body
  tips. Avoid rendering intermediate features twice. Add component
  visibility, highlighting, edges, clipping planes and exploded views.
- **Comparison.** Capture a baseline before a requested change or reuse
  an earlier snapshot. Compare two snapshots with linked cameras and
  consistent scale. Start with side-by-side views. Highlight changed
  objects only when identity is reliable. Evaluate persistence separately.
- **Selection and feedback.** After M9, carry an explicit selection into
  the conversation with snapshot and document identity. Revalidate it
  after undo, recompute or document replacement. Coordinate with F1 for
  anchored comments. A click alone never authorizes an edit.
- **Editing and specialized views.** Evaluate reviewed parameter changes,
  CAM playback and FEM overlays separately. Keep the initial viewer
  read-only and require independent use cases and tests for each extension.
