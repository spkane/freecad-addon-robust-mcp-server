# FreeCAD Robust MCP Suite roadmap

Use this file to prioritize open work, check prerequisites and agree on
acceptance evidence. For shipped behavior see the [tool reference](../docs/guide/tools.md).

**Single working backlog · 2027-01-02 UTC · [main at 3e5b23f](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/3e5b23fbdba819a7b0ce3669c20505a06fa4ee85)**

For the 0.8.2 release pair, see the
[public installation and upgrade results](../docs/development/addon-manager-testing.md#public-catalog-release-check)
and [client review and denial results](../docs/development/bridge-security-design.md#client-approval-verification).

Start with capability search (V5j), then
[CAD previews in chat](mcp-apps-cad-previews.md) (V8). Follow with operation
results (V5k) and broader evaluation (V5l). Keep the full catalog as the
default while measuring progress against the [discovery targets](#v5-discovery-targets).

For V5i, see [selecting sketch targets](../docs/guide/resources.md#selecting-sketch-targets) and [verification results](../docs/development/contributing.md#sketch-guide-verification).
For V5h, see [the discovery comparison and defaults](../docs/development/contributing.md#discovery-comparison-and-defaults).
For V5g, see [why generic dispatch was rejected](../docs/development/contributing.md#compact-execution-experiment).
For V5f, see [tool profiles](../docs/getting-started/configuration.md#tool-profiles).
For V5e, see [workflow guidance](../docs/guide/resources.md#workflow-guidance).
For V5d, see [session discovery](../docs/guide/resources.md#session-discovery).
For V5c, see [compact tool descriptions](../docs/development/contributing.md#compact-tool-descriptions).
For V5b, see [shared tool metadata](../docs/development/contributing.md#shared-tool-metadata).
For V5a, see [native tool discovery](../docs/development/contributing.md#native-tool-discovery).
For V2, see [STEP round-trip verification](../docs/development/contributing.md#step-round-trip-verification).
For V6, see the [current catalog task baseline](../docs/development/contributing.md#current-catalog-task-baseline).
For V1, see the [independent plate geometry fixture](../docs/development/contributing.md#independent-plate-geometry-fixture).
For S2, see [file approval and listener coverage](../docs/development/bridge-security-design.md#file-approval-coverage).
For E4, see [reading operation results](../docs/guide/tools.md#reading-operation-results).
For M7, see [verified exports](../docs/guide/tools.md#verified-exports).
For M6, see [verified Booleans, fillets and chamfers](../docs/guide/tools.md#verified-booleans-fillets-and-chamfers).
For M5, see [sketch support and orientation](../docs/guide/tools.md#sketch-support-and-orientation).
For M4, see [spreadsheet aliases and quantities](../docs/guide/tools.md#aliases-and-computed-values).
For S1, see [migrating retired settings](../docs/getting-started/configuration.md#migrating-retired-settings).
For E3, see [recovering after a timeout](../docs/guide/tools.md#recovering-after-a-timeout).
[Operation identity and outcome](../docs/guide/tools.md#operation-identity-and-outcome)
tracks individual calls alongside instance-wide [bridge health](../docs/guide/tools.md#bridge-health).
The modeling tools
include [transaction ownership](../docs/guide/tools.md#edit-transaction-ownership),
[atomic property edits](../docs/guide/tools.md#atomic-property-edits),
[recompute diagnostics](../docs/guide/tools.md#recompute-diagnostics) and
[verified Pad and Pocket results](../docs/guide/tools.md#verified-pad-and-pocket-results).

## Ranked backlog

Sort by **priority**, then **higher usefulness**, then **lower complexity**.
Prerequisites take precedence over complexity. Break ties with reproducible
failures. IDs stay stable when ranks change. Dependencies indicate the
proposed implementation order. V8 precedes the smaller V5k so users can
preview CAD changes before the next round of tool response improvements.

- **P0** verifies the released user experience. **P1** protects existing
  workflows. **P2** improves verification or extends a common workflow.
  **P3** is exploratory and needs a concrete use case before implementation.
- **Very high** benefits many workflows or prevents costly incorrect results.
  **High** improves a common task. **Medium** serves a narrower audience or
  depends on the client or environment.
- **S** is localized. **M** spans components or requires live fixtures.
  **L** adds substantial state, protocol or workbench integration.
  Estimates include tests and documentation.

| Rank | ID  | Work item                                                     | Priority | Usefulness | Complexity | Depends on    |
| ---: | --- | ------------------------------------------------------------- | -------- | ---------- | ---------- | ------------- |
| 1    | V5j | Improve capability search relevance and recovery              | P2       | Very high  | M          | —             |
| 2    | V8  | Show completed CAD changes in chat with MCP Apps              | P2       | Very high  | L          | —             |
| 3    | V5k | Improve operation results and reduce redundant calls          | P2       | Very high  | M          | —             |
| 4    | V5l | Expand and stabilize autonomous task evaluation               | P2       | High       | M          | —             |
| 5    | M9  | Detect stale document and geometry references                 | P2       | High       | M          | —             |
| 6    | V3  | Parametric dependency and variant tests                       | P2       | High       | M          | —             |
| 7    | C1  | Compare posted G-code by operation                            | P2       | High       | M          | —             |
| 8    | C2  | Analyze CAM rapid and link moves                              | P2       | High       | M          | —             |
| 9    | I1  | Import DXF, SVG, IGES and OBJ                                 | P2       | High       | M          | —             |
| 10   | V4  | Checked GUI regression scenarios                              | P2       | High       | M          | —             |
| 11   | S3  | Review every CAM postprocessor output path                    | P2       | High       | M          | —             |
| 12   | S5  | Record redacted operation outcomes                            | P2       | High       | M          | —             |
| 13   | R3  | Verify release artifacts across architectures                 | P2       | High       | M          | —             |
| 14   | E7  | Validate paired remote and container workflows                | P2       | High       | M          | —             |
| 15   | M8  | Preview deletion effects and preserve the body Tip            | P2       | High       | M          | —             |
| 16   | D1  | Test negotiated MCP revisions and tool contracts              | P2       | High       | M          | —             |
| 17   | R4  | Define compatibility and retirement policy                    | P2       | High       | M          | D1            |
| 18   | F1  | Geometry-anchored design comments                             | P2       | High       | L          | M9            |
| 19   | F2  | TechDraw creation and validation                              | P2       | High       | L          | —             |
| 20   | V5m | Evaluate adaptive discovery and progressive fallback          | P3       | High       | M          | V5j, V5k, V5l |
| 21   | I2  | Filter and bound parts library listings                       | P3       | Medium     | S          | —             |
| 22   | I3  | Check macro syntax without execution                          | P3       | Medium     | S          | —             |
| 23   | E5  | Redacted last-operation crash diagnostics                     | P3       | Medium     | M          | —             |
| 24   | V7  | Test Linux embedded mode in a separate process                | P3       | Medium     | M          | —             |
| 25   | D2  | Evaluate MCP Registry publication                             | P3       | Medium     | M          | —             |
| 26   | F3  | Printability and manufacturing checks                         | P3       | Medium     | L          | —             |
| 27   | F4  | Batch part construction and assembly checks                   | P3       | Medium     | L          | —             |
| 28   | E6  | Explicit multi-instance selection                             | P3       | Medium     | L          | —             |
| 29   | F5  | Prototype one verified FEM workflow                           | P3       | Medium     | L          | —             |
| 30   | E8  | Evaluate isolated headless jobs                               | P3       | Medium     | L          | —             |
| 31   | S4  | Evaluate stronger isolation for shared machines               | P3       | Medium     | L          | —             |

## Acceptance checklist

Reproduce suspected gaps before choosing an implementation. Record tested
versions, transport and evidence in the issue or PR. On completion, move the
result to release notes or the relevant guide and remove both entries here.
Keep release procedures in the [runbook](../docs/development/releasing.md).

### P2 — Verification and workflow coverage

- [ ] **V5j · Search relevance and recovery.** V5h local Search missed
  34 of 80 lookups. Version a query set with expected tools, known misses
  and absent capabilities. Test aliases, partial matches, workbench and
  object context, including Pad versus Part extrusion. Prefer exact names.
  Offer bounded refinements on misses and explain unmet prerequisites for
  registered tools without exposing excluded tools. Target a relevant
  result in the first five for at least 90% of answerable queries and halve
  the live miss rate on comparable tasks. Keep [search](../docs/guide/resources.md#session-discovery)
  deterministic and local. Verify no regression in independent CAD checks.
- [ ] **V8 · CAD previews.** Follow the [preview proposal](mcp-apps-cad-previews.md).
  After a verified edit, show a GUI image and demonstrate a read-only,
  rotatable snapshot of one solid in a compatible host. Verify image and
  text fallbacks, camera restoration, bounded geometry transfer outside
  model context and session isolation. Record client and headless results.
  Defer actions on live selections until M9.
- [ ] **V5k · Operation results.** Extra calls rose from 22 in the V6 repeat
  to 29 with the V5h full catalog. Identify repeated inspections in the
  traces and distinguish necessary verification from duplicate work.
  Test bounded, backward-compatible responses with exact targets, operation
  identity, verified values, recompute status and remaining uncertainties.
  Report only evidence the handler obtained. Preserve transaction ownership,
  approvals and timeout reconciliation. Never replay an uncertain edit.
  Compare extra calls, total tokens and strict completion on both bridges.
  Require fewer redundant calls without weakening independent checks.
- [ ] **V5l · Autonomous task evaluation.** Expand hosted coverage from three
  to all ten V6 tasks on both bridges. Preserve the original prompts,
  scoring and traces. Separately version a workload accepting alternative
  modeling methods verified against the same geometry. Report tool choice,
  arguments, execution, artifact correctness, workflow and reply compliance,
  strict completion and efficiency separately. For proposed default changes,
  run each configuration at least three times and report variation, versions,
  sampling settings and cache effects. Automate offline reports from redacted
  traces. Keep live inference opt-in and disclose hosted usage. Exclude
  credentials, model conversations and user documents.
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

- [ ] **V5m · Adaptive discovery.** After V5j, V5k and V5l, test whether
  clients can recover from failed lookups while retaining the low initial
  context of deferred name lookup. Start with relevant typed schemas, widen
  search on misses and fall back to the full registered session catalog
  within a fixed budget. Document what standard MCP supports and what the
  harness must implement. Test unavailable tools, denial and uncertain edits.
  Never expand server permissions or profiles, replay uncertain mutations
  or add a generic dispatcher. Require no external discovery service.
  Compare with the full catalog against the [V5 targets](#v5-discovery-targets)
  before proposing any default change.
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

## V5 discovery targets

Use the [V6 baseline](../docs/development/contributing.md#current-catalog-task-baseline)
and repeat runs with matching models, tasks and scoring. V6 scored 50% and
45% on strict completion. The repeat passed all ten artifact checks. Track
both outcomes independently. The [V5h comparison](../docs/development/contributing.md#discovery-comparison-and-defaults)
found no configuration that met every target. Use the V6 repeat for the
original targets and the corresponding V5h configuration to measure
incremental changes. Compare like workloads by client and bridge.

| Measure                                      | Target                               |
| -------------------------------------------- | ------------------------------------ |
| Initial tool context on the local benchmark  | At most 10,000 tokens, from ~56,000  |
| Prompt tokens per successful task            | At least 60% lower                   |
| Strict completion without manual selection   | At least 80%                         |
| Unnecessary tool calls                       | At least 50% fewer                   |
| Independent CAD artifact checks              | No regression                        |

Count prompt tokens across all trials, including failures, and divide by
successful tasks. Report zero successes explicitly. Use the V5a rubric for unnecessary
calls per task. Report calls, errors,
retries, elapsed time, token usage and cost, including discovery overhead.
Separate client caching effects from transport performance.

Preserve the full catalog (176 default tools at V6), typed handlers,
existing permissions and approval behavior throughout V5. Require no
external AI service for discovery. Keep the full catalog available when deciding defaults.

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
[macro]: https://github.com/ATOI-Ming/FreeCAD-MCP/blob/5ee3f45/freecad_mcp_server.py
[edits]: https://github.com/schlooSchloo/freecad-addon-robust-mcp-server/blob/07eeb1d/src/freecad_mcp/bridge/object_editing.py
[execution]: https://github.com/neka-nat/freecad-mcp/blob/771b7f1/docs/execution.md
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
[printbench]: https://github.com/afternoon2/print-bench/blob/5f18fcf/freecad_addon/printbench_rpc.py#L234
[builder]: https://github.com/Pablomonte/freecad-addon-robust-mcp-server/commit/77f8cfe
[instances]: https://github.com/blwfish/freecad-mcp/tree/756214f
