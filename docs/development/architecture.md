# Architecture

For contributors tracing a tool call from the MCP client to a FreeCAD
document. This page covers the two processes, registration, request flow,
queue ownership and failures. See [bridge security design](bridge-security-design.md)
for authentication and approval internals, [Python API](../api/server.md) for
types and signatures, and the [roadmap](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/dev-notes/freecad-mcp-ecosystem-roadmap.md)
for proposed work.

<!--TOC-->

- [Architecture](#architecture)
  - [Process and transport boundaries](#process-and-transport-boundaries)
  - [Why the server is separate](#why-the-server-is-separate)
  - [Module structure](#module-structure)
  - [Workbench modules](#workbench-modules)
  - [Registration and startup](#registration-and-startup)
  - [Ordinary modeling calls](#ordinary-modeling-calls)
  - [Reviewed operations](#reviewed-operations)
  - [Timeouts and failure reporting](#timeouts-and-failure-reporting)
  - [Configuration and test environments](#configuration-and-test-environments)
  - [Verification references](#verification-references)
  - [Design influences](#design-influences)

<!--TOC-->

## Process and transport boundaries

There are two independent protocol choices. The MCP client communicates
with the server via stdio or Streamable HTTP. The server communicates with
FreeCAD via the selected bridge. Choosing HTTP does not change which bridge
is used or supply its pairing credential.

```text
MCP client
    │ stdio (default) or Streamable HTTP
    ▼
freecad-mcp process
    ├── socket (default) ── JSON-RPC on loopback:9876 ──┐
    ├── xmlrpc ──────────── XML-RPC on loopback:9875 ───┤
    │                                                   ▼
    │                                            FreeCAD process
    │                                            bridge → queue → FreeCAD
    └── embedded ────────── in-process FreeCAD (Linux only)
```

The workbench and server can be updated independently. Network modes
avoid loading FreeCAD's Python extension into the MCP server's interpreter.
Embedded mode runs in a separate configuration with no network bridge.
See [connection modes](../guide/connection-modes.md) for compatibility.

## Why the server is separate

The workbench runs with FreeCAD's bundled Python and Qt. The MCP server
installs its own SDK dependencies and runs in a separate process for the
two network modes. This lets the components ship independently without
installing server dependencies into FreeCAD. Users must install compatible
versions of both components. Workbench auto-start controls the bridge
listener. The MCP client normally launches the stdio server.

Bundling a server subprocess with the addon was deferred pending evidence
of demand for one-step installation and a tested way to isolate and update
dependencies across platforms.

## Module structure

The following map highlights the modules involved in a request.

```text
src/freecad_mcp/
├── __init__.py            # Package entry point
├── _version.py            # Version info (auto-generated)
├── server.py              # Main MCP server entry point
├── config.py              # Configuration management
├── errors.py              # Error reporting
├── http_auth.py           # HTTP bearer authentication
├── py.typed               # PEP 561 marker for type hints
│
├── bridge/                # FreeCAD communication layer
│   ├── __init__.py        # Bridge types and exports
│   ├── base.py            # Abstract bridge interface
│   ├── authentication.py  # Request authentication
│   ├── credential_store.py # Pairing credentials
│   ├── file_review.py     # Review explicit file targets
│   ├── embedded.py        # In-process FreeCAD (Linux only)
│   ├── operations.py      # Request-local dispatch state
│   ├── socket.py          # JSON-RPC socket bridge
│   └── xmlrpc.py          # XML-RPC bridge
│
├── tools/                 # MCP tool implementations
│   ├── __init__.py
│   ├── _registration.py   # Optional tools and file targets
│   ├── utils.py           # Document transaction wrapping
│   ├── operations.py      # Caller ownership and operation controls
│   ├── execution.py       # Python execution & debugging
│   ├── documents.py       # Document management
│   ├── objects.py         # Object creation/manipulation
│   ├── partdesign.py      # PartDesign parametric modeling
│   ├── cam.py             # CAM jobs and simulation
│   ├── draft.py           # Draft text and shapes
│   ├── spreadsheet.py     # Cells, aliases and CSV
│   ├── validation.py      # Model and document checks
│   ├── view.py            # View, undo and parts library
│   ├── export.py          # Export/import operations
│   └── macros.py          # Macro management
│
├── resources/             # MCP resource implementations
│   ├── __init__.py
│   └── freecad.py         # Document, console, capabilities
│
├── prompts/               # MCP prompt templates
│   ├── __init__.py
│   └── freecad.py         # Modeling and debugging prompts
│
└── utils/                 # Utility modules
    └── __init__.py
```

---

## Workbench modules

These modules run inside FreeCAD.

```text
freecad/RobustMCPBridge/
├── __init__.py            # Module initialization (was Init.py)
├── init_gui.py            # GUI initialization (was InitGui.py)
├── Qt/                    # Qt/PySide UI components
│   ├── status_widget.py   # Status bar widget
│   └── preferences_page.py # Preferences dialog
├── Resources/
│   ├── Icons/             # SVG icons
│   └── Media/             # Screenshots
└── freecad_mcp_bridge/    # Bridge plugin
    ├── __init__.py
    ├── server.py          # XML-RPC/JSON-RPC server
    ├── approval.py        # Local review state
    ├── authentication.py  # Request authentication
    ├── document_reservations.py # Document identity during review
    ├── file_review.py     # File review decisions
    ├── review_dialog.py   # Approval dialog
    ├── cam_runtime.py     # CAM operations and simulation
    ├── blocking_bridge.py # Blocking server (keeps FreeCAD running)
    └── startup_bridge.py  # Non-blocking startup (for interactive GUI)

package.xml                # FreeCAD addon metadata (in project root)
```

The root `package.xml` declares the workbench and its release branch.

## Registration and startup

[The server entry point](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/server.py)
creates an `MCPServer` with the installed package version. At registration,
`register_all_components` supplies a bridge accessor to the tools, resources
and prompts. The [tool registry](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/tools/__init__.py)
calls each domain's registration function. Optional code tools are enabled
by configuration. Adding a module alone does not expose its functions.
The plugin interface in the early design was a proposal. Today, follow
[the tool registration procedure](contributing.md#adding-mcp-tools).

The server lifespan selects a bridge from `ServerConfig`, loads credentials
for network modes, connects, queries the FreeCAD version and disconnects at
shutdown. A connection failure during startup propagates to the caller.
The server and FreeCAD have separate lifetimes. Starting an MCP client does
not automatically approve starting a listener inside FreeCAD.

## Ordinary modeling calls

1. The registered handler validates its arguments and obtains the connected
   bridge. Many handlers build a Python program for FreeCAD. For example,
   [PartDesign](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/tools/partdesign.py)
   resolves a specified document or uses the active one and recomputes after
   editing features.
2. The socket or XML-RPC client authenticates the request. The workbench
   accepts authenticated work into its execution queue. Both network modes
   share the FreeCAD execution path.
3. In the GUI, a Qt timer invokes `_process_queue` on the owning thread.
   A confirmed headless process can use a background queue processor.
   During ambiguous GUI startup the bridge refuses to assume headless mode
   merely because `GuiUp` is false.
4. The worker executes the program and collects `_result_`, captured output
   and failure information within the bridge's serialization limits. The
   handler maps the result to the tool's response. An empty collection can
   be valid. Callers must check the operation's success and diagnostics.

[The workbench server](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/freecad/RobustMCPBridge/freecad_mcp_bridge/server.py)
owns the listeners, execution requests and dispatch. The GUI queue serializes
execution. It does not make a sequence of MCP calls atomic or prevent a
person from editing the document between calls.

For [tracked calls](../guide/tools.md#operation-identity-and-outcome), MCP
middleware consumes the caller's reservation before entering the handler.
A context variable links the logical call to each network dispatch. The
workbench checks the bridge generation and a private per-dispatch key.
An independent authenticated connection can inspect the first dispatch
while the ordinary stream waits. Cancellation competes with the GUI worker
under the dispatch lock. A monotonic deadline prevents a late worker claim
even when the waiting thread has not yet woken. The workbench keeps a
bounded record of dispatch state separate from code, arguments and output.
Review tickets and full results stay connection-bound. When the owner
disconnects, a running review can still update its state without publishing
its payload. The MCP server keeps the private dispatch key for
[late status probes](../guide/tools.md#recovering-after-a-timeout) until
the outcome is resolved or the record expires.

## Reviewed operations

[Registration helpers](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/tools/_registration.py)
distinguish optional code tools from operations with explicit file targets.
The default review path requires a current GUI workbench and socket bridge.
The server opens a dedicated authenticated connection. A decision authorizes
a specific pending request. The same session must commit the ticket, and
FreeCAD must claim it before execution.

- Python review displays supplied code. Macro review uses captured content.
  A saved macro approval binds a path and digest, while arguments and
  imported dependencies may change.
- File review covers supported targets. A reservation can guard against
  closing and recreating the target document. It does not freeze edits
  within that document or guarantee atomic filesystem access.
- Tool annotations help clients present risk. The paired raw bridge can
  execute Python with the FreeCAD user's privileges. There is no Python
  sandbox. Review is scoped to the selected MCP tool paths.

See the [review protocol](bridge-security-design.md#local-code-review-protocol)
and [user-controlled overrides](../guide/security.md#tools-files-and-approvals)
for the exact boundaries. HTTP transport requires a separate
`FREECAD_HTTP_API_KEY`, independent of bridge pairing.

## Timeouts and failure reporting

A queued execution can be cancelled before it starts. Once FreeCAD starts
executing the request, the caller's timeout cannot stop it. A lost
response may therefore leave an unknown outcome. Inspect the model before
resubmitting a change. An undo transaction cannot reverse filesystem or
network effects.

[Socket client](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/bridge/socket.py)
requests share a lock on the ordinary stream. A timeout while waiting for a
reply discards the stream so a late response cannot satisfy a later request.
[Bridge health](../guide/tools.md#bridge-health) uses a fresh authenticated
ping on a separate connection. The XML-RPC client uses a separate proxy
and worker for the probe. The listener admits up to 16 concurrent HTTP
handlers, including challenge and unauthenticated reads. FreeCAD work
still runs serially on the dispatch thread. Stop rejects new submissions,
wakes queued callers and prevents restart while old XML-RPC handlers drain.

The startup thread caches the version and GUI mode. Each GUI queue poll
records a monotonic timestamp. Ordinary and reviewed execution record
their start and clear it on exit. Health reads these values without
calling Qt or FreeCAD. It samples pending review without waiting for
GUI validation. Fields can change between samples. The client validates
and selects the published fields before returning them to MCP.

[Error handling](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/errors.py)
distinguishes expected tool and bridge failures from unexpected internal
exceptions. A successful RPC establishes that a response arrived. For
modeling tasks, inspect the actual geometry and recompute state separately.

## Configuration and test environments

The [configuration reference](../getting-started/configuration.md) describes
the packaged defaults. The development checkout explicitly sets
`FREECAD_MODE=xmlrpc` in `.mise.toml`. Check the effective mode when testing
socket-only review. Use `get_connection_status` to check the connection
and GUI availability before requesting a view.

Network integration tests exercise FreeCAD as a separate process in both
GUI and headless modes. Embedded unit tests use mocks. They cannot verify
binary compatibility between a system interpreter and FreeCAD.

## Verification references

| Behavior                           | Regression coverage                                                                                                                              |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| MCP registration and transport     | [Server tests](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/unit/test_server.py)                                    |
| Cancellation and late replies      | [Socket tests](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/unit/test_socket_bridge.py)                             |
| Listener state and queue deadlines | [Workbench tests](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/unit/addon/test_addon_timeouts.py)                   |
| Reviewed document identity         | [Socket integration](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/integration/test_document_reservation_socket.py)  |
| Real FreeCAD pairing               | [Standalone integration](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/integration/test_authenticated_standalone.py) |

## Design influences

The following projects informed the implementation. Shared protocols
do not guarantee interoperability with the authenticated bridge.

| Project                                                                             | Influence on this suite                       | Current implementation                                                                                                                           |
| ----------------------------------------------------------------------------------- | --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| [neka-nat/freecad-mcp](https://github.com/neka-nat/freecad-mcp)                     | Main-thread dispatch and XML-RPC on port 9875 | GUI work runs through a Qt timer. Both network bridges require pairing, so sharing a port and protocol does not imply client interchangeability. |
| [jango-blockchained/mcp-freecad](https://github.com/jango-blockchained/mcp-freecad) | Connection recovery and multiple modes        | The socket client discards a desynchronized connection. An uncertain mutation must be reconciled before retrying.                                |
| [contextform/freecad-mcp](https://github.com/contextform/freecad-mcp)               | Part and PartDesign workflows                 | Dedicated sketch, feature and validation operations expose model state.                                                                          |
| [ATOI-Ming/FreeCAD-MCP](https://github.com/ATOI-Ming/FreeCAD-MCP)                   | Macro creation, templates and imports         | Creating and executing macros requires explicit tool registration. Execution uses a captured version and local review by default.                |
| [bonninr/freecad_mcp](https://github.com/bonninr/freecad_mcp)                       | Simple socket communication                   | JSON-RPC on port 9876 is the default and supports local review with the GUI workbench.                                                           |

The [original comparison](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/deec6eb/docs/COMPARISON.md)
and [early design sketches](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/deec6eb/docs/development/architecture-detailed.md)
preserve the historical proposals. The [tool catalog](../guide/tools.md)
describes what is implemented.
