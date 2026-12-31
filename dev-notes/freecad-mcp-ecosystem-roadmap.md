# FreeCAD Robust MCP Suite roadmap

Use this file to prioritize open work, check prerequisites and agree on
acceptance evidence. For shipped behavior see the [tool reference](../docs/guide/tools.md).

**Single working backlog · 2026-12-31 UTC · [main at 4ebe0e4](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/4ebe0e4cd6fbb811fc4469aaf040c43c9860d21c)**

For the 0.8.2 release pair, see the
[public installation and upgrade results](../docs/development/addon-manager-testing.md#public-catalog-release-check)
and [client review and denial results](../docs/development/bridge-security-design.md#client-approval-verification).

Complete STEP round-trip verification (V2) first. Then work through
[V5a–V5h](#v5-discovery-targets) in order, one reviewed PR per item, before
returning to stale references (M9) and parametric variants (V3).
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
proposed implementation order.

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
| 1    | V2  | STEP round-trip verification                       | P2       | Very high  | M          | —          |
| 2    | V5a | Measure native tool discovery in real clients      | P2       | Very high  | M          | V2         |
| 3    | V5b | Unify metadata for registered tools                | P2       | Very high  | M          | V5a        |
| 4    | V5c | Optimize tool descriptions and server instructions | P2       | Very high  | M          | V5b        |
| 5    | V5d | Search capabilities available in this session      | P2       | Very high  | M          | V5c        |
| 6    | V5e | Provide workflow guidance on demand                | P2       | Very high  | M          | V5d        |
| 7    | V5f | Add optional, composable tool profiles             | P2       | Very high  | M          | V5e        |
| 8    | V5g | Evaluate compact execution experimentally          | P2       | Very high  | M          | V5f        |
| 9    | V5h | Compare discovery modes and decide defaults        | P2       | Very high  | M          | V5g        |
| 10   | M9  | Detect stale document and geometry references      | P2       | High       | M          | —          |
| 11   | V3  | Parametric dependency and variant tests            | P2       | High       | M          | —          |
| 12   | C1  | Compare posted G-code by operation                 | P2       | High       | M          | —          |
| 13   | C2  | Analyze CAM rapid and link moves                   | P2       | High       | M          | —          |
| 14   | I1  | Import DXF, SVG, IGES and OBJ                      | P2       | High       | M          | —          |
| 15   | V4  | Checked GUI regression scenarios                   | P2       | High       | M          | —          |
| 16   | S3  | Review every CAM postprocessor output path         | P2       | High       | M          | —          |
| 17   | S5  | Record redacted operation outcomes                 | P2       | High       | M          | —          |
| 18   | R3  | Verify release artifacts across architectures      | P2       | High       | M          | —          |
| 19   | E7  | Validate paired remote and container workflows     | P2       | High       | M          | —          |
| 20   | M8  | Preview deletion effects and preserve the body Tip | P2       | High       | M          | —          |
| 21   | D1  | Test negotiated MCP revisions and tool contracts   | P2       | High       | M          | —          |
| 22   | R4  | Define compatibility and retirement policy         | P2       | High       | M          | D1         |
| 23   | F1  | Geometry-anchored design comments                  | P2       | High       | L          | M9         |
| 24   | F2  | TechDraw creation and validation                   | P2       | High       | L          | —          |
| 25   | I2  | Filter and bound parts library listings            | P3       | Medium     | S          | —          |
| 26   | I3  | Check macro syntax without execution               | P3       | Medium     | S          | —          |
| 27   | E5  | Redacted last-operation crash diagnostics          | P3       | Medium     | M          | —          |
| 28   | V7  | Test Linux embedded mode in a separate process     | P3       | Medium     | M          | —          |
| 29   | D2  | Evaluate MCP Registry publication                  | P3       | Medium     | M          | —          |
| 30   | F3  | Printability and manufacturing checks              | P3       | Medium     | L          | —          |
| 31   | F4  | Batch part construction and assembly checks        | P3       | Medium     | L          | —          |
| 32   | E6  | Explicit multi-instance selection                  | P3       | Medium     | L          | —          |
| 33   | F5  | Prototype one verified FEM workflow                | P3       | Medium     | L          | —          |
| 34   | E8  | Evaluate isolated headless jobs                    | P3       | Medium     | L          | —          |
| 35   | S4  | Evaluate stronger isolation for shared machines    | P3       | Medium     | L          | —          |

## Acceptance checklist

Reproduce suspected gaps before choosing an implementation. Record tested
versions, transport and evidence in the issue or PR. On completion, move the
result to release notes or the relevant guide and remove both entries here.
Keep release procedures in the [runbook](../docs/development/releasing.md).

### P2 — Verification and workflow coverage

- [ ] **V2 · STEP round trip.** Export V1, reopen the artifact independently
  and repeat its dimensional checks. Detect a readable but incorrect file.
  Use isolated scratch space and preserve the active document.
- [ ] **V5a · Native discovery.** Measure eager and deferred loading in
  real clients, including Codex, Claude Code and a local model harness.
  Record client and model versions, configuration, actual context use,
  time to first useful call and fallback behavior. Separate discovery,
  execution, artifact correctness, instruction compliance and efficiency.
  Preserve the [V6 tasks and scoring](../tests/evaluation/) for comparison.
  Version additional cases, including the V2 artifact check, separately.
- [ ] **V5b · Shared metadata.** Derive registration, documentation, search,
  profiles and workflow references from one set of tool definitions. Include
  categories, aliases, requirements and approval metadata. Test for drift
  against live registrations with unsafe tools enabled and disabled.
- [ ] **V5c · Descriptions and titles.** Shorten descriptions, add distinct
  titles and concise server instructions, and retain essential CAD terms,
  prerequisites and warnings. Compare token counts and selection accuracy
  before and after the changes, including Part versus PartDesign.
- [ ] **V5d · Runtime discovery.** Provide a compact capability summary,
  bounded keyword and alias search, and full schemas on demand. Distinguish
  registered tools from operations usable with the current bridge, GUI
  and FreeCAD version. Test absent tools, ambiguous queries and empty
  results. Keep search local and deterministic without external AI services.
  [Tool selector][selector]
- [ ] **V5e · Workflow guidance.** Serve short, task-specific sequences on
  demand using the shared metadata. Test sketch-to-STEP, recompute recovery
  and a missing capability. Check that examples reference available tools
  and that unrelated guides stay out of the initial context. [PR #112][profiles]
- [ ] **V5f · Composable profiles.** Offer opt-in core, modeling, parametric,
  manufacturing, printing, drawing and development profiles. Test unions,
  duplicate tools, unknown profiles and existing full-catalog clients.
  Profiles must never enable unsafe tools or bypass authorization.
  [Printing profile][printing]
- [ ] **V5g · Compact execution experiment.** For clients without deferred
  loading, compare a small discovery and dispatch interface with typed
  tools. Reuse existing handlers. Verify schema validation, per-tool
  permissions, review dialogs, operation identity and error reporting.
  Document whether to ship or reject the experiment. A decision against
  shipping it also completes this item.
- [ ] **V5h · Comparison and defaults.** Compare the full catalog, native
  deferral, metadata changes, search, guides, profiles and any viable
  compact mode on the same tasks with local and hosted models. Report
  results against the [V5 targets](#v5-discovery-targets) by client and
  bridge. Publish recommended configurations and limitations. Decide
  whether evidence justifies changing defaults. Keep full mode available.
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
both outcomes independently. The following are engineering targets for V5h.

| Measure                                      | Target                               |
| -------------------------------------------- | ------------------------------------ |
| Initial tool context on the local benchmark  | At most 10,000 tokens, from ~56,000  |
| Prompt tokens per successful task            | At least 60% lower                   |
| Strict completion without manual selection   | At least 80%                         |
| Unnecessary tool calls                       | At least 50% fewer                   |
| Independent CAD artifact checks              | No regression                        |

Count prompt tokens across all trials, including failures, and divide by
successful tasks. Report zero successes explicitly. Define unnecessary
calls per task in V5a before comparing approaches. Report calls, errors,
retries, elapsed time, token usage and cost, including discovery overhead.
Separate client caching effects from transport performance.

Preserve the full catalog (176 default tools at V6), typed handlers,
existing permissions and approval behavior throughout V5. Require no
external AI service for discovery. Keep the current defaults through V5g.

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
[profiles]: https://github.com/spkane/freecad-addon-robust-mcp-server/pull/112
[printing]: https://github.com/williamduong/freecad-robust-mcp/commit/0bacb341d56957883cf9dba5960ada75716752ba
[printbench]: https://github.com/afternoon2/print-bench/blob/5f18fcf/freecad_addon/printbench_rpc.py#L234
[builder]: https://github.com/Pablomonte/freecad-addon-robust-mcp-server/commit/77f8cfe
[instances]: https://github.com/blwfish/freecad-mcp/tree/756214f
