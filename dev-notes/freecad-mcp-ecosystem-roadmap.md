# FreeCAD Robust MCP Suite roadmap

Use this file to prioritize open work, check prerequisites and agree on
acceptance evidence. For shipped behavior see the [tool reference](../docs/guide/tools.md).

**Single working backlog · 2026-12-29 UTC · [main at 791db83](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/791db830eafb4030cccf64666f25f0932e5b0c0d)**

First verify the public install and real approval experience for the
[0.8.2 server](../src/freecad_mcp/RELEASE_NOTES.md) and
[0.8.2 workbench](../freecad/RobustMCPBridge/RELEASE_NOTES.md).
The [Index request](https://github.com/FreeCAD/Addons/issues/195) is complete.
Local installation tests and recorded client probes leave two questions
open. Can users discover the release in a clean catalog, and what exactly
do they see when they allow or deny a call?

The first engineering milestone is **verified modeling**. Establish transaction
ownership (M0), reject partial edits (M1), identify recompute failures (M2)
and verify Pad and Pocket results before commit (M3). E1 can proceed
independently. Start by measuring whether a blocked GUI also blocks status.

## Ranked backlog

Sort by **priority**, then **higher usefulness**, then **lower complexity**.
Within a tie, favor prerequisites and reproducible failures. IDs stay stable
when ranks change. Dependencies indicate proposed implementation order.

- **P0** verifies the released user experience. **P1** protects existing
  workflows. **P2** improves verification or extends a common workflow.
  **P3** is exploratory and needs a concrete use case before implementation.
- **Very high** benefits many workflows or prevents costly incorrect results.
  **High** improves a common task. **Medium** serves a narrower audience or
  depends on the client or environment.
- **S** is localized. **M** spans components or requires live fixtures.
  **L** adds substantial state, protocol or workbench integration.
  Estimates include tests and documentation.

| Rank | ID  | Work item                                          | Priority | Usefulness | Complexity | Depends on |
| ---: | --- | -------------------------------------------------- | -------- | ---------- | ---------- | ---------- |
| 1    | R1  | Verify the public Addon Manager installation       | P0       | Very high  | M          | —          |
| 2    | R2  | Verify review and denial in real clients           | P0       | Very high  | M          | —          |
| 3    | M0  | Establish transaction ownership under failure      | P1       | Very high  | M          | —          |
| 4    | M1  | Atomic property edits with read-back               | P1       | Very high  | M          | M0         |
| 5    | M2  | Recompute errors and dependency diagnostics        | P1       | Very high  | M          | —          |
| 6    | M3  | Verify Pad and Pocket before commit                | P1       | Very high  | M          | M0, M2     |
| 7    | E1  | Independently reachable bridge health              | P1       | Very high  | M          | —          |
| 8    | E2  | Track operation identity and outcome               | P1       | Very high  | L          | E1         |
| 9    | E3  | Reconcile late completion after timeouts           | P1       | Very high  | L          | E2         |
| 10   | S1  | Retire misleading configuration controls           | P1       | High       | S          | —          |
| 11   | M4  | Spreadsheet aliases and quantity results           | P1       | High       | S          | —          |
| 12   | M5  | Verify sketch support and orientation              | P1       | High       | M          | —          |
| 13   | M6  | Verify booleans, fillets and chamfers              | P1       | High       | M          | M3         |
| 14   | M7  | Detect empty, stale or failed exports              | P1       | High       | M          | —          |
| 15   | E4  | Bounded, paginated operation results               | P1       | High       | M          | E2         |
| 16   | S2  | Check uncovered approval and listener boundaries   | P1       | High       | M          | —          |
| 17   | V1  | Independent mechanical geometry fixtures           | P2       | Very high  | M          | —          |
| 18   | V6  | Measure task completion with the current catalog   | P2       | Very high  | M          | V1         |
| 19   | V2  | STEP round-trip verification                       | P2       | Very high  | M          | M7, V1     |
| 20   | M9  | Detect stale document and geometry references      | P2       | High       | M          | —          |
| 21   | V3  | Parametric dependency and variant tests            | P2       | High       | M          | V1         |
| 22   | C1  | Compare posted G-code by operation                 | P2       | High       | M          | —          |
| 23   | C2  | Analyze CAM rapid and link moves                   | P2       | High       | M          | —          |
| 24   | I1  | Import DXF, SVG, IGES and OBJ                      | P2       | High       | M          | —          |
| 25   | V4  | Checked GUI regression scenarios                   | P2       | High       | M          | —          |
| 26   | S3  | Review every CAM postprocessor output path         | P2       | High       | M          | —          |
| 27   | S5  | Record redacted operation outcomes                 | P2       | High       | M          | E2         |
| 28   | R3  | Verify release artifacts across architectures      | P2       | High       | M          | —          |
| 29   | E7  | Validate paired remote and container workflows     | P2       | High       | M          | —          |
| 30   | M8  | Preview deletion effects and preserve the body Tip | P2       | High       | M          | M0, M2     |
| 31   | D1  | Test negotiated MCP revisions and tool contracts   | P2       | High       | M          | —          |
| 32   | R4  | Define compatibility and retirement policy         | P2       | High       | M          | D1         |
| 33   | F1  | Geometry-anchored design comments                  | P2       | High       | L          | M9         |
| 34   | F2  | TechDraw creation and validation                   | P2       | High       | L          | —          |
| 35   | I2  | Filter and bound parts library listings            | P3       | Medium     | S          | —          |
| 36   | I3  | Check macro syntax without execution               | P3       | Medium     | S          | —          |
| 37   | E5  | Redacted last-operation crash diagnostics          | P3       | Medium     | M          | E2         |
| 38   | V5  | Benchmark tool profiles and discovery              | P3       | Medium     | M          | V6         |
| 39   | V7  | Test Linux embedded mode in a separate process     | P3       | Medium     | M          | —          |
| 40   | D2  | Evaluate MCP Registry publication                  | P3       | Medium     | M          | —          |
| 41   | F3  | Printability and manufacturing checks              | P3       | Medium     | L          | V1         |
| 42   | F4  | Batch part construction and assembly checks        | P3       | Medium     | L          | M3, M6, V1 |
| 43   | E6  | Explicit multi-instance selection                  | P3       | Medium     | L          | E1         |
| 44   | F5  | Prototype one verified FEM workflow                | P3       | Medium     | L          | V1         |
| 45   | E8  | Evaluate isolated headless jobs                    | P3       | Medium     | L          | E2         |
| 46   | S4  | Evaluate stronger isolation for shared machines    | P3       | Medium     | L          | —          |

## Acceptance checklist

Reproduce suspected gaps before choosing an implementation. Record tested
versions, transport and evidence in the issue or PR. On completion, move the
result to release notes or the relevant guide and remove both entries here.
Keep release procedures in the [runbook](../docs/development/releasing.md).

### P0 — Release verification

- [ ] **R1 · Catalog installation.** On clean profiles, find the public entry
  without a custom repository. Record OS, catalog refresh, FreeCAD, installed
  workbench and server versions. Check install, restart, pairing, one real
  operation and update from a previous release. Reuse the [lifecycle procedure](../docs/development/addon-manager-testing.md).
  The [automated test](../tests/addon_manager/test_lifecycle.py) uses a Git
  fixture. It cannot establish public catalog visibility.
- [ ] **R2 · Client review.** Use a released pair, a disposable profile and harmless
  fixtures. Record actual client, SDK, protocol and Qt versions, visible code,
  arguments and paths, including long inputs. Verify default denial, cancellation,
  expiry, explicit local overrides, revocation and one approved execution.
  Check GUI/socket review separately from client prompts. Confirm unavailable
  review fails closed with default settings in other modes. Extend the
  [client observations](../docs/development/bridge-security-design.md#client-approval-verification).

### P1 — Existing workflows

- [ ] **M0 · Transaction ownership.** Run consecutive edits, a no-op, partial failure,
  nested edits and two documents on both RPC transports in GUI and headless
  FreeCAD. Repeat with a user transaction open. Check the undo stack and
  actual document state. Specify when to refuse an edit if ownership cannot
  be established. Reproduce conflicts before centralizing transaction control.
  [PR #112][profiles]
- [ ] **M1 · Atomic edits.** Send `{"Length": 25, "ReversedX": true}` to a Pad.
  Reject the unknown property before changing Length. Test a failing second setter,
  links, placements and expressions. Preserve existing expressions unless
  replacement is explicit. Return stored values for successful edits. Share
  behavior across [socket](../src/freecad_mcp/bridge/socket.py) and
  [XML-RPC](../src/freecad_mcp/bridge/xmlrpc.py).
  [schlooSchloo's object editing work][edits]
- [ ] **M2 · Diagnostics.** Give [recompute](../src/freecad_mcp/tools/view.py),
  [recompute_document](../src/freecad_mcp/tools/documents.py) and
  [validation](../src/freecad_mcp/tools/validation.py) consistent error details.
  Identify the failing object, FreeCAD status text, broken references and
  affected dependents. Distinguish a reference-only sketch from a failed solid.
  Test an unrelated pre-existing error alongside a new failure.
  [schlooSchloo's modeling findings][findings] and [pepijndevos's diagnostics][diagnostics]
- [ ] **M3 · Verified features.** In [PartDesign](../src/freecad_mcp/tools/partdesign.py),
  test an open Pad profile, a reversed Pocket that misses the solid and a
  successful cut. Check feature state, expected body Tip, non-null valid
  shape, solid count and signed volume change before committing. Preserve
  existing response keys and define compatibility for the current no-cut
  warning. [Pablomonte's test cases][features] and [automaton-freecad][verify]
- [ ] **E1 · Health.** Block the GUI with a long task, then an approval dialog.
  Query status concurrently from the same MCP client. Verify that neither
  the ordinary request lock nor the GUI queue prevents a bounded response.
  Report listener state, instance, queue depth, last GUI tick age, elapsed
  work and pending review. Keep health authenticated and omit raw code,
  paths and dialog titles. Test both transports and restart.
  XML-RPC currently uses a serial request handler,
  so a second client alone may be insufficient.
  [Current bridge status](../freecad/RobustMCPBridge/freecad_mcp_bridge/server.py)
  and [MCP+ status][health]
- [ ] **E2 · Operation lifecycle.** Allocate an ID before a mutation can start.
  Bind lookups to the originating caller and bridge instance. Existing
  review tickets are connection-bound. Never reuse them as portable IDs
  or grant result access solely because clients share a pairing. Distinguish
  queued, awaiting approval, running, denied, cancelled, succeeded, failed,
  unknown and expired outcomes. Cancel only queued work initially. Test
  duplicate submissions, denied access and restart with an old ID.
  [neka-nat GUI dispatch][dispatch]
- [ ] **E3 · Timeout recovery.** Build on existing cancellation before dispatch and
  unknown-outcome reporting. Separate queue deadlines from execution and
  client wait budgets. Test expiry before dispatch, loss of the reply after
  commit and a caller disconnect during execution. Retrieve the eventual
  outcome using the original ID without resubmitting. Report uncertainty
  when evidence is lost. Extend [socket regressions](../tests/unit/test_socket_bridge.py)
  and cover XML-RPC independently. [neka-nat execution model][execution]
- [ ] **S1 · Configuration contract.** [ServerConfig](../src/freecad_mcp/config.py)
  accepts `enable_sandbox`, `allow_file_access`, `allow_network_access` and
  `max_output_size`. The server does not consume those fields to enforce the
  implied policy. Document and deprecate or reject ineffective options with
  migration tests. Preserve the real bridge output bounds and review controls.
- [ ] **M4 · Spreadsheets.** Round-trip aliases, a formula, `25 mm` and
  `12.5 deg` through [spreadsheet tools](../src/freecad_mcp/tools/spreadsheet.py).
  Verify JSON-safe computed values with units, explicit lookup failures and
  no false failure after a successful write. [Fork findings][findings]
- [ ] **M5 · Sketch attachment.** Exercise a second body's numbered origin
  planes, transformed bodies, datum planes, faces and ambiguous labels.
  Verify support, origin and normal. Reject unresolved references without
  leaving an unattached sketch. [Fork findings][findings]
- [ ] **M6 · Other features.** Verify expected geometry after a cut, empty
  intersection, failed fillet and failed chamfer. Define which operations
  permit empty output. Confirm failure preserves the previous valid model.
  [Pablomonte's feature checks][features]
- [ ] **M7 · Exports.** In [export tools](../src/freecad_mcp/tools/export.py),
  test empty geometry, an unwritable destination, a stale pre-existing file
  and a body with visible child features. Verify fresh nonempty output,
  avoid duplicate solids and preserve the prior file on failure. Keep file
  review bound to the intended destination. [Export changes][exports]
- [ ] **E4 · Result retrieval.** Evaluate incremental stdout and stderr for active
  jobs. Page large results with explicit truncation,
  size and retention limits. Test concurrent readers, invalid pages,
  expiry, cleanup, restart and access by a different caller. Preserve the
  existing synchronous response for ordinary calls. [MCP+ output paging][paging]
- [ ] **S2 · Boundary coverage.** Map each file-taking tool to
  [registration](../src/freecad_mcp/tools/_registration.py), the local decision
  and the actual target. Check document replacement and indirect inputs.
  Compare HTTP Host/Origin policy, bridge authentication, generated-code
  escaping and private scratch cleanup with [existing tests](../tests/unit/).
  Add regressions only for demonstrated gaps. Preserve the distinction
  between reviewed MCP tools and trusted paired bridge access.

### P2 — Verification and workflow coverage

- [ ] **V1 · Geometry fixtures.** Build a 100 × 50 × 6 mm plate with two
  8 mm through-holes at (15, 25) and (85, 25) mm from the lower-left corner.
  Independently measure the resulting solid with 0.05 mm tolerance. A valid
  solid with one hole shifted 2 mm must fail. Also test missing, blind and
  undersized holes. [cad-geometry-evals][plate] and [dcc-mcp read-back][readback]
- [ ] **V6 · Task baseline.** Version ten or more tasks with observable outcomes.
  Include sketch-to-export, wrong document, recompute recovery, Part versus
  PartDesign selection, denied deletion, unsafe tools disabled, missing
  capabilities, large results, both bridges and actionable errors. Record
  completion, tool calls, cost and failure causes before changing discovery.
  Use independent geometry assertions for CAD results. Compare against the
  earlier target of 80% completion without manual tool selection. [PR #112][profiles]
- [ ] **V2 · STEP round trip.** Export V1, reopen the artifact independently
  and repeat its dimensional checks. Detect a readable but incorrect file.
  Use isolated scratch space and preserve the active document.
- [ ] **M9 · Revisions.** Extend [document reservations](../tests/integration/test_document_reservation_socket.py)
  to investigate changes within the same open document. Check undo, redo,
  recompute and topology changes. Return bounded changed-object summaries
  on request. Avoid recording unrelated activity. [contextform][observer]
  and [bonninr][context]
- [ ] **V3 · Parametric variants.** On disposable copies, vary a spreadsheet
  alias or variable and verify the expected dimension changes. Identify
  unused variables, unintended changes and broken dependencies. Include
  a support-normal view for visual review alongside measured geometry.
  For internal features, evaluate a section view and rendered output
  against the known geometry. Confirm the live document and its undo
  history remain unchanged.
  [pepijndevos's dependency work][variants] and [borisyich's validation][params]
- [ ] **C1 · G-code comparison.** Compare fixtures in pure Python. Tolerate
  configured formatting and rounding differences while detecting changes in
  feed, speed, motion, units and operation order. Preserve unknown commands
  and use reviewed file access. Report structural differences only.
  [MCP+ comparator][gcode]
- [ ] **C2 · Motion analysis.** Extend [CAM inspection](../src/freecad_mcp/tools/cam.py)
  beyond existing low XY rapid warnings. Report clearance statistics by
  operation, link-move categories, suspect segments
  and unchecked counts. Exercise known clearance violations and unsupported
  cutters. Report incomplete coverage explicitly. These checks cannot
  certify machine safety. [MCP+ movement checks][moves]
- [ ] **I1 · Imports.** Start with DXF and SVG profiles, then IGES and OBJ.
  Verify units, bounds, object types, partial imports, unsupported entities
  and denial through [file review](../src/freecad_mcp/tools/_registration.py).
  [haldunk's additional importers][imports]
- [ ] **V4 · GUI scenarios.** Extend [concurrent GUI coverage](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/316)
  beyond isolated startup, status refresh and exit. Use explicit
  expectations for task panels, edit mode, selection, undo and new objects.
  Recreate widgets between steps. Cover review denial, workbench switches,
  bridge restart and shutdown on supported Qt versions. Keep desktop input
  injection outside the public API. [MCP+ steps][steps] and [widget lifetime fix][widgets]
- [ ] **S3 · CAM file review.** Current [review](../docs/guide/security.md#tools-files-and-approvals)
  covers one explicit output. Determine whether job-derived and split output
  paths can be enumerated and bound before writing. Test renamed sections,
  overwrites, changed targets and denial. Keep unsupported cases closed
  under default settings if exact targets cannot be established.
- [ ] **S5 · Local audit records.** Capture a bounded history of operation
  IDs, authenticated client identifiers, method, duration, risk class and
  outcome. Distinguish raw bridge requests from tool calls. Test rotation,
  permissions and redaction. Omit credentials, code, paths and model data.
  Treat local records as diagnostics under the existing per-user boundary.
- [ ] **R3 · Publication evidence.** Extend the [release workflow](../.github/workflows/mcp-server-release.yaml)
  beyond its native container smoke test. Exercise the second architecture
  by digest. Check public wheel, sdist and workbench archive checksums,
  provenance and SBOM coverage separately from the container. Rehearse a
  partial publication with disposable artifacts using the
  [recovery guide](../docs/development/release-recovery.md). Never move a tag.
- [ ] **E7 · Connection guidance.** Verify SSH-launched stdio and loopback forwarding
  with real clients, including pairing, host identity, failure and teardown.
  Separately test private credential provisioning for Docker Desktop.
  Document platform limits and keep Linux host-loopback guidance. Preserve
  listener defaults. [Connection modes](../docs/guide/connection-modes.md)
- [ ] **M8 · Deletion impact.** Preview dependent features, broken references and
  the proposed body Tip. Test removing both an intermediate feature and
  the Tip, undo and an invalid target. Verify the resulting body and
  dependencies. [schlooSchloo's deletion work][edits]
- [ ] **D1 · Protocol coverage.** Extend [server tests](../tests/unit/test_server.py)
  beyond initial calls. Record negotiated revisions for supported clients on
  stdio and Streamable HTTP, then check schemas, notifications, image and
  structured results, safe failures and risk annotations. Run Inspector and
  conformance checks for the revisions actually claimed. Treat annotations
  as client hints only.
- [ ] **R4 · Compatibility policy.** Extend the [versioning and CAM policy](../docs/development/releasing.md)
  to tool names, request and response schemas, saved preferences and server
  configuration. Define deprecation notice and version retirement criteria.
  Exercise an upgrade with old clients and saved settings before committing
  to a stable 1.0 contract.
- [ ] **F1 · Spatial feedback.** Anchor a request to a selection or explicit
  point, reopen it, change topology and detect stale references. Let the
  agent propose resolution and the user confirm. Treat stored comments as
  untrusted input. They grant no execution privileges. Review persistence
  and make screenshots optional. [cos4's tools][comments] and [neka-nat's interface][anchors]
- [ ] **F2 · TechDraw.** Generate a page, projections, a section, dimensions
  and annotations from V1. Validate references after a model change and
  exercise reviewed PDF or SVG export. Add BOM support after the basic
  workflow is reliable. [savichev's drawing validation][drawing]

### P3 — Targeted experiments

- [ ] **I2 · Parts library.** Extend [list_parts_library](../src/freecad_mcp/tools/view.py)
  with optional name and category filters and bounded pages. Test a large
  library, missing directories and read errors. Preserve existing callers
  and keep insertion subject to file review.
- [ ] **I3 · Macro validation.** Check proposed macro syntax without running
  imports or writing files. Identify line and column for invalid input.
  Keep [macro creation and execution](../src/freecad_mcp/tools/macros.py)
  separately gated. Successful parsing conveys no permission to run code.
- [ ] **E5 · Crash evidence.** Opt in to a bounded record of operation type,
  phase, versions and transport. Simulate unexpected termination. Report an
  incomplete operation without claiming causality or deleting recovery files.
  [blwfish's crash reporting][crash]
- [ ] **V5 · Tool profiles.** Benchmark the full catalog against optional
  core, modeling, parametric, manufacturing, printing, drawing and development
  profiles. Compare actual client context, calls, errors, retries, runtime
  and final geometry on the same tasks with local and hosted models. Keep
  the existing catalog available. Compare searchable capabilities, tool
  titles and on-demand workflow guides with the same tasks.
  [jango-blockchained][selector], [PR #112][profiles] and [williamduong's printing profile][printing]
- [ ] **V7 · Embedded integration.** Isolate a Linux subprocess with an ABI-compatible
  FreeCAD runtime. Check import, a small document mutation and clean exit.
  Verify actual in-process execution independently from a headless RPC test.
  Keep mocked unit coverage and existing platform restrictions.
- [ ] **D2 · Registry.** Check name ownership, publisher requirements, package
  identity, metadata and protected publication after a verified PyPI
  release. Validate a proposed manifest against the installed command,
  version and stdio configuration before enabling publication.
- [ ] **F3 · Printability.** Test build volume, disconnected solids, mesh
  quality, wall thickness and overhangs against user-provided constraints.
  Return sampling coverage and budget exhaustion. [print-bench][printbench]
- [ ] **F4 · Fabrication.** Prototype a bounded typed batch with per-step
  measurements and failure semantics. Test a wrong total size, shallow hole,
  disconnected part and assembly clearance. Compare calls and correctness
  with individual tools. Identify the actual assembly workbench and
  version before committing to a native, Assembly3 or Assembly4 adapter. [Pablomonte's part builder][builder]
- [ ] **E6 · Multiple instances.** Run two FreeCAD versions, explicitly select
  one and verify its identity before mutation. Reject stale discovery records,
  port reuse and unexpected restarts. [blwfish's project][instances]
- [ ] **F5 · FEM.** Select a reference part, solver and known load case. Check mesh
  creation, constraints, solver availability, failure reporting and
  measured results against an independent fixture. A workbench enum
  alone provides no analysis tools.
- [ ] **E8 · Headless workers.** Run an independently authorized verification job on a
  disposable copy in a separate FreeCAD process. Test termination, cleanup,
  file coordination, permissions and preservation of unsaved live state.
  [neka-nat][execution] and [ATOI-Ming][macro]
- [ ] **S4 · Isolation feasibility.** Only pursue if the per-user trust boundary
  needs to change. Compare a separate OS identity, protected signing
  service and platform containers. Verify caller identity, loaded addons,
  trust-store integrity, key access, enrollment and revocation as a whole.
  Record results by OS before making stronger claims.
  [Current trust boundary](../docs/development/bridge-security-design.md#trust-boundary)

## Implementation boundaries

- **Transactions.** Capture relevant state before mutation. Verify after
  recompute and before committing a transaction we own. Test with a user
  transaction already open. Never commit or undo unrelated changes. Report
  the actual rollback outcome separately from verification failure.
- **Execution.** Keep FreeCAD and Qt access on the GUI thread. Publish a
  synchronized snapshot for independent status reads. A timeout ends a
  caller's wait. Never infer cancellation or automatically retry a mutation.
- **Compatibility.** Retain pairing, review, loopback defaults and existing
  response fields. Test old clients and bridges where the protocol changes.
  Check both transports, GUI and headless behavior as applicable. Use
  [project test guidance](../AGENTS.md) and record any untested combinations.
- **Attribution.** Review the exact source revision, license and notices
  before taking code. Credit originating contributors. Evaluate each change
  independently against the current upstream implementation.

## Evidence and history

This consolidation checked registration, bridge handlers, tests, release
workflows and documentation against the source snapshot above. It was a
source review. Open verification items identify missing evidence, not known
failures. The [historical release plan](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/deec6eb/PLANNING.md)
preserves prior release decisions, the approval experiments and earlier
fork research. The [architecture guide](../docs/development/architecture.md#design-influences) records design origins.

The December 25 [fork review](https://github.com/spkane/freecad-addon-robust-mcp-server/forks)
enumerated 538 branch references across 67 of 76 listed forks. Nine were
inaccessible. Selected implementations were read without executing external
servers. [MCP+ at 924ede6](https://github.com/Connor9220/freecad-mcp-plus/tree/924ede6dfec59f968f58266f7d37063e7c75a336)
shared [ancestor bde407c](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/bde407cf72f52c395e895b8e09f5625c1cec321f)
and had 21 divergent commits.

[observer]: https://github.com/contextform/freecad-mcp/blob/de4fed2/AICopilot/event_observer.py
[context]: https://github.com/bonninr/freecad_mcp/blob/54f1503/freecad_mcp.py
[selector]: https://github.com/jango-blockchained/mcp-freecad/blob/96063c3/freecad-ai/core/tool_selector.py
[macro]: https://github.com/ATOI-Ming/FreeCAD-MCP/blob/5ee3f45/freecad_mcp_server.py
[edits]: https://github.com/schlooSchloo/freecad-addon-robust-mcp-server/blob/07eeb1d/src/freecad_mcp/bridge/object_editing.py
[findings]: https://github.com/schlooSchloo/freecad-addon-robust-mcp-server/commit/07eeb1d78102ed8bc2ad5125754940eeb8b27220
[diagnostics]: https://github.com/pepijndevos/freecad-addon-robust-mcp-server/commit/634acdd61d112ae27128ba5289e47f312a0ae257
[features]: https://github.com/Pablomonte/freecad-addon-robust-mcp-server/blob/fb6cab9/tests/integration/test_feature_checks.py
[verify]: https://github.com/fusedmfg/automaton-freecad/blob/359748c/src/automaton_freecad/worker/common.py#L241
[health]: https://github.com/Connor9220/freecad-mcp-plus/blob/924ede6/freecad/MCPPlus/freecad_mcp_bridge/server.py#L1060
[dispatch]: https://github.com/neka-nat/freecad-mcp/blob/771b7f1/addon/FreeCADMCP/rpc_server/gui_dispatch.py
[execution]: https://github.com/neka-nat/freecad-mcp/blob/771b7f1/docs/execution.md
[exports]: https://github.com/Pablomonte/freecad-addon-robust-mcp-server/commit/be98398ad87c721e885e4e7f4886b81cbb4fb0d4
[paging]: https://github.com/Connor9220/freecad-mcp-plus/blob/924ede6/src/freecad_mcp/tools/execution.py#L180
[plate]: https://github.com/yudanila/cad-geometry-evals/blob/aeaefe7/geometry.py
[readback]: https://github.com/dcc-mcp/dcc-mcp-freecad/blob/48046e5/src/dcc_mcp_freecad/freecad_driver.py
[variants]: https://github.com/pepijndevos/freecad-addon-robust-mcp-server/commit/43c57de9c7256606fedd6a7b73c204533d09dcad
[params]: https://github.com/borisyich/freecad-addon-robust-mcp-server/commit/f2f54b9066ed19debdb21cdcabcedcb1d2216658
[gcode]: https://github.com/Connor9220/freecad-mcp-plus/blob/924ede6/src/freecad_mcp/cam/gcode_diff.py
[moves]: https://github.com/Connor9220/freecad-mcp-plus/blob/924ede6/src/freecad_mcp/cam/fc_checks.py#L330
[imports]: https://github.com/haldunk/freecad-addon-robust-mcp-server/commit/47e6a02d3d3e09c113ca9efb5feb66b82991ebd2
[steps]: https://github.com/Connor9220/freecad-mcp-plus/blob/924ede6/src/freecad_mcp/gui_steps.py
[widgets]: https://github.com/Connor9220/freecad-mcp-plus/commit/9034f6e9
[comments]: https://github.com/cos4/freecad-addon-robust-mcp-server/blob/ebba8ef/src/freecad_mcp/tools/spatial_comments.py
[anchors]: https://github.com/neka-nat/freecad-mcp/blob/771b7f1/src/freecad_mcp/server.py#L968
[drawing]: https://github.com/savichev/mcp-freecad/blob/bf215bf/addon/FreeCADMCP/rpc_server/drawing_validation.py
[crash]: https://github.com/blwfish/freecad-mcp/blob/756214f/freecad_crash_report.py
[profiles]: https://github.com/spkane/freecad-addon-robust-mcp-server/pull/112
[printing]: https://github.com/williamduong/freecad-robust-mcp/commit/0bacb341d56957883cf9dba5960ada75716752ba
[printbench]: https://github.com/afternoon2/print-bench/blob/5f18fcf/freecad_addon/printbench_rpc.py#L234
[builder]: https://github.com/Pablomonte/freecad-addon-robust-mcp-server/commit/77f8cfe
[instances]: https://github.com/blwfish/freecad-mcp/tree/756214f
