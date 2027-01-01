# Robust MCP Server Release Notes

This history tracks server releases and their compatibility with the
workbench. See the [suite changelog](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/CHANGELOG.md)
for coordinated upgrades.

## Unreleased

- The standalone server now requires Python 3.13.18 or newer. Recreate older
  virtual environments and update the server path in your MCP client. The
  Docker image includes Python 3.13.18. The workbench continues to run with
  the Python bundled by each supported FreeCAD release.

## Version 0.8.2 (2026-12-24)

### Fixed

- MCP tools and resources now report expected FreeCAD failures without sending
  Python tracebacks. A failed document or object listing no longer looks like a
  successful empty result. Timeout messages distinguish cancelled requests from
  operations that may still be running. Thanks to @Pablomonte for the report,
  proposed fix and client regression test in
  [#310](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/310).
- The local Docker integration test now checks an authenticated FreeCAD
  version query using the same smoke test as CI.

### Changed

- CAM tool descriptions explain how selected operations inherit their starting
  state, how to interpret incomplete path summaries and when a model check
  has too few samples to draw a conclusion.
- The Quick Start covers installing the bridge through FreeCAD's Addon Manager,
  installing the server with pip, configuring assistants and updating both.

The CAM calculation fixes in
[#305](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/305)
run inside FreeCAD. Update **Robust MCP Bridge** to 0.8.2 and restart FreeCAD
as well as upgrading the server. Keep your existing pairing credentials.

## Version 0.8.1 (2026-12-16)

### Added

- `add_sketch_arc_ellipse` creates an elliptical arc with a specified center,
  rotation, semi-axis lengths and start and end parameters. Thanks to @ajwahab
  for [#295](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/295).
- `get_screenshot_image` returns an MCP image block and capture metadata for
  visual inspection. Existing `get_screenshot` calls keep their structured
  base64 result. Thanks to @haldunk for the image output proposal and tests in
  [#296](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/296).

### Maintenance

- Updated the development lockfile to `filelock` 4.3.0 for security fixes.
- The GUI compatibility check now recognizes two-part FreeCAD release tags
  when the application reports a zero patch version.

For the status message and malformed socket fixes, update the Robust MCP
Bridge workbench to 0.8.1 as well. Existing pairing credentials remain valid.

## Version 0.8.0 (2026-11-23)

Install Robust MCP Server 0.8.0 and Robust MCP Bridge 0.8.0 together for local
review in FreeCAD. Existing pairing credentials remain valid. These notes cover
the coordinated upgrade from 0.7.0, including the intervening workbench
releases.

### Added

- **Python and macro review.** With unsafe tools explicitly enabled, FreeCAD
  asks before running `execute_python`, `safe_execute`, or `run_macro` by
  default. Review the code and allow once or deny. Macro dialogs also show the
  resolved path, arguments, and SHA-256. FreeCAD executes the captured macro
  contents and can save a revocable approval for that exact path and contents.
  Saved approvals do not cover changed arguments or dependencies.
- **File-operation review.** Supported document opens and saves, CAD imports
  and exports, CSV, macro file operations, part libraries, fonts, and CAM
  files require review by default. The dialog shows the operation, requested
  and resolved paths, target details, and generated code. FreeCAD rechecks the
  file target before dispatch and verifies the identity of an existing target
  document where applicable. A separate local process can still change a file
  after the final check.
- **Review preferences and status.** The workbench exposes review preferences
  and an opt-in, time-limited bypass for repeat requests of the same kind.
  Preferences also let you inspect, locate, and remove saved macro approvals.
  A persistent indicator shows the bridge's permissions and active local
  bypasses. MCP clients receive advice about actions with potentially risky
  effects through tool annotations.
- **Private temporary files.** Screenshots and CAM report intermediates use
  per-user scratch directories with platform-specific access controls and
  cleanup after use. Windows scratch requires a filesystem with persistent
  ACL support.

### Changed

- **Socket is the default connection.** This applies to the MCP server and
  Docker image. Explicit XML-RPC configurations retain that transport. Local
  approval requires an authenticated socket and a GUI workbench. Supported
  file operations fail closed in XML-RPC, headless, embedded, and older
  workbench configurations unless the user explicitly sets
  `FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS=true` on the server.
- **CAM file review.** A single explicit post-processing output can be
  reviewed. Job-selected outputs and split outputs require the explicit
  file-review override. On FreeCAD 1.0, review shows the resolved CAM tool
  shape file, and reviewed tool overrides are limited to supported scalar
  properties.
- **Listener and generated-code hardening.** XML-RPC rejects browser
  `Origin` headers and non-loopback `Host` headers. Generated FreeCAD Python
  quotes or validates model-supplied values in several modeling, export,
  spreadsheet, and view tools.
- **Document save paths.** Saves use the canonical `.FCStd` suffix before
  review. The server appends the suffix if the provided path lacks that exact
  spelling, including when review is bypassed.

### Fixed

- Save and close the same document in one FreeCAD dispatch. A failed save
  leaves the document open, including when FreeCAD has only partially loaded
  the document.
- Report actual sketch degrees of freedom without calling the solver. Thanks
  to [thopman](https://github.com/thopman) for identifying the issue.
- Read console history from FreeCAD's GUI Report view. Queries accept 1–1,000
  lines and report an explicit error when console history is unavailable.
- Keep review decisions bound to the originating request and connection.
  Recheck expiry and revocation before execution and separate denial from
  review unavailability. A lost response after dispatch can leave the outcome
  unknown. The server avoids replaying that operation.
- Release unclaimed document reservations on disconnect. A queued review
  takes over its reservation and renews its expiry. Disconnecting its review
  connection cancels unclaimed work. Capture cancellation preserves other
  requests on the same connection. Discard streams when an interrupted
  request could leave an unread reply.
- Keep reviewed macro lookup bound to the approved target, clean up partial
  library and legacy CAM imports, and close temporary CAM report views on
  failure.
- Apply explicit CLI port overrides before environment validation and discover
  FreeCAD 1.1 and 1.0 under Windows Program Files when the executable is absent
  from PATH.

### Workbench updates shipped in 0.7.1 and 0.7.2

- The workbench manifest points to the `released` branch. Stable workbench
  archives are checked against that branch before publication.
- Workbench commands use the `RobustMCPBridge_` prefix to avoid conflicts.
  Reconfigure custom shortcuts that use the old command IDs. Direct-launch
  scripts isolate their imports, and a disabled bridge produces less startup
  output.

### Documentation and validation

- Added a security guide with screenshots of Python review, macro review,
  saved macro approvals, and the permissions warning. Updated setup, Docker,
  connection-mode, and tool documentation.
- Added regression coverage for review decisions and expiry, cancellation and
  reservation cleanup, resolved file targets, scratch permissions, generated-code
  escaping, and CAM behavior. The release tested the exact workbench and
  server packages for compatibility and verified the server on Linux, macOS,
  and Windows. CI also received dependency and workflow maintenance updates.

Approved code runs with the FreeCAD user's permissions. Direct paired clients
can still submit Python outside these tool-specific reviews.
[Security guide](https://spkane.github.io/freecad-addon-robust-mcp-server/0.8.0/guide/security/)

### Full change history

- [Server 0.7.0 to 0.8.0](https://github.com/spkane/freecad-addon-robust-mcp-server/compare/robust-mcp-server-v0.7.0...robust-mcp-server-v0.8.0)
- [Workbench 0.7.0 to 0.8.0](https://github.com/spkane/freecad-addon-robust-mcp-server/compare/robust-mcp-workbench-v0.7.0...robust-mcp-workbench-v0.8.0)
- [Published server release and PR list](https://github.com/spkane/freecad-addon-robust-mcp-server/releases/tag/robust-mcp-server-v0.8.0)
- [Published workbench release and PR list](https://github.com/spkane/freecad-addon-robust-mcp-server/releases/tag/robust-mcp-workbench-v0.8.0)

## Version 0.7.0 (2026-11-06)

This release updates both the MCP server and the Robust MCP Bridge. Install
compatible 0.7.0 or later versions of both components and pair the bridge before
connecting. Existing pairing credentials can be retained. This release migrates
to MCP Python SDK 2 and may require updating older MCP clients.

### Added

- Authenticated bridge pairing for the XML-RPC and socket transports, and
  required API-key authentication when using HTTP transport.
- CAM tools for jobs, operations, toolpath generation, simulation, and G-code
  post-processing. CAM operations depend on a compatible bridge, FreeCAD
  version, and GUI availability. Simulation covers top-down three-axis cuts;
  it does not model tool holders or collisions. Independently verify machine
  programs. LeadInOut, RampEntry, Dragknife, AxisMap, and ZCorrect require
  the GUI; Boundary2, Mirror, and PlungeMilling require FreeCAD 26.3 or later
  and the GUI.
- Broader Part, Part Design, Sketcher, spreadsheet, and Draft ShapeString tools.

### Changed

- The bridge executes Python with the FreeCAD user's permissions. Pairing
  restricts unauthenticated local clients but does not isolate malicious
  programs running under the same user account.
- The recommended transport is XML-RPC. Update both server and workbench when
  installing a new release. FreeCAD 1.0.2 is the compatibility floor; 1.1.4 or
  newer is recommended for security.

### Fixed

- Screenshot rendering, framing, camera restoration, and temporary-file cleanup.
- ShapeString identifiers, sketch attachment and contour conversion, and error
  reporting for invalid recomputes.
- Cross-version Part Design symmetry, external geometry, linked-property
  serialization, and configurable execution deadlines.

## Version 0.7.0-rc.4 (2026-11-01)

### Changed

- **CAM release compatibility**: This candidate is tested with the matching
  workbench candidate artifacts, including the Qt wrapper update in workbench
  rc.4.

## Version 0.7.0-rc.3 (2026-11-01)

### Added

- **CAM workbench tools**: 23 `cam_*` tools create and inspect CAM jobs,
  generate toolpaths, simulate material removal, and post-process G-code.
  The CAM implementation is installed with the compatible Robust MCP Bridge
  workbench. Availability varies by FreeCAD version and GUI mode: LeadInOut,
  RampEntry, Dragknife, AxisMap and ZCorrect require the GUI; Boundary2,
  Mirror and PlungeMilling require FreeCAD 26.3 or later and the GUI.
  The included simulation is limited to top-down three-axis cuts and does not
  model tool holders or collisions; independently verify machine programs.
- **Symmetric pocket support**: `pocket_sketch` now accepts a `symmetric`
  parameter that distributes the cut on both sides of the sketch plane. It
  uses the same `SideType` → `Midplane` → `Symmetric` property fallback
  chain as `pad_sketch`, `revolution_sketch`, and `groove_sketch`, so it
  works on FreeCAD 1.0.x and 1.1+ without deprecation warnings.

### Changed

- **Symmetric pocket termination guard**: `pocket_sketch(symmetric=True)` with
  a `type` whose termination FreeCAD 1.0.x ignores `Midplane` for (`UpToFirst`,
  `UpToFace`, `UpToLast`) is rejected on the `Midplane` fallback path with a
  clear error instead of silently producing a one-sided cut. FreeCAD 1.1+
  (`SideType`) and `symmetric=False` keep working with every termination mode.

### Fixed

- **Symmetric Part Design operations**: Pad, Revolution, and Groove now inspect
  FreeCAD's declared property list instead of using Python attribute probing,
  which is unreliable for dynamic FreeCAD properties. The tools prefer the
  current `SideType` property and retain `Midplane` and `Symmetric` fallbacks
  for older supported releases and compatible forks.
- **Part Design base-axis resolution**: Revolution and Groove now resolve base
  axes by their stable FreeCAD origin role instead of assuming the document
  object name has no numeric suffix. This keeps repeated-body operations
  compatible with FreeCAD 1.0.x and newer releases.
- **Execution timeout configuration**: `FREECAD_TIMEOUT_MS` now supplies the
  default in XML-RPC, socket, and embedded modes, while per-call values take
  precedence. XML-RPC proxy access is serialized to avoid concurrent use of
  its non-thread-safe transport. Socket connections recover after a timed-out
  response, select current streams only while holding the request lock, and do
  not send work whose execution deadline expired while queued. Socket recovery
  also runs outside the request lock to avoid reconnect deadlocks, and pre-send
  deadline failures explicitly report that code was not executed. Socket write
  backpressure and response reads share one bounded deadline, while the public
  constructor retains its positional `auto_reconnect` argument. XML-RPC retains
  execution compatibility with older workbenches that expose only the
  one-argument `execute(code)` method.

## Version 0.6.2 (2026-01-18)

No changes to the MCP server code itself. This release includes Docker image security improvements and repository restructuring.

### Added

- **Reproducible Docker builds**: Added `uv.lock` to Docker build context to ensure locked dependency versions for reproducible builds

### Changed

- **Repository restructured**: The standalone macros (Cut Object for Magnets, Multi Export) have been moved to dedicated repositories for independent release cycles and FreeCAD Addon Manager submission.

### Fixed

- **Docker security (CVE-2025-8869)**: Removed pip from runtime image (was vulnerable)
- **Docker security (GHSA-58pv-8j8x-9vj2)**: Removed setuptools from runtime image (jaraco.context vulnerability)

### Removed

- **Standalone macros**: `macros/Cut_Object_for_Magnets/` and `macros/Multi_Export/` moved to:
  - [freecad-macro-cut-for-magnets](https://github.com/spkane/freecad-macro-cut-for-magnets)
  - [freecad-macro-3d-print-multi-export](https://github.com/spkane/freecad-macro-3d-print-multi-export)

---

## Version 0.6.1 (2026-01-12)

Release notes for changes between v0.5.0-beta and v0.6.1.

### Added

- **Instance ID tracking**: Each server instance now has a unique UUID for identifying connections
- **Lifespan management**: Proper async lifecycle handling for bridge connections
- **Enhanced logging**: Improved startup logging with connection mode, transport type, and FreeCAD version
- **Connection validation**: Server validates FreeCAD bridge connection at startup with clear error messages

### Changed

- **Renamed from "FreeCAD MCP" to "Robust MCP Server"**: Reflects the broader scope and stability improvements
- **Bridge architecture refactored**: Cleaner separation between MCP server and FreeCAD bridge components
- **Plugin code moved to workbench**: The embedded FreeCAD plugin (`freecad_plugin/`) is now part of the separate Robust MCP Bridge Workbench addon
- **Simplified tool registration**: Tools now use consistent async patterns with typed callbacks
- **Export tools improved**: Better error handling and format validation for STEP, STL, 3MF, OBJ, IGES exports

### Removed

- **Docker detection fields**: Removed `in_docker` and `docker_container_id` from `get_mcp_server_environment()` tool (unreliable detection)
- **Embedded plugin code**: The `freecad_plugin/` directory moved to the workbench addon for cleaner separation

### Fixed

- **XML-RPC connection handling**: Improved timeout and retry logic for bridge connections
- **Console output capture**: More reliable capture of FreeCAD console messages
- **Type annotations**: Added proper type hints throughout for better IDE support

### Installation

```bash
# PyPI (recommended)
pip install freecad-robust-mcp

# Or with uv
uv tool install freecad-robust-mcp

# Docker (use 'latest' or a specific version tag)
docker pull spkane/freecad-robust-mcp:latest
```

### Upgrade Notes

- The server now requires the **Robust MCP Bridge Workbench** to be installed in FreeCAD (replaces the old Start MCP Bridge macro)
- Environment variable names unchanged (`FREECAD_MODE`, `FREECAD_SOCKET_HOST`, etc.)
- All existing MCP tools remain compatible
