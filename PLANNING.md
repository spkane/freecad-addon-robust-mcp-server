# FreeCAD Robust MCP Suite Release Plan

**Reconciliation update, 2026-12-17:** This plan was restored from the
November research work and reviewed against `main` at `559f654`. The dated
priority lists and release-status statements below are historical; reassess
each item against current code and releases before implementing it. In
particular, the November 13 list is not the current order.

The 0.8.0 release notes describe local Python, macro and supported file
operation review, private screenshot and CAM scratch files, listener checks,
generated-code hardening, and the DoF and Report view fixes. Both component
release notes and the workbench manifest now record 0.8.1. These sources do not
by themselves verify every published artifact or every client configuration.
[Addon Index request #195](https://github.com/FreeCAD/Addons/issues/195) is
closed as completed; the reviewer accepted the 0.8.1 changes. Verify actual
Addon Manager catalog discovery and installation independently.

The DoF and Report view fixes were merged in
[PR #220](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/220).
Its live matrix passed on FreeCAD 1.0.2 / Qt5 and 1.1.4 / Qt6, as well as
the 27.1 GUI integration checks. The older notes below describe the state
before those tests completed.

## Reconciled next priorities

1. **P0 — Confirm real installation and review behavior.** Verify catalog
   discovery and clean installation of the released workbench and compatible
   server; exercise pairing, review, denial and documented overrides using
   supported clients and FreeCAD versions. Record actual artifact versions and
   any gaps rather than repeating completed release work.
2. **P1 — Assess transaction and timeout edge cases.** Compare existing tests
   with user-owned transactions, rollback, cancellation and operations that
   finish after a timeout. Add live regression coverage only for gaps that
   remain, including explicit reporting of uncertain outcomes.
3. **P1 — Reassess modeling diagnostics and reliability.** Compare the
   research findings below with current tools and fixes, then reproduce and
   prioritize actionable sketch, feature and attachment issues. Credit the
   originating contributors when implementing their ideas.
4. **P1 — Recheck security and compatibility boundaries.** Validate coverage of
   supported file operations, listener exposure, generated code and temporary
   artifacts against the 0.8.x implementation and its documented limitations.
   Treat unsupported paths and direct bridge access according to their actual
   trust boundaries; do not assume prior proposals are still unimplemented.
5. **P2 — Evaluate additional research ideas.** Consider the GUI testing
   harness, long-running job reporting and multi-instance discovery after
   identifying a concrete regression or user workflow and reviewing the
   cross-platform and security costs.

**Audit date:** 2026-09-05  
**MCP migration update:** 2026-09-14

**Post-merge triage update:** 2026-10-29

**Next-task and status update, 2026-11-13:** The
[prioritized AI-agent security work](#next-priorities-merged-ai-agent-guidance)
below was the order for new work at that time. It supersedes the earlier proposal and
approval-research status statements where they conflict; those sections remain
as historical context. [Addon Academy PR #61](https://github.com/FreeCAD/Addon-Academy/pull/61)
has merged. The local Python review and macro review changes merged in
[PR #229](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/229)
and [PR #230](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/230),
respectively. They are development-branch functionality, not evidence that the
published workbench `0.7.2` and server `0.7.0` contain those protections. The
[Index submission](https://github.com/FreeCAD/Addons/issues/195) is open; this
is not a compliance or acceptance determination.

**Priority and status update, 2026-11-09:** Start with the
[client approval matrix](#prioritized-approval-and-accessible-remote-access-implementation),
then use observed behavior to design fail-closed approval for dangerous
operations. The research-informed list below remains the order for the other
work, subject to this security priority. The sketch DoF and Report view fixes
merged in [PR #220](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/220),
the bridge permissions warning and risk annotations in
[PR #221](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/221),
and security documentation in
[PR #226](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/226).
Earlier descriptions of these changes as pending are historical. The
[Addon Index request](https://github.com/FreeCAD/Addons/issues/195) remains
open; this is not evidence of acceptance or policy compliance.

**Planning update, 2026-11-07:** The local repository contains stable `0.7.0`
tags for both components, and [PyPI lists the 0.7.0 server](https://pypi.org/project/freecad-robust-mcp/0.7.0/).
The release notes and `package.xml` also record `0.7.0`. The November 3 release
status, executive decision, and staged release roadmap below are historical;
they must not be read as evidence that stable publication is still pending.
The status of other distribution channels, exact published artifacts,
independent testing, and Index review was not revalidated in this update.
The research order is [Research-informed priorities](#research-informed-priorities),
subject to the newer security priority above.

**Verification update, 2026-11-07:** The checkout is now at `d9b75d3` with
workbench `0.7.2`; server `0.7.0` remains the PyPI release. The local
`robust-mcp-workbench-v0.7.2` tag and fetched `origin/released` have identical
trees. Its manifest has matching package/workbench versions and dates and
points the Addon Manager at `released`. The locally cached release ZIP matches
the package rebuilt from checkout source, and the TAR and ZIP contain the same
35 files; the ZIP SHA-256 matches its accompanying `cam-gate-v1.json`. This
checks cached artifacts, not a fresh download or a new live installation.
The locally downloaded server `0.7.0` wheel reports the expected package and
license metadata; its 35 tracked package files match the server release tag,
with an additional build-generated `_version.py`. Its SHA-256 was recorded as
`9ee4ce4b0f752f244262943fe162e31c18e1ee38c86bd3a5d861a82c8709b740`;
its provenance and checksum were not independently re-fetched from PyPI.

Index inclusion was already submitted in
[FreeCAD/Addons #195](https://github.com/FreeCAD/Addons/issues/195), which is
open. The submission reports automated lifecycle checks on three platforms and
manual Addon Manager testing; independent community feedback and public Index
discovery were not yet verified there. Await the Index team's review, respond to
any feedback, and verify public discovery after acceptance; do not submit a
duplicate request. The older November 3 release and submission wording below is
historical.

FreeCAD's solver implementation and a regression using a controlled sketch
object confirm that `solve()` returns solver status, not degrees of freedom.
The in-progress change reads `DoF` and exposes sketch state, and adds live
underconstrained/fully constrained regression coverage. It also proposes Report
view capture and reports unavailable history rather than silently returning an
empty log. GUI capture and the live sketch regression remain unverified: this
execution environment denies FreeCAD bridge loopback connections. Queued and
running timeout state tests and both clients' mocked timeout tests pass; real
transport, late execution, and user-owned transaction scenarios remain to be
tested against a running bridge. No transaction ownership redesign is implied.

**Live bridge follow-up, 2026-11-07:** The connected FreeCAD MCP tools can reach
FreeCAD 27.1's GUI over XML-RPC even though local shell processes still cannot
connect. In a disposable document, a sketch with one unconstrained line had
`fully_constrained: false` but the running server returned `dof: 0`. Adding a
Block constraint made it fully constrained, and undo restored the original
unconstrained state; the undo history included distinct sketch, line, and
constraint operations. This reproduces the released server's DoF bug and
provides a basic live undo check. The temporary document was closed. The running
MCP server did not expose the edited source or arbitrary Python execution, so
the proposed DoF/Report view fixes and user-owned/failed transaction behavior
still require live tests with the changed server and accessible bridge.

**User-run integration verification, 2026-11-07:** Against the running GUI
bridge, the user ran `tests/integration/test_partdesign_external_geometry.py`,
`test_console_output.py`, and `test_thread_safety.py`: 11 passed and the
headless-only test was skipped. This verifies the new DoF and Report view tests
on that GUI version and both console transports, and the existing live timeout
checks. It does not establish behavior on older FreeCAD/Qt versions or cover
user-owned transactions and rollback. The Safety wrapper printed Authlib
deprecation warnings before pytest started; see the maintainer's shell Safety
integration rather than treating these as FreeCAD or pytest failures.

**Compatibility follow-up, 2026-11-07:** FreeCAD 1.0.2's
[SketchObjectPy.xml](https://github.com/FreeCAD/FreeCAD/blob/1.0.2/src/Mod/Sketcher/App/SketchObjectPy.xml)
declares the read-only `DoF` attribute, and its
[ReportView.h](https://github.com/FreeCAD/FreeCAD/blob/1.0.2/src/Gui/ReportView.h)
declares `ReportOutput` as a `QTextEdit`. Unit tests also exercise the QtGui
fallback and headless history behavior. This is source-level and simulated
evidence only: the modified integration tests still need to pass in the actual
1.0.2/Qt5 and stable Qt6 CI lanes. This environment could not start Docker or
write the Git index; no new matrix run or commit was made here.

**Release status, 2026-11-03:** Server and workbench `0.7.0-rc.4` are
published as GitHub prereleases; the server is also on TestPyPI, not production
PyPI. The exact-artifact CAM gates passed and both reviewed compatibility
inventory updates are merged. Stable publication and independent user testing
remain outstanding. The current public PyPI server version is `0.6.1`; the
GitHub stable component releases are `0.6.2` and predate pairing.

PR #175 fixed the ShapeString identifier, attachment, contour conversion, and
recompute-reporting defects, with real FreeCAD regression coverage. A separate
FreeCAD 27.1 development-build crash has a macOS Qt accessibility stack; its
cause and relationship to the modeling operation are unconfirmed. The MCP
console-log tools returned no entries while the FreeCAD report view contained
messages: investigate capture separately, and do not treat an empty response as
proof of a clean report view.

PR #174 delivered CAM tooling; #153 is closed. PR #182 added exact-artifact CAM
release gates, and #185 fixed the prerelease inventory job. PR #186 implemented
the neutral Qt wrapper, #192 and #194 clarified installation and archive layout,
PR #193 added the bridge version tooltip, and #195 corrected `just` integration
readiness checks. The user-visible CAM suite passed all 18 tests in a real macOS
FreeCAD GUI. A subsequent full macOS FreeCAD 27.1 run reached the tests: 116
passed, including CAM, but two screenshot pixel-comparison tests lost their
bridge connections, and cleanup timed out while a FreeCAD thumbnail helper was
present. The log shows FreeCAD remained running after the screenshot failures.
Test-harness fixes avoid sending the images back through the bridge and exclude
the thumbnail helper from process checks. With those fixes,
the full macOS GUI recipe passed 118 tests and all seven standalone shutdown
tests; three headless-only tests were skipped. Include these fixes in the next
release and repeat the checks against its published artifacts.

PRs #163, #164, #165, #166, and #167 are merged. PR #163 corrected release
identity and trusted publisher configuration; #164 corrected installation
guidance; #165 added Windows installation; #166 fixed screenshot capabilities;
PR #167 hardened release workflows and updated FreeCAD security guidance.
Issue #97 was closed with attribution to the merged Windows fixes; contributor
PR #124 was closed with thanks and links to its replacement. Issue #87 was
closed with the note that its fix is intended for the next release; publication
and clean-install verification remain release gates. Issue #73 was closed in
favor of #169, which tracks the remaining Addon Manager catalog work.

**Audit baseline:** `0a036ce`, PR #167 merge; release and issue status was
refreshed on 2026-11-03.

**Intended reader:** The maintainer returning to the project after time away  
**Intended outcome:** Execute a secure, tested, repeatable public release of the
MCP server and FreeCAD workbench

## Next priorities: merged AI-agent guidance

**Current assessment: 2026-11-13.** The merged
[AI-agent guidance](https://github.com/FreeCAD/Addon-Academy/blob/main/Source/Topics/Addon-Index/Index/Qualities.md#ai-agents)
is an initial baseline that may evolve. Prioritize practical protection against
malicious instructions in documents and other model-readable data, and confirm
interpretation with the FreeCAD maintainers rather than treating this plan as a
compliance certification. Pairing prevents unauthorized connections; it does not
prevent an authorized agent from following malicious instructions.

**Design principle:** Give users secure, understandable defaults while preserving
explicit user choice for automation and legitimate remote workflows. Do not
remove existing user-controlled Python or macro review overrides, timed bypasses,
or exact-version macro approvals merely to satisfy a literal reading of evolving
guidance. Any additional override must be off by default, deliberately enabled
by the user outside the agent's authority, accurately scoped, visibly warned,
revocable, and tested. Approval remains meaningful only if the user sees the
relevant action; annotations and unverified client behavior are not enforcement.
Do not silently weaken client approval or imply a sandbox. Identify any real
policy conflict and discuss it with the Index maintainers before changing user
choices.

1. [ ] **P0 — Protect model-selected file operations.** Inventory direct and
   indirect file reads, writes, overwrite, and deletion, including document
   open/save, import/export, CSV, CAM, macros, screenshots and generated files.
   Distinguish a model-selected path from a fixed operation on the current
   document and from a user-selected export destination. Design an approval
   boundary that shows the actual operation and resolved path, indicates
   overwrite where applicable, and binds the decision to the action. Test path
   traversal, symlinks, replacements, changes between review and use, denial,
   cancellation, expiry, concurrent requests, and a lost response. Confirm what
   happens in GUI and headless modes and when an agent client does not offer a
   reliable prompt. Test real supported client versions, including read-only
   tools that a client may automatically approve. Preserve an explicit,
   locally controlled automation override with a clear warning and scope; do
   not permit an agent to enable it. Consider narrower directory or operation
   scopes where they are enforceable and usable. Do not trust annotations or
   elicitation alone as proof that a person approved an operation.
2. [ ] **P0 — Harden listener exposure and browser boundaries.** Inventory the
   separately installed MCP HTTP server and the FreeCAD socket and XML-RPC
   listeners. Test authentication and handshake exceptions, malformed input,
   DNS rebinding, `Host` and `Origin` checks, default and custom allowlists,
   shutdown, and auto-start on supported platforms. The MCP HTTP bind address
   can currently be configured and its default Origin allowlist includes
   loopback origins; the XML-RPC handler needs explicit browser-header review.
   Keep loopback and authenticated operation as safe defaults. Preserve an
   intentional path for remote work: first document and test SSH forwarding and
   verified TLS termination; investigate an opt-in direct listener only with a
   specific user-selected address, visible per-address warning, mandatory
   authentication, encryption and verified server identity. Verify real MCP
   client support, proxy and container compatibility, and migration before
   changing existing bind behavior. Do not silently enable wildcards, remove
   user choice, or suggest disabling certificate verification.
3. [ ] **P1 — Keep agent artifacts private.** Audit the screenshot paths,
   temporary CAM files, client configuration, logs and other agent-facing
   artifacts. Move screenshots and other sensitive intermediates out of shared
   temporary locations into a private user-owned location where appropriate;
   preserve intentional user-chosen output paths. Verify permissions, ownership,
   symlinks, inherited ACLs, Qt/FreeCAD file-writing behavior, cleanup after
   success and failure, and actual Windows and POSIX behavior. Assess macOS
   Keychain and Linux Secret Service alongside the existing private POSIX
   credential store and Windows Credential Manager; use compatible secure
   storage where practical without claiming it prevents a malicious process
   running as the same user.
4. [ ] **P1 — Audit generated code and refresh security documentation.** Review
   the fixed modeling tools' construction of Python, especially interpolation
   of model- and document-supplied values, and add meaningful injection and
   escaping regression tests. Keep fixed CAD operations usable without treating
   every internal Python expression as model-supplied arbitrary code. Update the
   tool risk inventory, which still describes `run_macro` as unavailable, and
   check README and site guidance against the current implementation. Document
   the remaining trust boundaries, including that pairing, approval and saved
   macro checksums do not constrain changed arguments, imports or dependencies.
5. [ ] **P1 — Prepare the next compatible release after the relevant fixes.**
   Review and publish the workbench and server as a compatible pair, following
   their established release, exact-artifact, CAM inventory, documentation,
   review and CI gates. Verify the actual installed releases, user defaults,
   client approval and FreeCAD dialog behavior on the supported Qt5/Qt6 matrix;
   do not describe changes merged to `main` as already present in `0.7.2` or
   `0.7.0`. Reconcile the Addon Index request after the release and communicate
   the implemented security model without claiming approval from maintainers.

**Scope and follow-up decisions:** The bridge does not select or contact an AI
provider; the external client controls its provider and data transmission. Explain
that boundary rather than adding a misleading provider-consent dialog; revisit it
if an embedded agent or direct provider access is introduced. Retain and expand
undo transactions where FreeCAD provides a meaningful document boundary, but do
not imply they reverse filesystem or network effects or wrap arbitrary code
blindly. Ask maintainers how the file-content display rule interacts with the
existing explicitly selected exact-version approval and timed bypass. The
60-day provision applies to addons already in the Index when introduced and
notified; do not assume it sets a deadline for our still-open submission.

## High-priority Addon Index AI-agent proposal assessment

**Historical assessment: 2026-11-08.** The PR has since merged and the current
priorities and implementation status above supersede this section. [Addon Academy PR #61](https://github.com/FreeCAD/Addon-Academy/pull/61)
is open; its requirements are proposed, not adopted policy. This compares its
current text and [chennes's remote-access clarification](https://github.com/FreeCAD/Addon-Academy/pull/61#issuecomment-6724619046)
with the checked-out implementation, not a compliance certification. Confirm
interpretations with the FreeCAD maintainers before claiming Index compliance.
The separate MCP server is user-installed and launched; the workbench is a
bridge, not an agent or a remote model provider. The model client and its own
approval configuration are outside the bridge's control. Prompt injection in an
untrusted document remains a risk even when transport authentication succeeds.

### P0: Proposed Index requirements and security gaps

- [ ] **Warn visibly when the bridge starts.** PR #221 added an in-FreeCAD
  permissions warning and persistent status; PR #226 documents them. Verify
  the final Index requirements and release these changes in a future workbench
  release. The original acceptance criteria were: Add an in-FreeCAD warning that
  paired clients can execute Python with the user's full permissions, including
  access to local files and network resources. Cover manual start and persisted
  auto-start without disruptive repeated dialogs; decide with the Index team
  whether a persistent, conspicuous indicator plus a first-use acknowledgement
  satisfies the proposed wording. Cover Qt5/Qt6, failures and headless behavior.
  The original assessment that the start command lacked a visible warning
  predates PR #221.
- [ ] **Close the macro execution approval gap.** `run_macro` runs a file by
  name; even if the MCP client displays the call, the call does not contain the
  file's code. It is gated by `allow_unsafe_code` (default false), but that
  opt-in alone does not meet the proposed bridge rule. Either remove/disable
  file-based execution or show the complete exact bytes in FreeCAD for approval
  before execution. If retaining it, prevent replacement between preview and
  execution, default to deny, and test denial, modified files, Qt5/Qt6 and
  headless behavior. Inventory any other code-from-file execution paths too.
- [ ] **Audit client approval and file tools end to end.** Inventory tools that
  execute code or read/write model-selected paths, including macros, imports,
  exports and CAM outputs; test their registration, client-visible arguments,
  risk annotations and denial behavior with representative MCP clients. Verify
  generated client configuration never enables automatic approval and tool
  descriptions never instruct the agent to bypass consent. Document that the
  bridge cannot enforce or prove an external client's approval prompt. Ask the
  Index maintainers how client configurations without reliable tool approval
  should be supported; do not treat annotations or a README as enforcement.
- [ ] **Verify listener and browser boundaries.** The FreeCAD bridge validates
  literal loopback hosts and uses per-user challenge-response pairing; GUI and
  headless auto-start are separate opt-ins. Test both listeners, authentication
  and handshake exceptions, malformed input, shutdown and auto-start defaults on
  every supported OS and FreeCAD version. The separate MCP HTTP server defaults
  to loopback but `FREECAD_HTTP_HOST` is configurable and its default Origin
  allowlist includes loopback browser origins; inspect middleware behavior and
  test DNS rebinding, cross-origin requests, Host/Origin overrides, and whether
  the proposal applies to a separately installed server. Implement the accepted
  policy rather than assuming the current allowlists reject every browser.
- [ ] **Audit sensitive files and credentials.** Map bridge pairing records,
  exported client configurations, instructions, screenshots, CAM intermediate
  files and logs across platforms; distinguish user-chosen export destinations
  from files the add-on creates. Check ownership, symlink and inherited ACL
  handling, temporary directory use, cleanup, and disclosure on errors. Existing
  credential code uses private user-owned files on POSIX and Windows Credential
  Manager on Windows; check whether macOS Keychain or Linux Secret Service is
  available and appropriate for both separately packaged Python environments.
  Include actual Windows ACL and POSIX mode tests and document failures; do not
  claim all files are protected based only on the pairing store.
- [ ] **Verify the remaining proposed requirements and record scope.** Confirm
  the workbench does not install dependencies, contact a model provider, select
  a service, reuse model credentials, or send prompts/telemetry; if a future
  embedded agent does any of these, require in-FreeCAD per-service consent
  before even model listing, disclose all automatically sent data, re-consent on
  material changes, support revocation, and default to no service. Review
  unofficial naming, icons and non-affiliation disclosures. Recheck the final
  adopted text and coordinate with the [Index submission](https://github.com/FreeCAD/Addons/issues/195).

### Prioritized approval and accessible remote-access implementation

These tasks refine the P0 items above; they do not imply that MCP clients already
support these behaviors or that the proposed Index rules have been adopted.

**Approval research, 2026-11-09:** The released plan is now being refined
against main at `b076fa6` and MCP Python SDK 2.3.0. The project already hides
arbitrary Python and macro tools by default; enabling them currently dispatches
without a server-enforced approval, and annotations are advisory. The bridge
itself accepts authenticated Python independently of MCP tool registration.
Consequently, a server-only check cannot enforce approval against another paired
client or the other bridge entry points. Do not advertise it as a sandbox.

The reproducible, harmless in-process probe is
`uv run python tests/research/approval_matrix_probe.py`. It tests SDK behavior,
not a client UI or actual code execution. With a synthetic callback, the
resolver worked in legacy and modern sessions: accept plus `approved: true`
reached the marker; false, decline, cancel, malformed content, missing
capability, callback error and a client-side timeout did not. Legacy direct
elicitation also reached the marker only for positive approval, but direct
elicitation on a modern session returned `NoBackChannelError`. The timeout
test checks a synthetic callback that attempts to return approval after
cancellation; it did not reach the marker in the tested in-process sessions.
This does not establish behavior for every transport or late-response race. A
separate SDK-to-SDK stdio process test accepted and rejected the
explicit boolean in both session modes. Re-run and extend these for the exact
deployed SDK and transports.

**Later prototype update, 2026-11-09:** The isolated checkout now enables its
local review controller during a verified GUI-thread startup and routes MCP
`execute_python` and `safe_execute` through the reviewed socket path. The
client uses a dedicated connection, does not reconnect or replay a review, and
reports an unknown outcome if a commit response is lost. Unsupported bridge
modes and older bridges fail closed for these tools. Macro execution also
fails closed until it can review and execute the same file bytes. The legacy
raw bridge endpoint remains available to paired clients, and this is not a
bridge-wide guard. A synthetic-host offscreen Qt probe exercises normal
startup and the MCP execution tool's approval and denial; focused tests cover
late approval, cancellation and lost commit responses. A separate-profile host
probe programmatically accepted and denied requests on FreeCAD 1.0.2 / Qt
5.15.15 in Docker and FreeCAD 27.1 / Qt 6.11.2 on macOS. This host probe does
not establish what a human or MCP client sees. A later macOS host probe also
exercised the actual MCP tool through SDK clients using stdio and streamable
HTTP, including legacy and modern HTTP sessions. That disposable HTTP fixture
does not exercise production authentication. A separate offscreen Qt probe
does use the production HTTP server and confirms rejection without a bearer key
and approval/denial with a key against a synthetic FreeCAD host. Cancelling an
HTTP tool call while its dialog is open invalidated the request and a later
reviewed call succeeded. This does not establish cancellation behavior for
every MCP client or after Python has started. Experimental XML-RPC
review methods were removed because they lacked session ownership and
disconnect revocation. Interactive client tests are partially observed below.
The isolated checkout also has a manual launcher using a temporary FreeCAD
profile and random test credential. It prints non-persistent Codex and Claude
configuration commands, restricts Python execution to a harmless fixed example,
and offers a separate non-executing elicitation probe. Its startup, shutdown,
MCP stdio request and input restriction have been tested.

**Interactive screenshots, 2026-11-10:** The supplied screenshots show a
client tool-permission prompt with Allow, session-wide allow, always allow and
Cancel, and a separate MCP elicitation form displaying the supplied test text.
One reported elicitation cancellation; another reported `PROBE_APPROVED`.
The screenshots do not establish all client identities, settings, or whether
the entire text is shown for long inputs. Both pictured Python calls were
rejected by the fixture before execution: the submitted example used
`result = 42`, but the fixture requires `_result_ = 42`. These results do not
verify the FreeCAD approval dialog or approved/denied execution end to end.
Retest both clients with the exact example in a fenced code block; record
client identity, version, approval and denial outcomes, and visible prompts.

**Codex interactive follow-up, 2026-11-10:** The user supplied screenshots
showing Codex's `execute_python` permission prompt with the two-line example
rendered on one line. A FreeCAD review dialog displayed both lines separately,
and a call returned `42` and `Hello from FreeCAD`. A separate call was
cancelled at the Codex tool-permission prompt and returned a cancellation
error; this does not establish the result of choosing Deny in FreeCAD. The
screenshots do not prove long-code rendering, expiry or late-response behavior.
The user reported an API connection error in Claude Code. A separate Claude
Code 2.1.322 request outside the sandbox, with an empty strict MCP configuration,
also returned `ECONNRESET`; an unauthenticated HTTPS request reached the API
host. This does not identify the source of the reset.

**Claude Code interactive follow-up, 2026-11-11:** Screenshots show Claude's
tool-permission prompt displaying the two-line code, a FreeCAD review dialog,
and a successful result of `42` with the expected stdout. A separate call was
interrupted, but the screenshot does not establish which approval stage was
interrupted or whether FreeCAD received it. It does not verify FreeCAD Deny,
expiry, long-code display or late-response behavior. The reported 23.5-second
`execution_time_ms` included the review wait in the experimental socket
client; the client has since been updated to use FreeCAD's execution timing
for completed calls when available.

**Interactive elicitation follow-up, 2026-11-11:** The user reports that
Claude Code displayed a separate elicitation form and approved it; screenshots
show the test text in the form and a `PROBE_APPROVED` result. In Codex, the
user allowed the tool call but did not see a separate elicitation form; the
probe returned an error reporting `elicitation was cancel`. This is a result
for this resolver, client configuration and test, not proof that Codex never
supports elicitation. Client tool permission and MCP elicitation are separate
decisions. The probe does not execute its text, and these observations do not
establish FreeCAD's Deny behavior or production elicitation safety.

**Client denial follow-up, 2026-11-11:** The user confirmed that the pictured
Codex and Claude `execute_python` denial tests were denied at each client's
tool-permission prompt. The screenshots show cancellation or interruption;
they do not test the separate FreeCAD Deny button. To test that path, permit
the tool call in the client, deny it in FreeCAD, and capture the returned
result and evidence of whether the code executed.

**FreeCAD denial follow-up, 2026-11-11:** Screenshots from both Codex and
Claude show the review result `Local review ended: denied`, no result and
empty stdout after the user denied the FreeCAD dialog. The experimental
implementation then labelled this `ReviewUnavailable`; it now returns
`ReviewDenied` and treats it as a definite non-execution in `safe_execute`.
Focused tests cover denial, expiry and ambiguous post-commit outcomes. Empty
stdout alone does not prove the absence of every possible side effect; the
broker's claim and commit invariants have separate automated tests.
**Review preferences follow-up, 2026-11-11:** The temporary checkout was
removed after an interruption. The saved copy was restored and is now the
active uncommitted research checkout at
`/Users/spkane/.codex/visualizations/2026/09/04/01a06b34-b56e-7df1-9b48-3bb75fefaeae/freecad-approval-guard`.
The grouped Python-review preference defaults on. An independent preference
enables a one-minute to eight-hour, in-memory bypass offered in the review
dialog. The status indicator reports bypass, and a bypassed queued request
cannot be claimed after its deadline. Changes require a bridge restart. Bypass
deadlines use a sleep-inclusive monotonic clock on macOS and Linux; a separate
claim-time check prevents a ticket approved before sleep from being claimed
after its bypass expires. Other platforms fall back to their monotonic clock.
The settings do not guard the legacy raw bridge or macro file operations and do
not enable headless or XML-RPC reviewed execution. The full unit suite and
quality checks passed; Qt6 offscreen tests covered the new dialog and settings,
and an isolated FreeCAD 27.1 GUI test covered the existing approval/denial
flow. The new preference and timed bypass have not been manually tested in a
real FreeCAD host or on Qt5. A CodeRabbit review reported two timing-sensitive
tests, which were fixed and rechecked locally.

**Preferences and elicitation follow-up:** The isolated FreeCAD 27.1 host
probe now has a `--preferences` step that constructs the actual workbench
preferences page, verifies default values and saves/reloads both controls in a
disposable FreeCAD profile. That step passed on Qt 6.11.2; Qt5 remains
unverified. It also starts the bridge with the changed values, verifies that
its policy reflects them, and restarts with the defaults before exercising
approval and denial. It also checks the real FreeCAD timed-bypass dialog,
including its unchecked default, an explicit grant and session clearing. The
manual MCP fixture now exposes a direct back-channel
elicitation probe and a protocol-version probe alongside the resolver probe.
Direct acceptance and decline passed against a legacy Python SDK client.
An SDK stdio client negotiating `2026-07-28` completed the resolver probe,
but its direct back-channel request failed because that request context had no
back-channel. The direct diagnostic now reports `PROBE_UNAVAILABLE` in that
case rather than treating it as approval. This is an SDK-client observation,
not evidence of Codex's negotiated version or interactive behavior.
Interactive Codex behavior for the direct probe remains unverified; a
cancelled resolver must never be silently treated as approval or retried as
authorization through another mechanism.
The following dated notes describe earlier stages of this work.

**Transport and lifecycle follow-up, 2026-11-09:** A synthetic SDK client and
server also exercised real loopback streamable HTTP in both legacy and modern
session modes. Explicit acceptance reached a harmless marker; false, decline,
cancel, malformed content, missing capability and a delayed acceptance after
client cancellation did not. Concurrent sessions with different decisions did
not authorize each other's requests. This is not a real agent UI or FreeCAD bridge
test. The reproducible HTTP probe and initial approval lifecycle implementation
are in the independent checkout `/private/tmp/freecad-approval-research` on
branch `codex/approval-guard-research`; they are uncommitted and not yet wired
into production. Its lifecycle tests cover immutable content, expiration,
single consumption, cancellation, bounded admission and shutdown races. The
prototype now queues inert approval tickets and claims the approved content only
when a consumer starts work; tests cover queued cancellation, expiry, duplicate
scheduling, queue saturation and shutdown. This has not been integrated with
the bridge queue or a dialog, and it cannot stop already claimed work. The
integration must preserve those properties across disconnect and shutdown
before claiming a production guard. An unconnected FreeCAD review-dialog
prototype now rejects unrepresentable or deceptive control characters, uses a
read-only full-text widget and defaults to denial; unit tests and a real
PySide6 offscreen accept/close probe pass. The probe is not an actual FreeCAD
host, interactive review, Qt5, or production transport test. A bounded review
coordinator now wakes transport workers on decision, timeout or shutdown and
retains request IDs with execution tickets; its tests include duplicate waiters
and late decisions. A controller can serialize local dialogs and retain an
approved dialog until its ticket is consumed; stand-in and PySide6 offscreen
tests cover its accept and close paths. The controller remains unconnected to
the listener and FreeCAD's Qt event loop.

**Bridge disconnect finding:** A loopback socket test against the current
`_handle_socket_client` with a blocked, harmless handler shows that closing the
client connection does not cancel the in-flight handler. This test replaces
authentication and execution, so it establishes the socket-loop behavior, not
end-to-end guard enforcement. The future reviewed-execution path must detect
disconnect and invalidate its pending approval before execution; the existing
handler cannot simply be reused with a blocking approval wait. XML-RPC also
needs an independently verified cancellation design because its listener
handles requests synchronously. Do not attach or advertise the new guard until
these paths fail closed.

One transport design to evaluate is a two-stage authenticated request: create a
bounded local review without enqueuing executable work, then require a separate
authenticated commit for that same immutable payload before its deadline. Bind
the request to the authenticated client and consume it exactly once. This avoids
blocking the synchronous XML-RPC listener during the dialog and prevents approval
alone from executing after the initial connection disappears. It does not by
itself detect a vanished client or revoke a previously approved request: define
lease/cancellation and connection semantics explicitly, and do not advertise
disconnect cancellation until it is tested. For JSON-RPC, compare this with
monitoring the connection while approval is pending, including pipelined input.
For either approach, an execution that has already started remains non-cancellable.

The isolated checkout now has a two-stage broker prototype with bounded
admission, authenticated-identity binding, explicit commit, expiry,
cancellation and single-use concurrent commit tests. The default per-user pairing
credential can be shared by multiple processes, so the same authenticated
identity does not prove the same agent or process made both calls. The broker
does not itself detect disconnect or solve that shared-credential limitation.
The isolated checkout also has a tested XML-RPC authentication helper that can
return the verified credential ID while consuming the challenge once.

The isolated checkout also contains experimental socket and XML-RPC review
routes that pass an identity only after verifying request-bound authentication.
The XML-RPC listener clears the request-local identity when each request ends.
Both routes are disabled unless a trusted local broker is explicitly installed;
the current bridge startup does not install one. Tests exercise forged proofs,
wrong-identity commits, replay, stale XML-RPC identity and real socket
disconnects. The experimental socket path now binds reviews to a particular
authenticated connection and cancels pending and scheduled tickets when the
server observes its closure; tests also reject another connection using the
same credential. A commit can still race detection of a network disconnect, and
claimed Python cannot be stopped. XML-RPC has no equivalent connection-bound
revocation yet. These routes are not a production guard: startup does not
install the broker or GUI controller, and the legacy raw endpoint remains
available. A queue pump in the isolated prototype claims the exact approved
content once on the checked Qt GUI thread and retains a bounded result for its
owner. Unit and socket tests use a simulated executor, not a FreeCAD host.
An isolated, explicitly enabled PySide6 offscreen probe now exercises the Qt
controller, authenticated socket and XML-RPC review, approval/denial, queue
execution and result retrieval with a synthetic FreeCAD module. It found and
fixed a denial-status issue. This is not an installed FreeCAD test or a
production enablement; host-level cross-thread teardown, XML-RPC revocation and the
legacy raw endpoint still need resolution.

The experimental review controller now invalidates its broker synchronously
on shutdown and uses a queued Qt signal to dispose of its dialog on the GUI
thread when shutdown is requested elsewhere. A PySide6 offscreen probe covers
the relay, and the combined synthetic-host probe exercises worker-requested
review shutdown. This does not verify the broader bridge's existing timer and
listener teardown from a worker, FreeCAD-host shutdown, or Qt5 behavior.

| Client and transport | What has been observed | What remains unknown |
| -------------------- | ---------------------- | -------------------- |
| Python SDK 2.3.0 in-process, legacy | Resolver and direct calls reached the synthetic callback; denial and error cases did not reach the marker. | Real UI rendering, network transports, long/hostile text and late responses. |
| Python SDK 2.3.0 in-process, modern | Resolver reached the synthetic callback; direct `Context.elicit` failed without a back channel. | Real harness support for input-required retries, persistence and UI behavior. |
| Codex CLI 0.167.0, stdio, noninteractive `approval: never` | On a separately authorized unsandboxed launch, a destructive-annotated probe was blocked before the call. An actually read-only resolver probe returned an elicitation decline and did not report approval. | Interactive desktop/CLI display, negotiated protocol, truncation, explicit approval, cancellation, timeout and automatic approval. |
| Claude Code 2.1.319, stdio, noninteractive `-p` | After login refresh, the default permission policy rejected the probe before execution. With a one-command allow rule for the harmless probe alone, the resolver returned `elicitation was cancel`; its body did not run. | Interactive display, negotiated protocol, explicit approval, denial, timeout, truncation and other settings. |

The [SDK elicitation documentation](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/handlers/elicitation.md)
describes both mechanisms and says a client can decide how to handle a request.
For each real harness, record its version, transport, protocol, client settings,
visible full code/path, actual response and whether the operation occurred;
never infer a human approved it solely from an `accept` response.
The same harmless probe can be started over stdio with `--serve`; its tools
never execute the supplied text or connect to FreeCAD. The read-only tool is
accurately annotated for the probe itself and must not be used to infer how a
client treats a genuinely destructive tool. The Claude CLI runs reported
session-start hook errors because the sandbox denied their session-directory
creation; repeat outside that restriction before generalizing their results.

**Proposed fail-closed design, pending the real-client matrix:**

1. At the FreeCAD bridge's authenticated execution boundary, classify requests
   before scheduling GUI work. Require a locally controlled approval policy for
   model-supplied Python and macro execution. Inventory direct XML-RPC, socket,
   embedded and startup-script paths so an alternate entry point cannot bypass
   the policy. Preserve internally generated CAD operations and existing pairing;
   distinguish their trust boundary from arbitrary client-supplied code.
2. For interactive GUI sessions, show the complete action and exact code in a
   FreeCAD-owned review dialog, defaulting to deny. Bind each decision to a
   single immutable operation and payload; enforce a size limit and deny if
   content cannot be displayed completely. Serialize or queue reviews safely,
   expire requests, and deny on disconnect, shutdown, cancellation or timeout.
   Do not enqueue executable work before approval. Keep headless execution
   denied by default until an independently configured policy is designed.
3. For files, open safely, display the exact bounded bytes and execute those
   same bytes after approval; do not reopen a mutable path. Resolve encoding,
   symlink handling, macro semantics and compatibility with FreeCAD before
   implementing this. If identical-byte execution cannot preserve semantics,
   leave the tool disabled rather than approve only a path.
4. Elicitation and tool annotations can improve visibility and interoperability,
   but neither attests that a human reviewed the content. Use the SDK resolver
   rather than relying exclusively on `Context.elicit`; do not treat capability
   advertisement, auto-approved clients or model-generated acceptance as a
   trusted approval. Client-only approval may be a user-chosen workflow, not a
   substitute for the FreeCAD-side gate.
5. Design any unattended override separately: off by default, configured by the
   human outside MCP, clearly visible, revocable and specific about scope. It
   intentionally weakens the approval requirement and must not be silently
   enabled by a client. Test both transports, GUI/headless, startup preferences,
   exact-content binding, concurrent requests, race conditions and failures.

This is a design direction, not an implemented guard. It requires resolving how
the current bridge distinguishes internal generated Python from arbitrary
client input without creating a bypass, and how remote/headless users opt in.
A client-provided `trusted` flag or a second method using the same unrestricted
pairing credential would not establish that distinction. Consider narrowly
typed bridge operations and server-side validation, or enforce review for every
Python request until a stronger boundary exists; either choice has compatibility
and usability costs that need a separate design and tests. Both
`src/freecad_mcp/bridge/xmlrpc.py` and `src/freecad_mcp/bridge/socket.py`
currently use `execute_python` for routine bridge operations as well as the
arbitrary-code tool, so an unconditional bridge-level prompt would affect normal
modeling and even some status checks. A safe distinction cannot be inferred
from the client-provided Python alone.

**Implementation constraints from the current code:** Both authenticated
transports converge on `_execute_via_queue`, which creates an
`ExecutionRequest`; `_process_queue` marks it running and executes it on the
FreeCAD thread. A queued timeout cancels work, but running Python cannot be
cancelled. In XML-RPC, `get_view` also builds Python and calls this queue. The
XML-RPC and socket `run_macro` implementations generate a wrapper that opens
the file and executes its content inside FreeCAD. Approving that wrapper alone
would not approve the macro's bytes; a secure implementation needs a dedicated
bridge-side read-and-review operation that retains those bytes through execution.
Embedded mode reads and runs the file separately and needs its own policy.

Separate the approval deadline from the execution deadline: pending requests
must not enter the executable queue, and a late approval must not revive an
expired or disconnected request. Use an atomic state transition so only one
approval can enqueue one immutable payload, and never report that running code
was cancelled merely because its caller timed out. A GUI dialog must be
scheduled on the Qt main thread without blocking the event loop that processes
approval, and bounded pending requests must not exhaust listener threads. Test
the actual GUI and both transport lifecycles rather than inferring these
properties from the SDK probe.

**Candidate delivery sequence:**

1. Implement a default-deny gate for the MCP server's explicit arbitrary-code
   tools. Until a trusted review channel exists, these operations remain
   unavailable even when the unsafe profile is enabled; leave `run_macro`
   unavailable until exact-byte review works. This is a narrower server-tool
   guarantee: another paired
   bridge client can still invoke the bridge's raw execution endpoint. Display
   that limitation and do not claim bridge-wide approval enforcement. Test
   every affected unsafe tool, including transactional execution and macro
   creation/editing, rather than guarding only `execute_python`.
2. Introduce a bridge-owned approval request and GUI dialog, using a bounded
   one-time request with a unique ID, immutable action/code and expiry. Show
   the full code and its permissions; default deny on window close, missing GUI,
   shutdown, timeout, invalid response or inability to display the whole input.
   The decision must be tied to the exact pending request, not a reusable token
   controlled by the caller. Keep authentication and existing bridge execution
   timeouts distinct from the approval deadline.
3. Move the final raw-execution authorization into the workbench so separately
   paired clients cannot bypass it. Initially review all raw execution or
   disable that entry point. To avoid repeated prompts for routine modeling,
   design constrained, typed bridge operations implemented and validated in
   FreeCAD; each operation must have a deliberately bounded capability and
   reject dynamic Python or unrestricted path/command parameters. Classifying
   a request as typed alone does not make it safe. Assess the impact on the
   supported legacy XML-RPC/socket interfaces and embedded mode before rollout.
4. Add exact-byte macro review on the FreeCAD side only after defining encoding,
   include/import behavior, argument semantics and safe file handling. The
   approved bytes must be the bytes passed to the interpreter; this does not
   sandbox imports or later file/network access. Do not restore the macro tool
   until those invariants and the GUI/headless failure cases are verified.
5. Evaluate optional client elicitation as additional context, using the
   resolver path for mixed protocol versions. Its result cannot waive the
   FreeCAD-side review. Any user-selected unattended mode needs a separate,
   reviewed threat model and explicit control outside the agent's authority.

For each stage, verify with integration tests that a rejected, expired, closed,
disconnected, duplicated or late request causes no mutation, and that an
approved request executes exactly once. Exercise concurrent approvals, queue
saturation, GUI shutdown, both wire protocols, headless mode, and changes to a
macro file between display and execution. Verify the supported FreeCAD/Qt
matrix and representative real client UIs before claiming human review.

1. [ ] **P0 — Establish the client approval matrix.** For supported harnesses
   and negotiated MCP protocol versions, test tool-call approval and elicitation:
   whether complete code and model-selected paths are visible without truncation,
   client capability reporting, decline/cancel/timeout, and explicit user
   auto-approval. Verify the installed Python SDK's support for both the older
   elicitation flow and the newer input-required flow. Record versions and real
   observations; descriptions and annotations are hints, not enforcement.
2. [ ] **P0 — Make dangerous calls reviewable and fail closed.** Inventory
   model-supplied Python, macro files and model-selected filesystem operations;
   add accurate risk annotations and client-facing descriptions. Prototype
   default-on elicitation with full exact code or relevant path and an explicit
   approval response. Unsupported or unverified clients, errors, denial, and
   timeout must not run the operation. Bind approval to exact content and action;
   never truncate displayed code without blocking execution. Distinguish fixed CAD
   operations implemented internally in Python from model-supplied executable code.
3. [ ] **P0 — Provide a trusted fallback and explicit unattended opt-in.** If a
   client cannot provide a verified approval experience, offer an in-FreeCAD
   review dialog with default deny where GUI interaction is available, or keep
   dangerous operations unavailable. Design an independently user-controlled,
   off-by-default unattended override with an in-interface full-permissions
   warning and visible active state; the agent must not be able to enable it via
   an MCP call. Specify headless behavior, persistence, revocation, per-client
   scope and migration. Elicitation depends on client behavior and cannot prove
   a human saw the code; do not call it trusted against a malicious client.
4. [ ] **P0 — Handle executable files without a review race.** Keep macro
   execution gated until it can show the full exact file contents to the user in
   FreeCAD or be removed from the exposed tool surface. Approve and execute the
   same immutable bytes, guard against file replacement and symlink races, and
   verify rejection, cancellation, oversized files and GUI/headless paths.
   Verify with FreeCAD maintainers whether MCP elicitation alone meets their
   proposed rule for code from a file; do not assume it does.
5. [ ] **P0 — Communicate and test the actual trust boundary.** Add a visible
   FreeCAD startup warning and persistent listening/unsafe-mode status; preserve
   loopback, pairing and explicit opt-in for auto-start. Test startup, denial,
   partial listener failures and user preferences across supported Qt/FreeCAD
   versions, and ensure no generated client settings enable auto-approval.
6. [ ] **P1 — Make remote use accessible without silent exposure.** Document and
   test SSH forwarding and SSH-launched stdio first, then investigate a guided
   setup that handles key-based login, host-key verification, connection status,
   failure recovery and teardown without asking users to hand-build a tunnel.
   Separately evaluate a direct, opt-in transport only if the Index permits it:
   specific user-selected address, no wildcards, per-address confirmation,
   mandatory authentication and encryption with verified server identity, usable
   certificate provisioning/rotation, and tests against actual MCP clients. Keep
   the FreeCAD listener loopback-only by default; pairing is not encryption and
   neither control protects against an authorized malicious agent. Do not promise
   remote support until client compatibility and the accepted policy are known.

### P1: Alternatives, counterpoints and design decisions

- **Remote access:** chennes recommends SSH local forwarding or an SSH-launched
  stdio server. Document and test these with a concrete topology, user isolation,
  teardown, host-key verification and pairing; no direct remote bridge listener
  is needed for those cases. The proposed exception discussed later in the
  thread is not yet in the PR: if maintainers adopt it, weigh an explicit
  per-address consent, specific address (no wildcard), mandatory client-verified
  encryption and authentication against operational complexity. HTTP MCP clients
  may not support certificate pinning; verify actual client support rather than
  assuming an unverified self-signed certificate is sufficient. Never silently
  widen listener binding or treat authentication as protection from a compromised
  authorized client.
- **Approval scope:** The proposed bridge rule delegates review of inline code
  and model-selected file paths to the agent client; it does not require an
  in-FreeCAD dialog for every fixed CAD operation. Preserve practical autonomous
  workflows under explicit client/user control, while making risky tool inputs
  inspectable and providing a safer default profile. Do not claim that client
  prompts prevent prompt injection or that an agent is safe merely because a
  user clicked approval; clearly disclose auto-approval's risk and limits.
- **Single undo transaction:** The PR describes this as best practice for
  add-ons running approved code, not a mandatory bridge requirement. First test
  user-owned transactions, nested transactions, rollback, multiple documents,
  asynchronous execution and timeout/late completion. A blanket transaction
  cannot undo filesystem/network effects or guarantee atomicity; prefer scoped
  transactions for supported mutations and explicit partial-failure reporting,
  with a user-visible undo boundary only where FreeCAD semantics support it.
- **Sandbox and automatic filters:** A policy library may help with narrowly
  defined tools, but arbitrary Python cannot be made safe by naming a setting
  sandbox or filtering strings. Prefer a smaller exposed tool profile and
  explicit client approval now; separately evaluate enforceable process/OS
  isolation, resource limits and capability boundaries before making security
  claims. Pairing protects the listener, not against a malicious paired client
  or a process acting as the same user.
- **Review overhead and proportionality:** The proposed service-consent rules
  fit an add-on that actually contacts a provider; adding a provider picker or
  storing vendor credentials in this bridge would introduce a new trust boundary
  without addressing the external client's data flow. Document ownership and
  user choices instead, and revisit if the architecture changes. Similarly,
  require permission protection for add-on-created files without overriding a
  user's deliberate choice of an export path; ask maintainers about any policy
  wording that appears to conflate the two.

## Executive decision

**Historical decision as of 2026-11-03:** The release proceeded after this
snapshot. See the current planning update and priorities above before acting.

Do not publish the current `main` branch as a stable release.

The application is functional and has substantial tests, documentation, and
release automation. It has also already been released publicly: GitHub has
server and workbench `0.6.2` releases, while PyPI currently has server `0.6.1`.
The practical problem is therefore not a first release. It is repairing a
partially released product whose distribution channels, dependency constraints,
security model, and repository metadata have diverged.

Target a **`0.7.0` stable release** after validating the published RC4
candidates and completing the remaining release gates. PR #122 migrated the server to the MCP Python SDK 2.x API,
and PR #147 refreshed the locked SDK to 2.3.0 plus the stable dependency and
security-tool set. Stdio, Streamable HTTP, first-tool-call, unit, GUI FreeCAD,
and headless FreeCAD integration checks pass on those merged changes. Complete
the remaining security, packaging, clean-install, and FreeCAD compatibility
gates before stable publication. Follow with tool-catalog profiles,
complete risk annotations, task-oriented evaluations, and MCP Registry
publication.

Do not call either release `1.0`. A `1.0.0` release should follow at least one
release-candidate cycle and a short compatibility soak across supported FreeCAD,
Python, operating-system, and MCP-client combinations.

## Immediate release blockers

| Priority | Blocker                                                         | Why it blocks release                                                                                                                | Required result                                                                                                       |
| -------- | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| Resolved | Unauthenticated code execution bridge                           | PR #155 added per-user pairing and authenticated loopback bridge transports; PR #156 tests real FreeCAD on Linux, macOS, and Windows | Preserve these controls and document the same-user and remote-access limitations                                      |
| Resolved | Screenshot capture compatibility and cleanup                    | PR #160 fixed proxy checks, rendering, camera restoration, and failure cleanup                                                       | Preserve the real Qt5 and Qt6 screenshot regressions in the release matrix                                            |
| P0       | MCP 2.3 migration needs final artifact certification            | The merged migration and GUI/headless CI pass, but the exact unlocked wheel/client matrix is incomplete                              | Verify the built wheel through stdio and HTTP on supported Python, FreeCAD, operating-system, and client combinations |
| Resolved | Workbench release archive and license metadata                  | PR #161 builds ZIP and tarball packages with matching manifest, license files, and attribution                                       | Verify the tagged release artifacts and publication in the release candidate                                          |
| Resolved | Runtime connection default                                      | PR #162 makes XML-RPC the default and embedded mode an explicit choice across configuration and startup                              | Preserve cross-platform startup coverage and the documented embedded-mode platform limitations                        |
| Resolved | Published identity                                              | PR #163 corrected repository metadata and publisher configuration                                                                    | Verify provenance and publication for the candidate                                                                   |

The MCP HTTP listener's former `0.0.0.0` default and missing Host/Origin policy
were fixed by PR #122. Do not reintroduce that exposure to solve the container
topology reported in #139. PR #155 now requires pairing and restricts the bridge
to loopback. The accepted boundary does not defend against malicious processes
running as the same OS user.

## Live issue and pull-request triage

**Triage date:** 2026-10-28

**Historical inventory at the 2026-10-28 triage:** 5 open issues, 1 open
human-authored pull request, and zero open Dependabot pull requests

**Remote `main` at triage:** `b105364`, the merge commit for PR #162

**Previous baseline:** The 2026-09-13 inventory was 15 issues, 11 pull
requests, and remote `main` at `bde407c`. PR #122 and PR #147 are now merged.
Redundant MCP and dependency pull requests have been closed and linked to those
merges.

**Completed cleanup:** Maintainer comments were posted on every open
human-authored pull request. PRs #112 and #141 were closed. Issues #19 and #96,
issues #104, #120, #121, #128, #134, and #136 were commented and closed as resolved,
fixed, or duplicate. PR #140 closed issue #138, PR #151 closed issue #139, and
PR #152 closed issue #143 with the fail-closed Qt startup, safe container
documentation, and timeout/concurrency fixes.
PR #100 closed issue #94 after its property compatibility chain and real
FreeCAD operation tests passed in the supported Qt5, stable Qt6, and Qt6 canary
lanes.
PR #101 closed issue #95 after external geometry counts were verified against
real FreeCAD link-subelement lists in the supported compatibility lanes. New
PR #154 closed issue #142 with bounded object-property serialization. PR #155
authenticated the bridge and added HTTP API-key support; PR #156 added real
FreeCAD authentication coverage on Linux, macOS, and Windows. PR #157 added
the Pages landing page. PR #123 fixed pocket no-change reporting and implicit
`.env` loading, closing #99 and #105, and corrected socket screenshot proxy
handling. PR #159 replaced closed contributor PR #129 with owned-timer cleanup
and fail-closed startup. PR #137 fixed installed workbench imports and standalone
bridge registration; its stable Qt5, stable Qt6, weekly canary, and Linux,
macOS, and Windows authentication checks passed. PR #137 also corrected the
contributor documentation links. PR #160 closed screenshot issues #82 and #92;
all CI lanes passed, including real FreeCAD 1.0.2/Qt5, stable Qt6, and weekly
Qt6 GUI tests. Contributor PR #102 was closed with thanks and credit. The
screenshot fix is included in the published RC4 candidates; it awaits a stable release.
PR #161 repaired workbench release packaging and adopted Apache 2.0 while
retaining prior MIT terms and notices. Both archive formats were installed and
loaded in real FreeCAD Qt5 and Qt6 CI; all checks and CodeRabbit passed. The
fix is included in the published RC4 candidates and awaits a stable release. Issues #73, #87, and #97 were
updated at the time for their outstanding acceptance criteria.
PR #162 aligned the configuration and CLI default to XML-RPC, preserved
explicit embedded mode, and tested default startup with real FreeCAD on Linux,
macOS, and Windows. It also corrected pairing and source-install guidance.
Its CI workflows passed; the final CodeRabbit re-review was rate-limited, and
all reported findings were addressed. Issues #73, #87, and #97 were later
closed; #169 tracks the Addon Manager listing.
CAM feature request #153 was implemented by PR #174 and is closed. The only
open repository issue at this update is #169 for Addon Manager listing.

This queue combines user impact, release risk, ease, and whether a usable pull
request already exists. Effort is estimated for one maintainer who knows the
repository and includes focused tests and documentation:

- **XS:** less than half a day
- **S:** one to two days
- **M:** three to five days
- **L:** one to two weeks
- **XL:** a multi-week design or migration

### Fix-first implementation order

The initial implementation focus is corrective work: security and data
integrity, FreeCAD compatibility, regressions, packaging, and inaccurate
documentation. New catalog profiles, tool redesigns, and other product features
are deferred until this queue is complete.

| Order | Priority | Effort | Work item                                               | Issue or PR disposition                                                                                                                                                                                                                                                                                                                                                          | Why this position                                                                                                                                                                                                                                                                                           |
| ----: | :------: | :----: | ------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1     | P0       | S      | Restore Qt6-only workbench startup                      | **Completed:** [PR #140](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/140) closed [#138](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/138)                                                                                                                                                                                                 | Qt5, stable Qt6, weekly Qt6 canary, GUI, and headless checks passed with fail-closed GUI startup.                                                                                                                                                                                                           |
| 2     | P0       | XS     | Correct the unsafe container instructions               | **Completed:** [PR #151](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/151) closed [#139](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/139)                                                                                                                                                                                                 | The documentation preserves the loopback-only execution boundary and directs Linux Docker Engine users to run the MCP server on the host.                                                                                                                                                                   |
| 3     | P0       | M      | Fix timeout and XML-RPC concurrency behavior            | **Completed:** [PR #152](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/152) closed [#143](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/143)                                                                                                                                                                                                 | Configured/per-call values reach every mode, XML-RPC access is serialized, queued socket work is cancelled, and late execution is documented and tested.                                                                                                                                                    |
| 4     | P0       | S      | Fix symmetric Part Design operations                    | **Completed:** [PR #100](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/100) closed [#94](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/94)                                                                                                                                                                                                   | Pad prefers `SideType` and falls back to `Midplane`/`Symmetric`; Revolution and Groove use the applicable fallbacks, and real operations pass across the supported FreeCAD lanes.                                                                                                                           |
| 5     | P0       | S      | Fix external-geometry counting                          | **Completed:** [PR #101](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/101) closed [#95](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/95)                                                                                                                                                                                                   | Both tools count referenced subelements and the live regression verifies multiple edges from one feature.                                                                                                                                                                                                   |
| 6     | P0       | S-M    | Safely serialize common FreeCAD properties              | **Completed:** [PR #154](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/154) closed [#142](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/142)                                                                                                                                                                                                 | A shared bounded serializer handles link properties with transport parity and real FreeCAD regression coverage.                                                                                                                                                                                             |
| 7     | Resolved | S-M    | Fix startup configuration and silent pocket success     | **Completed:** [PR #123](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/123) closed [#99](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/99) and [#105](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/105).                                                                                                                 | Reports measured pocket volume changes and stops implicit working-directory `.env` loading; includes FreeCAD regression tests.                                                                                                                                                                              |
| 8     | Resolved | M      | Fix shutdown crash and headless auto-start safely       | **Completed:** [PR #159](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/159) replaced closed [PR #129](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/129), crediting its contributor.                                                                                                                                                           | Releases owned timers on their owning thread and requires positively identified headless mode.                                                                                                                                                                                                              |
| 9     | Resolved | S      | Make installed workbench imports reliable               | **Completed:** [PR #137](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/137).                                                                                                                                                                                                                                                                                    | Package-relative imports avoid process-wide path shadowing; both packaged layouts and standalone registration have regression coverage.                                                                                                                                                                     |
| 10    | Resolved | M      | Finish screenshot compatibility, rendering, and cleanup | **Completed:** [PR #160](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/160) closed [#82](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/82) and [#92](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/92); contributor [PR #102](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/102) was closed with credit. | Shared capture code uses capability checks, renders and fits geometry, restores the camera and animation state, and cleans temporary files on failure. Real Qt5 and Qt6 GUI tests cover XML-RPC and socket; embedded is covered by unit tests.                                                              |
| 11    | Resolved | XS     | Correct installation documentation                      | PR #164; contributor PR #124 closed with thanks                                                                                                                                                                                                                                                                                                                                  | Corrected guidance and retained contributor credit.                                                                                                                                                                                                                                                         |
| 12    | Resolved | XS     | Repair capabilities metadata                            | PR #166 fixed #135                                                                                                                                                                                                                                                                                                                                                               | Screenshot parameters and response metadata now match the tool.                                                                                                                                                                                                                                             |
| 13    | P0       | S-M    | Verify release packaging and identity                   | PR #163 fixed metadata; RC4 published; stable verification pending                                                                                                                                                                                                                                                                                                               | Finish independent clean-install testing and verify stable publication.                                                                                                                                                                                                                                     |
| 14    | Resolved | S-M    | Make installation cross-platform                        | PR #165; #97 closed                                                                                                                                                                                                                                                                                                                                                              | Portable installer and Windows CI cover profile selection and status.                                                                                                                                                                                                                                       |

### Remaining release acceptance criteria

The maintenance-release queue is complete only when all of these are true:

1. A clean, unlocked installation resolves MCP 2.3.x and performs `initialize`,
   `tools/list`, and at least one real `tools/call` over stdio and Streamable HTTP
   without relying on the repository lockfile.
2. Starting from a directory containing unrelated secret-shaped `.env` entries
   neither crashes nor reads those entries into the configuration model.
3. Pad, Revolution, Groove, external geometry, curved/multi-object export,
   screenshot, and pocket regressions run in the required FreeCAD 1.0.2/Qt5 and
   dynamically resolved latest-stable/Qt6 lanes, not only mocks of generated
   Python strings.
4. Screenshot tests cover supported and unsupported active views, non-empty image
   data, preserved camera state, and cleanup after a forced `saveImage` failure.
5. Subtractive operations report a measurable postcondition, including a
   distinct no-change result.
6. HTTP listens only on loopback unless a user explicitly changes the bind
   address; its startup test targets the actual selected MCP SDK.
7. The exact wheel intended for PyPI passes the same clean-install and real tool
   call test on Linux, macOS, and Windows.

### Open pull-request disposition summary

| Pull request                                                               | Recommended action               | Merge or closure condition                                                                                                |
| -------------------------------------------------------------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| [#124](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/124) | Closed with thanks               | Corrected guidance merged in PR #164; installer follow-up merged in #165.                                                 |

### Completed closure and canonicalization summary

| Item                                                                                       | Result                              | Rationale and traceability                                                                                          |
| ------------------------------------------------------------------------------------------ | ----------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| [Issue #19](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/19)           | Closed as resolved                  | The original malformed wiki source was removed on 2026-01-06. Addon Index and installer work remain in #73 and #97. |
| [Issue #96](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/96)           | Closed as fixed                     | Commit `7ae8191` in PR #47 replaced incorrect tessellation with `MeshPart.meshFromShape`.                           |
| [Issue #104](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/104)         | Closed as duplicate of #73          | PR #124 corrects the premature Addon Manager documentation.                                                         |
| [Issue #120](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/120)         | Closed as duplicate of #82          | PR #123 contains the remaining socket-path proxy correction.                                                        |
| [Issue #121](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/121)         | Closed as duplicate/fixed           | Current source contains `7ae8191`; release lag remains in #87.                                                      |
| [Issue #128](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/128)         | Closed into #82, #92, and #87       | The Intel macOS/FreeCAD 1.1.4 reporter was invited to validate `0.7.0rc1`.                                          |
| [Issue #134](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/134)         | Closed as duplicate of #94          | PR #100 remains the canonical compatibility implementation.                                                         |
| [Issue #136](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/136)         | Closed as resolved                  | Human dispositions were posted on PRs #123 and #124.                                                                |
| [Issue #94](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/94)           | Closed as fixed                     | PR #100 added property compatibility and live Pad, Revolution, and Groove regressions.                              |
| [Issue #95](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/95)           | Closed as fixed                     | PR #101 counts linked subelements in both affected tools and tests the real FreeCAD representation.                 |
| [Issue #142](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/142)         | Closed as fixed                     | PR #154 added bounded property serialization and transport regression coverage.                                     |
| [PR #112](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/112)              | Closed, retained as design research | The 118-file conflicting rewrite was not a safe merge unit.                                                         |
| [PR #141](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/141)              | Closed as duplicate of #100         | Symmetric-operation fixes are consolidated in canonical PR #100.                                                    |
| [Issues #99 and #105](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/99) | Closed as fixed                     | PR #123 fixed pocket no-change reporting and implicit `.env` loading.                                               |
| [PR #129](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/129)              | Closed with credit                  | PR #159 incorporated and revised the contributor's startup and timer fixes.                                         |
| [Issues #82 and #92](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/160)   | Closed as fixed                     | PR #160 fixed screenshot compatibility and rendering; the fix is in RC4 and awaits stable publication.              |
| [PR #102](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/102)              | Closed with credit                  | Its rendering and framing investigation informed merged PR #160.                                                    |
| [PR #160](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/160)              | Merged                              | Real FreeCAD Qt5 and Qt6 screenshot checks and CodeRabbit review passed.                                            |
| [PR #137](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/137)              | Merged                              | Fixed installed workbench imports and standalone bridge registration.                                               |
| [PR #100](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/100)              | Merged canonical fix                | FreeCAD 1.0.2/Qt5, stable Qt6, and weekly Qt6 canary checks passed before merge.                                    |
| [PR #101](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/101)              | Merged canonical fix                | Live external geometry regression passed across the supported FreeCAD compatibility lanes.                          |

The reported installation and capability issues #73, #87, #97, and #135 are
closed. Verify the released package despite #87 closing; #169 tracks the Addon
Manager catalog. CAM request #153 is closed after PR #174.

### Deferred feature/design backlog from closed PR #112

Preserve the contributor's real-world local-model results, but separate the
architecture decisions from the deletion of the existing catalog:

1. **S, high value:** Add task-completion evaluations and retain the current
   catalog unchanged. This creates a baseline for comparing designs.
2. **M, high value:** Add an opt-in parametric profile alongside the existing
   profile. Measure tool-selection accuracy and context size.
3. **M, high value:** Introduce shared structured postconditions and FreeCAD
   diagnostics for recompute, constraint, transaction, and mutation failures.
4. **M-L, high risk:** Move transaction ownership to one executor boundary with
   rollback integration tests.
5. **S-M, medium value:** Add progressive guides as on-demand MCP resources.
6. **L, breaking:** Remove or rename legacy tools only after profile comparison,
   deprecation, migration documentation, and a `0.7.0` release candidate.

This ordering lets the project measure whether the redesign improves task
completion before accepting its largest compatibility cost.

#### Focused follow-up from PR #112

Use [PR #112](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/112)
as the source of the contributor's proposal and implementation context.

- **Investigate before stable release:** reproduce transaction lifecycle behavior
  in current `main` with consecutive real FreeCAD RPC mutations, including a
  no-change transaction, failure/rollback, user-owned transactions, and GUI and
  headless execution. The contributor's fork reported intermittent conflicts
  associated with application-level transactions. Current tools also call
  document-level `openTransaction` and `commitTransaction`, but the fork's
  conflict guard is not present here; this is a testable risk, not a confirmed
  current regression. Do not introduce executor-owned transactions until the
  ownership and rollback cases have been demonstrated on supported versions.
- **Evaluate before redesign:** compare the existing catalog against the fork's
  focused 55-tool parametric profile using the same representative tasks and
  models. Measure task completion, errors, tool calls, context size, and model
  cost. Research the benefits and drawbacks of a focused tool profile, guided
  multi-step modeling, structured results, and on-demand resources, including
  client support, discoverability, compatibility, maintenance, and model
  behavior. Document the findings and tradeoffs before proposing an approach;
  retain existing tools while testing any opt-in profile.
- **Prototype in small steps:** consider revision-aware document references,
  structured mutation results with explicit solver and recompute diagnostics,
  and topic-specific on-demand guides. Validate stale references, failed or
  partial mutations, and client behavior; avoid claiming that a successful tool
  call proves design intent or that topological references remain stable.
- **Modeling guidance:** evaluate the fork's brief, incremental feature-tree,
  visual evidence, early-save, and validation approach as optional guidance.
  Keep the workflow proportional to task complexity and measure whether clients
  actually consume MCP server instructions and resources.

### Research-informed priorities

**Decision date:** 2026-11-07. This is the execution order for the
research and adjacent release work after the newer P0 security work above.
Items 2 and 3 were addressed by PR #220; item 1 includes ongoing Index review.
Earlier release-phase lists and numbered
research findings preserve context; this list controls sequencing. Effort uses
the XS/S/M/L/XL definitions in the issue triage above and is an estimate for
the stated scope, including tests and documentation.

| Order | Priority and effort | Work and decision | Completion evidence |
| ----- | ------------------- | ----------------- | ------------------- |
| 1 | P0, S-M | **Verify the published 0.7.0 and finish Index readiness.** Reconcile the actual channel and artifact state, then complete the existing #169 requirements: clean paired installation, graphical Addon Manager lifecycle, metadata and license review, and independent feedback. Address confirmed release or security regressions first. | Record versions, digests, OS/FreeCAD/client combinations, lifecycle results, outstanding gaps, and independent feedback. Submit to the Index only when its requirements are met; do not make unconfirmed research leads automatic submission blockers. |
| 2 | P1, S | **Verify sketch DoF and fix any incorrect result and guidance.** Reproduce the suspected `solve()`/`DoF` mismatch in a real supported FreeCAD, then correct the tool, prompt, and resource if confirmed. | Underconstrained, fully constrained, and conflicting sketches distinguish degrees of freedom from solver status; cover supported versions and retain API compatibility. If not reproduced, record the evidence and close the lead. |
| 3 | P1, S-M diagnosis; M fix if needed | **Make modeling failures observable.** Reproduce the missing Report view output and investigate recompute, sketch solver, attachment, and rollback diagnostics. Include the previously observed attachment warnings as a representative case. | A real GUI regression reports the relevant error or explicitly states capture is unavailable; structured results distinguish failed operations, invalid state, and rollback. Record Qt, headless, transport, privacy, and concurrency limitations. |
| 4 | P1, S investigation; M-L only if confirmed | **Verify transaction ownership and late execution.** Exercise consecutive mutations, failed and no-change transactions, user-owned transactions, timeout races, and recovery on both bridge transports. | Record whether a current defect exists and add real-FreeCAD regressions for confirmed failures. Preserve the distinction between queued cancellation and code already running. Redesign transaction ownership only if evidence supports it. |
| 5 | P1, S-M evaluation | **Prototype GUI-driven integration testing.** Evaluate MCP+'s Qt/task-panel approach for one Addon Manager lifecycle or representative task-panel regression using an isolated profile and disposable document. Compare it with existing integration tests and manual steps. | Demonstrate reproducible assertions on visible UI and document state, cleanup after failure, and behavior on at least one supported GUI platform. Document Qt5/Qt6 and macOS/Windows/Linux gaps; promote to the Index gate only if needed to close a specific unverified requirement. |
| 6 | P1-P2, M | **Report busy or stuck FreeCAD independently of GUI work.** Use the timeout findings from item 4 to decide whether a new authenticated status operation is needed. | During a deliberately blocked or long GUI operation, a separate request reports a bounded, accurate state without waiting for the blocked GUI; cover both transports, restart, late completion, and no secrets in the response. |
| 7 | P2, M | **Build a task-completion baseline.** Use representative modeling, attachment repair, measured-part, export/reopen, and CAM tasks to measure existing behavior before adopting workflow guides or changing tool profiles. | Record task definitions, success assertions, model/client and FreeCAD versions, failures, calls and context/cost where measurable; include at least one local and one hosted model when available. Use this as the baseline for items 8 and 9, not an Index prerequisite. |
| 8 | P2, M-L | **Evaluate durable operation results and bounded output.** Build on item 6; compare MCP+/CREATeNG paging and neka-nat jobs. Specify operation state, retrieval, expiry, duplicate requests and restart semantics before implementation. | A design and prototype demonstrate retrieval after caller timeout, bounded storage, pairing enforcement and explicit unknown states. Never automatically replay a mutation; keep GUI/document operations on the GUI thread. Separate worker-process geometry isolation into its own proposal. |
| 9 | P2, M | **Improve parametric verification and evaluate focused profiles.** Compare PR #112 and the print3d profile against item 7's baseline; test parameter variants and visual inspection on disposable copies. | Demonstrate measured improvement without breaking the existing tool catalog; verify geometry, dimensions, feature state, save/reopen and export. Treat image similarity as supporting evidence, not proof of fit. |
| 10 | P2-P3, S evaluation; M implementation | **Compare additional CAM diagnostics.** Identify which MCP+ path, clearance, coverage and G-code comparison capabilities add value beyond our current inspection, check and voxel simulation tools. | A known-good/known-bad test set identifies any gap and FreeCAD version constraints. Do not represent approximate checks as proof of safe machining or holder clearance. |
| 11 | P3, M-L | **Consider optional public GUI automation, physical input, and other expansions.** Use item 5's results to decide whether a public GUI tool surface is worthwhile. Separately assess multi-instance discovery, Desktop packaging and FEM when supported by a concrete user workflow. | Design includes explicit opt-in, capabilities and access control, dialog handling, thread and Qt lifetime safety, platform matrix, compatibility and maintenance cost. MCP+'s XTest physical input is Linux/X11-only; macOS and Windows need independent approaches. Do not treat its in-process Qt driver as a proven cross-platform implementation until tested. |

Item 5 is a test-infrastructure evaluation, not a commitment to expose GUI
control to MCP clients. Prioritize the Qt-level command and widget approach;
physical mouse and keyboard simulation is a separate platform-specific option.
The incomplete fork and non-default-branch inventory below remains research
follow-up and should be continued when the required APIs are available, without
blocking confirmed correctness or Index work.

For each implementation, check upstream licenses and retained notices, credit
the relevant projects and contributors, and link to the source revision. Create
focused issues after confirming the problem and scope; do not bulk-import the
research backlog or substitute a fork's implementation for compatibility and
security review.

### Research related FreeCAD MCP projects and forks

**Research snapshot: 2026-11-07**, compared with local `main` at `5a5620e`.
The findings below are research leads, not claims that external code has been
tested or should be merged. The priority list above distinguishes confirmed
release requirements from follow-up work.
The PR #112 evaluation above remains the canonical plan for that redesign.

#### Scope and limitations

GitHub repository search for the project name and description returned 63
fork-labeled repositories, including renamed forks. Their default-branch tips
and recent histories were inspected; three failed initially and their tips were
retried. Most tips match historical upstream commits. Search is not the GitHub
forks API: it may omit renamed, unindexed, private, or detached repositories.
It also does not enumerate every non-default branch. Therefore this is not a
complete audit of every fork or every commit. Review non-default branches and
compare full histories using the GitHub forks/compare APIs when available; retain
the snapshot date and record any additional candidates. Direct `gh api` access
was unavailable during this review. MCP+ was found separately because GitHub
does not identify it as a fork.

The old [comparison](docs/COMPARISON.md) names five earlier projects. Their
current READMEs and recent default-branch history were reviewed alongside MCP+,
CREATeNG, blwfish and seansackowitz. These are source-level leads, not measured
cross-project benchmarks. Check the exact revision, license, notices and authors
before borrowing implementation; credit the specific contributors and upstream
projects when implementing their ideas. blwfish identifies its license as
LGPL-2.1; avoid copying its code into this MIT project without a license review.

#### Research findings and candidate details

The numbered entries below retain source links and analysis; the authoritative
execution order and release gates are in the priority list above.

1. **S: verify sketch degrees of freedom and correct guidance.**
   [thopman's change](https://github.com/thopman/freecad-addon-robust-mcp-server/commit/23c03808d22b6c8357f988bdb45ac2a930870a6f)
   replaces `sketch.solve()` with `sketch.DoF` for degrees of freedom. Current
   `src/freecad_mcp/tools/partdesign.py` returns `sketch.solve()` as `dof`, and
   the prompt and resource repeat that assumption. Verify the API semantics on
   supported FreeCAD versions with underconstrained, fully constrained, and
   conflicting sketches; use the actual DoF property where supported and
   report solver status separately. Add real FreeCAD regressions and fix the
   guidance. This is an identified suspect, not yet a reproduced failure.
2. **M: diagnose failed models and capture the Report view.** Current
   `validate_document` and `recompute_document` already report some invalid
   objects, but the release notes above record a real empty console-log result
   while the Report view contained messages. Evaluate the fork's
   [recompute diagnosis](https://github.com/pepijndevos/freecad-addon-robust-mcp-server/commit/634acdd61d112ae27128ba5289e47f312a0ae257),
   [solver feedback](https://github.com/pepijndevos/freecad-addon-robust-mcp-server/commit/6f07cc4587f02b88ba8c98fbb3ba23cff99d90f3),
   and [console capture](https://github.com/pepijndevos/freecad-addon-robust-mcp-server/commit/2fcaff7afc5b9726bf960ba30d14daf36d2adda4),
   as well as [blwfish's diagnostic workflow](https://github.com/blwfish/freecad-mcp/blob/main/docs/diagnostics.md).
   Reproduce missing messages first; distinguish solver status, FreeCAD object
   errors, Report view text, and actual rollback outcome. Test Qt5/Qt6, both
   bridge transports, headless behavior, large output and concurrent calls.
   Process-wide descriptor redirection could capture other threads or sensitive
   data and destabilize FreeCAD; do not adopt it without isolation tests.
3. **M: independently reachable busy/stuck status and timeout semantics.**
   [MCP+](https://github.com/Connor9220/freecad-mcp-plus) exposes a status call
   that can answer while GUI work is blocked; [neka-nat's execution guide](https://github.com/neka-nat/freecad-mcp/blob/main/docs/execution.md)
   describes queue and execution budgets and reports a stuck GUI. Our bridge
   already cancels a request that times out before it starts and reports when
   started code may continue. Test the full XML-RPC/socket behavior when a
   modal dialog or long operation blocks the GUI, including simultaneous status
   calls, restarts and late completion. Add authenticated status with a bounded,
   thread-safe snapshot and clear unknown/running states if the current behavior
   cannot answer independently. Never claim an executing GUI operation was
   cancelled merely because its caller timed out.
4. **M-L: resumable long operations and bounded output.** MCP+ credits
   [CREATeNG's paging design](https://github.com/CREATeNG/freecad-mcp-bridge)
   for `job_token` and `get_output_page`; neka-nat separately provides job IDs,
   bounded job history and subprocess headless execution. Design one consistent
   protocol for queued/running/completed/failed/unknown jobs, retrieval after
   client timeout, pagination, retention, cleanup and restart behavior. Preserve
   existing tools and authentication, limit memory and output disclosure, and
   never retry a mutation automatically. Test lost connections and duplicate
   requests. Background workers must not touch FreeCAD documents or GUI objects
   off the GUI thread. Investigate process isolation as a separate opt-in path;
   file coordination and replacement of an open document need explicit safety.
5. **M: stronger parametric and visual verification.** The
   [borisyich fork](https://github.com/borisyich/freecad-addon-robust-mcp-server/commit/f2f54b9066ed19debdb21cdcabcedcb1d2216658)
   adds parametric validation and image workflows; [pepijndevos](https://github.com/pepijndevos/freecad-addon-robust-mcp-server/commit/43c57de9c7256606fedd6a7b73c204533d09dcad)
   tests that parameter changes affect geometry and identifies unused variables.
   Existing validation checks shape validity and recompute state; it does not by
   itself prove design intent or a useful parameter dependency. Prototype an
   opt-in variant test on a disposable copy, with dimensions, volume, bounds,
   feature-tree health and restored state; pair it with explicit multi-view
   screenshots or support-normal views. Benchmark a measured mechanical part,
   and distinguish visual similarity from verified dimensions and fit. Avoid
   destructive parameter sweeps in the user's live document.
6. **M: evaluate additional CAM analysis.** MCP+ documents path metrics,
   G-code diffs, link-move gouge checking, coverage and geometry finders in its
   [CAM tools](https://github.com/Connor9220/freecad-mcp-plus#cam-review-and-testing-11-tools).
   Our `cam_inspect_path`, `cam_check_job`, and `cam_simulate` already offer
   path summaries, job checks and approximate 3-axis voxel gouge/material-left
   analysis. Compare actual coverage and limitations before adding anything:
   prioritize rapid/link clearance statistics, face selection and repeatable
   before/after G-code comparisons if they add value. Validate with known-good
   and known-bad paths across supported CAM APIs. No coarse check establishes
   machine safety, holder clearance, or absence of collisions.
7. **M: compare focused tool profiles and workflow guidance.** Alongside
   PR #112's 55-tool profile, evaluate [williamduong's print3d profile](https://github.com/williamduong/freecad-robust-mcp/commit/0bacb341d56957883cf9dba5960ada75716752ba)
   and its printability and motion review guidance. Use the already planned
   task-completion benchmark with both local and hosted models, schema size,
   call counts, errors and compatibility as measures. Retain the existing
   catalog and treat hard requirements for design briefs or machine-specific
   file paths as optional guidance, not global gates.
8. **S-M evaluation, L implementation: GUI interaction and crash diagnostics.** MCP+'s
   [GuiDriver](https://github.com/Connor9220/freecad-mcp-plus/blob/main/freecad/MCPPlus/guidriver/README.md)
   operates task panels, commands and allowlisted modal responses, and documents
   dead Qt wrapper risks and CAM panel cleanup. Evaluate a small internal test
   harness early for Addon Manager and task-panel regressions; a public MCP GUI
   surface is a separate, later decision. GUI state, widget lifetime, unexpected
   dialogs, data loss, platform differences and destructive commands make it a
   high-maintenance control surface. Its XTest mouse helpers are Linux/X11-specific;
   the Qt-based driver is documented as cross-platform but has not been verified
   here. Separately, consider blwfish's
   last-operation crash marker with opt-in, bounded and redacted metadata;
   do not copy its automatic recovery-file deletion behavior.
9. **M-L: multiple FreeCAD instances and packaging convenience.**
   [blwfish](https://github.com/blwfish/freecad-mcp) describes per-instance
   discovery for GUI and headless workers. Evaluate explicit instance selection
   and authenticated, stale-safe discovery for testing multiple FreeCAD versions;
   current fixed-port pairing must not accidentally connect to the wrong instance.
   [CREATeNG](https://github.com/CREATeNG/freecad-mcp-bridge) also offers a
   Claude Desktop extension; assess a supported optional bundle without replacing
   the separate authenticated bridge and published server.

#### Fork and related-project disposition

- [MCP+](https://github.com/Connor9220/freecad-mcp-plus) diverged from upstream
  `bde407c`; its main feature commit is
  [`2af0749`](https://github.com/Connor9220/freecad-mcp-plus/commit/2af07490df).
  It adds CAM review, GUI driving, job paging and status. Its own documentation
  credits neka-nat and CREATeNG. It also carries older installation, Qt,
  screenshot and PartDesign fixes; compare behavior with current `main` rather
  than assuming its older fixes remain missing. Its token security choices are
  not a reason to weaken this project's pairing and loopback controls.
- [pepijndevos](https://github.com/pepijndevos/freecad-addon-robust-mcp-server)
  extends the closed PR #112 design with solver diagnostics, console capture,
  feature views, variable-dependency checks and progressive guides; see the
  existing PR #112 backlog and items 2, 5 and 7 above.
- [borisyich](https://github.com/borisyich/freecad-addon-robust-mcp-server)
  has sketch attachment, hole, inspection, screenshot and validation changes.
  External-geometry and symmetric-property problems overlap PRs #101 and #100;
  separately reproduce hole and attachment edge cases before proposing fixes.
- [rich-weight](https://github.com/rich-weight/freecad-robust-mcp) and
  [Andrea-Bruno](https://github.com/Andrea-Bruno/freecad-addon-robust-mcp-server)
  pursued compatibility, screenshot, pocket and installation fixes. The current
  plan already records their successors in PRs #100, #101, #123, #160 and
  #164; verify any remaining edge cases rather than duplicate completed work.
- [LordBoos](https://github.com/LordBoos/freecad-addon-robust-mcp-server)
  includes Windows startup, source-build and compatibility work. PR #165 and
  subsequent packaging work overlap; separately verify source archives without
  `.git` and the clean Windows user workflow. [heluca](https://github.com/heluca/freecad-addon-robust-mcp-server)
  migrated to a different FastMCP package and adjusted imports; the current
  server's MCP SDK migration and workbench import fixes already address related
  problems, so no package replacement is proposed.
- [thopman](https://github.com/thopman/freecad-addon-robust-mcp-server) has the
  DoF lead above and an external-geometry fix superseded by PR #101.
  [hedestructor](https://github.com/hedestructor/freecad-addon-robust-mcp-server)
  adds an application-specific CAD workflow, useful as a possible evaluation
  example rather than a general-purpose feature.
- Of the original comparison projects, [neka-nat](https://github.com/neka-nat/freecad-mcp)
  now documents long jobs, isolated headless execution and FEM. Consider FEM
  only after a concrete user workflow and compatibility review. The current
  [jango](https://github.com/jango-blockchained/mcp-freecad),
  [contextform](https://github.com/contextform/freecad-mcp),
  [ATOI-Ming](https://github.com/ATOI-Ming/FreeCAD-MCP), and
  [bonninr](https://github.com/bonninr/freecad_mcp) material did not establish
  a new higher-priority capability beyond the items above. The older comparison
  contains historical claims and should not be used as a current feature matrix.
- [seansackowitz](https://github.com/seansackowitz/mcp-freecad) makes screenshots
  explicit and provides compact typed operations. This project's screenshots
  are already explicit; use its approach as a benchmark input, not evidence that
  a large catalog inherently costs a particular number of tokens in all clients.

Create separately scoped issues only after confirming the behavior and value of
each candidate. Record source revisions, contributor credit, compatibility,
security tradeoffs and acceptance tests in each implementation proposal.

## Codebase map

### Product boundaries

The repository contains two separately versioned products plus shared release and
documentation infrastructure.

| Product or area           | Responsibility                                                                                               | Current shape                                                      | Release unit                                        |
| ------------------------- | ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | --------------------------------------------------- |
| Python MCP server         | Presents tools, resources, and prompts to MCP clients; delegates FreeCAD work to a bridge                    | `freecad_mcp` package, CLI `freecad-mcp`, stdio or Streamable HTTP | PyPI package, Docker image, GitHub release          |
| FreeCAD Robust MCP Bridge | Runs inside FreeCAD, serializes work onto the GUI thread, and exposes XML-RPC and newline-delimited JSON-RPC | Namespaced FreeCAD addon under `freecad/RobustMCPBridge`           | FreeCAD Addon Manager repository and GitHub archive |
| Bridge adapters           | Let the MCP server use XML-RPC, socket JSON-RPC, or direct embedded imports                                  | Common `FreecadBridge` abstraction with three implementations      | Included in the Python package                      |
| MCP surface               | CAD operations grouped by domain                                                                             | 152 tools, 13 resources, and 12 prompts                            | Included in the Python package                      |
| Documentation             | Installation, connection modes, API references, development, and release procedures                          | MkDocs Material with versioning through mike                       | GitHub Pages                                        |
| Engineering automation    | Development commands, tests, security scans, packaging, docs, and releases                                   | `just`, `uv`, pre-commit, GitHub Actions, Dependabot               | Repository infrastructure                           |

### Runtime flow

```text
MCP client
    |
    | stdio (recommended) or Streamable HTTP
    v
Python MCP server
    |
    | XML-RPC :9875 or JSON-RPC socket :9876
    v
FreeCAD workbench bridge
    |
    | queued execution on the FreeCAD GUI thread
    v
FreeCAD document, GUI, filesystem, import/export, and Python runtime
```

Embedded mode bypasses the workbench bridge and imports FreeCAD directly into
the MCP server process. It is a separate compatibility problem, not merely
another transport. On macOS it is unsafe because FreeCAD's bundled Python
runtime cannot be mixed with an ordinary interpreter, even when both report the
same minor version.

### Source organization

| Area                  | Notable modules                                            | Notes                                                                                                                                           |
| --------------------- | ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Server startup        | `freecad_mcp.server`, `freecad_mcp.config`                 | Creates the MCP server, selects the FreeCAD bridge, and starts stdio or HTTP                                                                    |
| Bridge contract       | `freecad_mcp.bridge.base`                                  | Shared asynchronous CAD and execution interface                                                                                                 |
| External adapters     | `freecad_mcp.bridge.xmlrpc`, `freecad_mcp.bridge.socket`   | Client implementations for the in-FreeCAD workbench                                                                                             |
| Embedded adapter      | `freecad_mcp.bridge.embedded`                              | Linux-only direct import; version and ABI sensitive                                                                                             |
| Tool domains          | `freecad_mcp.tools` package                                | Documents, objects, Part, Part Design, Sketcher, Draft, Spreadsheet, view, import/export, macros, execution, validation, and supporting domains |
| Resources and prompts | `freecad_mcp.resources`, `freecad_mcp.prompts`             | Read-oriented context and reusable workflows                                                                                                    |
| Workbench lifecycle   | `RobustMCPBridge.init_gui`, command and preference modules | Registration, controls, status UI, and settings                                                                                                 |
| Workbench bridge      | `RobustMCPBridge.freecad_mcp_bridge.server`                | TCP/XML-RPC listeners, execution queue, arbitrary Python execution, and shutdown                                                                |
| Tests                 | Unit, integration, and `just` command tests                | Strong unit breadth; real bridge coverage is intentionally excluded from unit coverage                                                          |

The project is not small: the production Python under `src/` and `freecad/` is
approximately 20,900 lines, tests approximately 17,500 lines, and documentation
approximately 7,200 lines. This supports a staged release rather than a rewrite.

## Current release state

### What is already public

- GitHub marks Robust MCP Server `0.6.2` as the latest server release.
- GitHub also contains a Robust MCP Bridge Workbench `0.6.2` release.
- PyPI contains `freecad-robust-mcp` `0.6.1`, uploaded on 2026-01-13 with
  Trusted Publishing and Sigstore-backed provenance.
- PyPI does not contain `0.6.2`, so GitHub and PyPI are already on different
  public versions.
- Current `main` is materially ahead of the `0.6.2` tag, including the MCP 2.x
  migration, dependency/security refresh, tool additions, packaging layout
  changes, installer changes, and crash fixes. These are release-worthy changes,
  not merely documentation cleanup.

### Distribution gaps

- PyPI provenance for `0.6.1` is bound to the old
  `spkane/freecad-robust-mcp-and-more` repository and workflow identity. Trusted
  Publisher settings must be changed before the renamed repository can publish.
- Project URLs in Python metadata, documentation variables, installation pages,
  issue links, Docker OCI labels, workbench release text, and contributor docs
  still reference the old repository.
- The workbench is not present under its current name or repository URL in the
  current FreeCAD Addon Index. Instructions that say users can already search
  for it in Addon Manager are therefore premature.
- There is no MCP Registry `server.json`, and the PyPI README lacks the required
  `mcp-name` ownership marker.

## Verification snapshot

These checks were run against the audited working tree. They are evidence for
planning, not a release certificate.

| Check                       | Result                                                             | Interpretation                                                                                                         |
| --------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| Unit tests                  | 428 passed                                                         | Strong baseline for server logic                                                                                       |
| Unit coverage               | 84.01%, threshold 80%                                              | Passes the configured gate; bridge adapters are excluded                                                               |
| `just` command syntax tests | 190 passed                                                         | Command recipes parse correctly                                                                                        |
| Ruff                        | Passed with Ruff 0.17.2                                            | New compatibility rules are either fixed or narrowly documented                                                        |
| MyPy                        | Passed with MyPy 2.4.0                                             | Does not type-check the FreeCAD workbench                                                                              |
| MkDocs strict build         | Passed                                                             | Current documentation builds, even though many links are stale                                                         |
| Actionlint                  | Passed with Actionlint 1.7.12                                      | Updated workflow syntax and action references are valid                                                                |
| Bandit                      | Passed for server and workbench when invoked directly              | Configuration skips the exact arbitrary-execution and XML-RPC rules central to this product                            |
| Lockfile check              | Passed                                                             | The checked-in lock is internally consistent                                                                           |
| Python package build        | Passed                                                             | Produced a development wheel and source archive                                                                        |
| Package metadata check      | Twine 7 is now locked                                              | The MCP 2.3 wheel and sdist use a verifier that accepts Metadata 2.5                                                   |
| CLI version                 | Corrected in MCP 2.x migration                                     | CLI and server metadata now query the `freecad-robust-mcp` distribution                                                |
| Safety scan                 | Passed: 180 dependencies, zero findings                            | Safety 3.8.1 runs through isolated `uvx` to avoid its Authlib selecting MCP's incompatible `httpx2`                    |
| Dependency inventory        | Current; `uv pip list --outdated` is empty                         | MCP 2.3.0 and the current stable Python dependency set are locked under Python 3.11                                    |
| Container image scan        | Passed with Trivy 0.76.1                                           | Rebuilt Alpine 3.24.3 image has zero critical, high, medium, or low findings; PyJWT is 2.15.1                          |
| Real FreeCAD integration    | Local Qt6 GUI and headless passed                                  | Three-lane GUI matrix added; first remote Qt5, stable Qt6 and weekly-canary run remains pending                        |

The local `uv` environment and the rebuilt container now use Python 3.11.17,
matching the pinned development toolchain and FreeCAD's Python 3.11 ABI boundary.

The installed local FreeCAD is a 2026-03-04 weekly arm64 build with bundled
`libpython3.11.dylib`. Its main executable has hardened-runtime signing metadata,
but the local `spctl` assessment returned an internal Code Signing subsystem
error. That weekly build is not suitable evidence for a stable release gate.

## Security assessment

### Security model to document

This server is a privileged local automation component. Its arbitrary Python
tool is not safely sandboxed merely because calls pass through MCP or a queue.
An authorized caller can read and write data available to the user's FreeCAD
process, change or delete models, access the filesystem through Python, and make
network requests if the runtime allows them.

The release must state this directly:

- The default trust boundary is one local user and one explicitly paired MCP
  client.
- The FreeCAD bridge is not a general network service.
- Arbitrary Python execution is a high-risk capability and should be disabled by
  default or placed in an explicit `unsafe-code` capability profile.
- “Sandbox” may only describe deterministic, enforced controls. Configuration
  flags that are not enforced must not be presented as security controls.
- Remote MCP access is a separately deployed mode that requires real
  authentication, encrypted transport, request limits, and operational logging.

### Findings

#### RESOLVED CRITICAL-1: Unauthenticated code execution bridge

PR #155 requires challenge-response authentication for the XML-RPC and socket
bridge listeners, restricts them to loopback, bounds request and result handling,
and warns users that authorized clients can execute Python. Pairing is per user;
malicious software running as that same user may read or use the credential or
modify the workbench. MCP HTTP requires a bearer API key. PR #156 exercises real
headless FreeCAD pairing, rejection, and MCP transports on Linux, macOS, and
Windows; GUI compatibility is covered separately, not by that Windows auth test.
Remote deployments still require a separately secured HTTPS transport.

#### RESOLVED CRITICAL-2: MCP HTTP exposed the tool set on all interfaces

**Category:** Spoofing, tampering, elevation of privilege  
**Previous reachability:** Network-adjacent or remote, depending on host
firewall and routing

**Resolution:** PR #122 changed the default HTTP bind to `127.0.0.1`, added
explicit Host and Origin allowlists through the MCP SDK transport-security
settings, and added protocol regressions.

**Exploit:** A reachable client invokes tools that ultimately execute in FreeCAD,
including arbitrary Python. DNS rebinding is also relevant when Origin is not
validated.  
**Residual requirement:** Do not treat loopback as authentication. For remote
use, put the server behind HTTPS and implement MCP-compliant OAuth with
audience-bound tokens, least-privilege scopes, rate and concurrency limits, and
an allowlist of origins. Keep stdio as the recommended installation path.

#### HIGH-3: Security configuration is declarative but unenforced

**Category:** Elevation of privilege and security-boundary confusion  
**Reachability:** Any authorized MCP caller or paired bridge client

**Evidence:** `enable_sandbox`, `allow_file_access`, and
`allow_network_access` are declared at `src/freecad_mcp/config.py:100-103`; only a
configuration unit test references them. The execution path does not enforce
them.  
**Exploit:** An operator believes network access is disabled and sandboxing is
active, while submitted Python still receives normal builtins and process
permissions.  
**Remediation:** Remove the flags for `0.7.0` or implement hard enforcement. Do
not promise an in-process Python sandbox. A genuine arbitrary-code sandbox needs
OS-level process isolation, a constrained filesystem, resource limits, and a
network policy. Use explicit capability profiles for application-level controls.

#### HIGH-4: Supported FreeCAD floor includes known-vulnerable releases

**Category:** Tampering and code execution through malicious files  
**Reachability:** A user or MCP workflow opening an untrusted FCStd file  
**Evidence:** `package.xml` declares FreeCAD `1.0.2` as the compatibility minimum. FreeCAD 1.1.4
fixes file-writing vulnerabilities affecting all earlier versions when opening
malicious FCStd files. See the [upstream release notes](https://github.com/FreeCAD/FreeCAD/releases/tag/1.1.4).
**Exploit:** A prompt or external workflow induces the server to open an
attacker-controlled FreeCAD file on a vulnerable FreeCAD version.  
**Remediation:** Make FreeCAD 1.1.4 the security-supported baseline for the next
public release, or document older versions as unsupported and block opening
untrusted files. Test and declare the actual compatibility interval in both
manifest and docs.

#### MEDIUM-5: Timeouts cannot cancel Python already running in FreeCAD

**Category:** Denial of service and integrity  
**Reachability:** Any caller able to invoke execution tools  
**Evidence:** Configured and per-call deadlines now reach every bridge. Socket
requests whose deadlines expire before the write are not sent, but Python already
written to FreeCAD executes synchronously and cannot be interrupted safely.

**Exploit:** A request times out from the client's perspective but later modifies
the model, or an infinite/long computation blocks the GUI after the caller has
already retried.

**Remediation:** Continue to document timeout as a client wait limit for work
already sent. Reject conflicting new work while a timed-out action may still be
active, add request state and cancellation where FreeCAD operations permit it,
and move arbitrary code that needs enforceable limits to an isolated process.

#### MEDIUM-6: Socket and XML-RPC request handling is weakly bounded

**Category:** Denial of service and information disclosure  
**Reachability:** Any process able to reach bridge ports  
**Evidence:** Socket handling repeatedly calls unbounded `readline` at
`server.py:857-879`; XML-RPC uses the standard server with introspection enabled.
There is no application request-size limit, per-client quota, or concurrency
limit.  
**Exploit:** A client holds connections open, sends oversized lines or XML
payloads, or queues expensive requests until FreeCAD becomes unresponsive.  
**Remediation:** Enforce strict byte, parse-depth, timeout, connection, and queue
limits. Disable XML-RPC introspection in production. Return a clear busy response
when the queue is full.

#### MEDIUM-7: Internal tracebacks are returned to callers

**Category:** Information disclosure  
**Reachability:** Any caller that can provoke an exception  
**Evidence:** The bridge returns `traceback.format_exc()` at
`server.py:797-807`, and many MCP tools forward `error_traceback` in results or
exceptions.  
**Exploit:** Errors disclose paths, module names, document names, or environment
details that help an attacker or leak user information into model context.  
**Remediation:** Log a correlation ID and full traceback locally; return a stable,
actionable error category and safe message over MCP. MCP SDK 2.x provides
`ToolError` for messages intended for the model and hides unexpected exception
details by default.

#### MEDIUM-8: Audit trail is insufficient for a privileged bridge

**Category:** Repudiation  
**Reachability:** All bridge clients  
**Evidence:** XML-RPC request logging is deliberately suppressed and bridge
requests lack a complete operational audit record with client identity,
operation digest, result status, and tamper resistance.

**Exploit:** After an unexpected model or file change, the operator cannot tell
which client invoked which operation.  
**Remediation:** Add structured local logs with request ID, paired client ID,
tool/method, risk class, duration, result class, and affected document. Never log
tokens, full arbitrary code, private model data, or file contents by default.

### Positive controls already present

- MCP uses stdio by default, which is the safest normal transport for a local
  client-launched server.
- The workbench binds to `localhost` by default rather than intentionally using a
  public interface.
- FreeCAD GUI work is serialized through a queue, reducing thread-affinity
  crashes.
- The Docker runtime uses a non-root user and removes packaging tools from the
  runtime layer.
- Tool inputs and outputs are typed, and all locally inspected tools advertise an
  output schema.
- Secrets scanning, CodeQL, dependency automation, linting, and security tooling
  are already represented in project automation.

These controls reduce risk; authorized bridge clients still have FreeCAD user
privileges, and same-user malicious software is outside the pairing boundary.

## Modern MCP plan

### Complete the MCP 2.3 boundary

The runtime now uses MCP Python SDK 2.3.0 and `MCPServer`, with the dependency
range aligned across project and MyPy environments. The server publishes its
name, human title, description, and actual installed package version. Bounded
protocol regressions now perform `initialize`, `tools/list`, and the first
`tools/call` over both stdio and Streamable HTTP; this directly covers the hang
reported against MCP 1.29.1. All unit tests and the headless FreeCAD 26.3
integration suite pass on Python 3.11.

Before `0.7.0`:

- Add a clean-environment installation test that resolves from `pyproject.toml`
  without the project lockfile. This is what PyPI users experience.
- Run the GUI integration suite and representative calls from the supported
  desktop MCP clients.
- Add server instructions, website URL, and icon metadata once the canonical
  release URLs and final icon asset are settled.
- Replace raw handler exceptions with safe `ToolError` or `ResourceError`
  messages where the caller can act; let unexpected exceptions stay local.
- Verify structured outputs after v2's content-block behavior changes.
- Exercise 2026-07-28 and earlier negotiated protocol revisions in CI.
- Do not adopt the Tasks extension yet solely for novelty. The current Python SDK
  2.0 release notes list it as a known gap. Reevaluate it when both spec and SDK
  support are stable and a real long-running CAD workflow benefits.

### Redesign the tool catalog for model usability

The current catalog contains 152 tools and serializes to approximately 170 KB,
with nearly 88 KB of descriptions. Broad CAD coverage is valuable, but presenting
all of it to every client increases discovery cost and makes similar tools harder
for a model to select reliably.

Introduce explicit profiles without deleting expert functionality:

| Profile       | Intended content                                                                           | Default                                  |
| ------------- | ------------------------------------------------------------------------------------------ | ---------------------------------------- |
| `core-read`   | Version, document/list/get, selection, view/status, and other nonmutating inspection tools | Yes for first connection                 |
| `modeling`    | Common document, sketch, Part, Part Design, transform, and export workflows                | Yes for normal local use                 |
| `domain-*`    | Draft, Spreadsheet, advanced Part, advanced Sketcher, and other specialist groups          | Opt-in                                   |
| `unsafe-code` | Arbitrary Python and macro creation/execution                                              | No; explicit enable plus visible warning |
| `all`         | Full compatibility catalog for expert users and regression testing                         | No                                       |

For every tool:

- Add a clear display title.
- Add correct `readOnlyHint`, `destructiveHint`, `idempotentHint`, and
  `openWorldHint` annotations. Treat annotations as UX hints, never enforcement.
- State when to use and when not to use the tool, important preconditions, units,
  coordinate systems, document effects, and whether recompute is automatic.
- Keep decision-ready structured output and avoid embedding raw tracebacks.
- Prefer one workflow-level tool over multiple low-level tools only when the
  workflow is stable and failure semantics are clear. Do not create a one-to-one
  wrapper for every FreeCAD API function.
- Move large, read-only reference material to resources when clients benefit from
  fetching it on demand.

### Add task-completion evaluations

Protocol and unit tests prove plumbing, not whether an LLM can successfully build
a model. Add a versioned evaluation set of at least ten realistic requests. Each
should require multiple tool calls and assert observable FreeCAD state or an
exported artifact.

Required cases:

- Create, constrain, pad, inspect, and export a simple part.
- Recover from a missing document or invalid object name.
- Select the correct tool among similar Part and Part Design operations.
- Use a specialist profile only after recognizing the capability is absent.
- Detect and recover from a recompute failure.
- Reject or request confirmation for destructive deletion.
- Demonstrate that `unsafe-code` is unavailable in the default profile.
- Exercise pagination or bounded listing if large object catalogs are introduced.
- Complete an operation over both XML-RPC and socket bridges.
- Confirm safe errors contain an action and no local traceback.

Run the official MCP Inspector for registration, schemas, notifications, errors,
and manual smoke tests. Add the MCP conformance harness for the protocol revisions
the server claims to support.

### Publish to the MCP Registry

After `0.7.0-rc.1` is available on PyPI:

1. Reserve a stable reverse-DNS identity, recommended
   `io.github.spkane/freecad-robust-mcp`.
2. Add the exact `mcp-name` marker to the package README.
3. Generate and validate `server.json` with the official publisher.
4. Declare the PyPI package, stdio transport, command, supported environment
   variables, repository, license, and version.
5. Publish from a protected GitHub Actions environment after PyPI publication and
   clean-install verification.
6. Add a CI check that `server.json`, package version, PyPI identifier, README
   ownership marker, and server runtime identity stay synchronized.

## Dependency and runtime update plan

Do not update everything in one change. The outdated inventory includes many
development and transitive packages, with several unrelated major versions.
Batch by risk and run the full relevant verification after each batch.

### Batch A: Emergency runtime compatibility

- Keep MCP on the migrated `>=2.3.0,<3` line and refresh the lockfile under
  Python 3.11.
- Verify clean PyPI-style resolution on Python 3.11, 3.12, and 3.13.
- Preserve bounded stdio and Streamable HTTP first-call regressions.
- Run GUI integration, build, and Inspector smoke tests; unit and headless
  integration checks already pass.

### Batch B: Packaging and security tooling

- Upgrade Twine from 6.2 to a version that accepts Metadata 2.5, currently 7.x,
  and update related `build`, `packaging`, and `readme-renderer` packages as one
  packaging batch.
- Upgrade Safety, Bandit, Ruff, pre-commit, and patch/minor security tooling.
- Repair Bandit's scope to include both `src` and `freecad`; remove the obsolete
  `macros` path.
- Reconsider blanket skips for `exec` and XML-RPC. If they remain intentional,
  use narrowly scoped suppressions with written threat-model references rather
  than global exclusions.
- Make the vulnerability scan noninteractive, time bounded, and reliable in CI.
  Keep a second independent advisory source such as OSV or `pip-audit` so one
  vendor outage does not erase the gate.

### Batch C: Development and documentation updates

- Upgrade patch and minor releases first.
- Isolate majors such as MyPy 2, Griffe 2, MkDocs-related plugins, Rich 15,
  Pygments 2.21, and PySide 6.11 into separate or semantically grouped changes.
- Avoid adding PySide from PyPI to the production workbench path; FreeCAD addons
  must use the Qt wrappers supplied by FreeCAD.
- Pin GitHub Actions to immutable commit SHAs while allowing Dependabot to update
  the references.
- Bring the docs workflow's setup-uv action onto the same reviewed release as the
  other workflows.

### Batch D: MCP SDK 2.3 certification

- Treat merged PRs #122 and #147 as the certified SDK/dependency baseline; keep
  subsequent compatibility fixes focused and reviewable.
- Validate clean unlocked installation from the built wheel, then run every
  server, schema, transport-security, Inspector, conformance, and integration
  test.
- Follow with an explicit catalog/annotation change rather than mixing 152 tool
  behavior edits into the SDK migration commit.

### Python and FreeCAD compatibility policy

The Python minor-version ABI requirement belongs specifically to embedded mode.
The external XML-RPC/socket server is a normal Python process and can support more
than the Python bundled inside FreeCAD.

Adopt this policy:

- FreeCAD 1.1.4 currently ships Python 3.11 builds and is the supported stable
  FreeCAD baseline.
- The external MCP server supports Python 3.11 through 3.13 after the matrix
  passes. Add an upper bound before an untested future Python release if required.
- Embedded mode is Linux-only, off by default, and supported only when the Python
  minor version exactly matches that FreeCAD build.
- Add a `.python-version` or equivalent `uv` configuration for the development
  baseline and pass `--python 3.11` explicitly in release workflows.
- Test the installed wheel on every claimed Python version; build artifacts once
  and reuse the same files for all publication jobs.

## Packaging, licensing, and product identity

### Versioning

- Fix CLI version lookup to use distribution `freecad-robust-mcp`.
- Feed the same resolved version into MCP server identity, wheel/sdist, Docker
  labels and tags, `server.json`, GitHub release text, and documentation.
- Keep the workbench independently versioned, but generate or validate its Python
  `__version__`, `package.xml`, archive names, and release notes from one value.
- Add a release consistency test before tag creation and again in CI.
- Do not reuse or move published tags. Use `0.7.0` for the MCP 2.3 release.

### License repair

- **Completed in PR #161:** The workbench archives include `LICENSE-CODE`
  (Apache 2.0), `LICENSE-MIT`, `LICENSE-ICON`, and `NOTICE`; the manifest
  references the applicable files. Existing MIT grants and file notices remain
  in effect. Python package metadata identifies Apache-2.0 AND MIT and includes
  the code licenses and notice.
- Workbench icons are licensed `CC-BY-SA-4.0`, allowing commercial use with
  attribution and share-alike terms; preserve notices in distribution archives.
- Verify license metadata, files, and attribution in the exact tagged wheel,
  sdist, and workbench archives before publication.

### Documentation and names

- Replace every stale repository URL and clone directory.
- Make “server,” “workbench bridge,” “MCP transport,” and “FreeCAD bridge
  transport” distinct terms. XML-RPC and socket are internal bridge transports,
  not MCP transports.
- Correct claims that the workbench is available in Addon Manager until it is
  accepted into the index.
- Add a compatibility table for FreeCAD version, bundled Python, operating
  system, connection mode, MCP SDK line, and supported MCP protocol revisions.
- Add `SECURITY.md` with a private reporting path, supported versions, expected
  response time, and the privileged-code-execution warning.
- Add a release support policy and a concise migration guide from `0.6.x` to
  `0.7.x`.

## FreeCAD Addon Manager release

Track submission and review in [#169](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/169). The [Index publishing guide](https://freecad.github.io/Addon-Academy/Guides/Publishing/Indexed), [quality requirements](https://freecad.github.io/Addon-Academy/Topics/Addon-Index/Index/Qualities.html), [manifest specification](https://freecad.github.io/Addon-Academy/Topics/Structuring/Manifest/), and [licensing guidance](https://freecad.github.io/Addon-Academy/Topics/Licensing/) are the review baseline.

The repository uses the recommended namespaced layout, the manifest declares
Apache-2.0 and retained MIT terms for code and CC-BY-SA-4.0 for icons, and
credential pairing is required before the local bridge opens its listeners.
GUI and headless auto-start default to off and are separate user preferences.
Repository age and active maintenance satisfy the governance age requirement;
real community testing and Index team approval remain necessary.

Before requesting inclusion:

1. **Release gate:** finish the pending stable release and validate that its
   tagged workbench and MCP server work together. Obtain independent user
   testing and document the evidence; passing CI alone is not community feedback.
2. **Manifest and updates:** validate the source manifest and the generated
   archive against the Addon Manager, including top-level and workbench version
   and date, icon, `classname`, subdirectory, license texts, and URLs. The
   `main` repository URL currently matches the source branch. Use a separate
   `released` branch for Index distribution, update its manifest repository
   branch to `released` and its raw README URL to `released/README.md`, and
   merge only reviewed releases from `main`. Increment the manifest version and
   date for each published branch update; retain immutable tags for provenance.
3. **UI and startup quality:** retain a visible bridge status indicator whenever
   the bridge is listening, including when another workbench is active; confirm
   this security rationale and the shared status-bar placement with the FreeCAD
   team. Auto-start defaults to off; confirm whether the explicit persisted opt-in
   meets the startup requirement. The normal interactive workbench uses
   namespaced imports and does not run the standalone startup scripts.
4. **Qt and compatibility:** an isolated wrapper-first prototype passed the
   real GUI integration matrix on FreeCAD 1.0.2/Qt5, 1.1.4/Qt6, and the weekly
   Qt6 canary ([workflow run](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/runs/41138575387)).
   A separate probe verified the neutral wrapper's required Qt types and their
   active-binding identities on the same builds ([workflow run](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/runs/41137979935)).
   The wrapper-first loader uses the neutral modules when available, with a
   host-matched versioned fallback; unsupported Qt majors fail closed. Qt5 and
   Qt6 integration and fallback tests cover this behavior without raising the
   1.0.2 minimum. FreeCAD older than 1.0.2 was not verified; recommend 1.1.4
   or later for security fixes.
5. **Privacy and security:** review the user-facing data and network description,
   private reporting instructions, same-user credential limitation, and whether
   the privileged local bridge is acceptable under Index policy. Record how
   material changes to data use will be communicated and consent obtained.
6. **Dependencies and licensing:** audit the complete installed workbench for
   third-party code and source notices. The separate MCP server's Python
   environment is not an Addon Manager Python dependency; do not vendor it
   or bypass the [allow-list](https://freecad.github.io/Addon-Academy/Topics/Dependencies/Allow-List/).
   Confirm all icon authorship and preserve historical license grants.
7. **Actual installation:** follow the [pre-listing test protocol](docs/development/addon-manager-testing.md).
   Linux GUI CI exercises FreeCAD's Addon Manager installer and addon operations
   across install, update, disable, enable, uninstall, reinstall, restarts, and
   pairing in a disposable profile. Native macOS and Windows jobs passed the
   same flow with FreeCAD 1.1.4 and isolated profiles. Test the actual Addon
   Manager graphical controls before submission and the public Index after
   acceptance. Archive tests do not establish those remaining behaviors.
8. **Submission:** use the `Addon - Addition` issue on FreeCAD/Addons only
   after the preceding work is reviewable, and provide compatibility, security,
   license, and independent testing evidence. Follow reviewer requests and
   publish the final reviewed version before it is indexed.

Keep release archives as reproducible fallback artifacts and test their exact
directory layout in a temporary FreeCAD user home.

## macOS signing and notarization

### Current products

No project-level Apple notarization is required for the current distribution
formats:

- The PyPI wheel is pure Python.
- The workbench archive contains Python, XML, SVG, and other addon resources
  loaded by the already signed FreeCAD application.
- The Docker image runs in a Linux virtual machine.

Notarizing a ZIP of source files would not give meaningful Gatekeeper protection
to the code FreeCAD imports. For the current products, prioritize cryptographic
checksums, GitHub artifact attestations, Sigstore provenance, SBOMs, immutable
release tags, and a documented verification procedure.

### If a native macOS deliverable is added later

If the project ships a standalone `.app`, native launcher/helper, `.pkg`, or
`.dmg`, add a separate macOS release pipeline:

1. Build universal or separate arm64/x86_64 artifacts from a clean tagged commit.
2. Sign every Mach-O component and the outer bundle with a Developer ID
   certificate and hardened runtime, using explicit entitlements.
3. Verify nested signatures with `codesign --verify --deep --strict` and assess
   with `spctl` before submission.
4. Package as a supported notarization container, submit with `notarytool`, wait
   for acceptance, and retain the notarization log.
5. Staple the ticket where the container supports stapling, then reassess the
   final distributed artifact offline.
6. Store signing credentials in a protected GitHub environment, use short-lived
   keychain access, and never expose certificates or passwords to pull-request
   jobs.

Do not bundle or modify the FreeCAD application unless its upstream licensing,
signature, update process, and notarization implications have been reviewed
separately.

## CI/CD and release engineering

### Required workflow shape

```text
tag candidate
    -> validate version, changelog, metadata, licenses, and clean tree
    -> run lint, types, unit, security, docs, and protocol conformance
    -> run stable FreeCAD GUI/headless integration matrix
    -> build wheel, sdist, workbench archives, and container once
    -> inspect and test the exact artifacts
    -> generate SBOM, provenance, attestations, and checksums
    -> protected release approval
    -> publish TestPyPI/prerelease candidate and smoke-test clean install
    -> publish PyPI, Docker, GitHub release, docs, and MCP Registry metadata
    -> verify every public channel and record immutable artifact digests
```

### Workflow fixes

- PR #167 stages a container candidate, validates its native-platform digest
  against real FreeCAD, and promotes it before Python and GitHub publication.
  RC4 passed the tagged workflow; exercise the other image architecture.
- Use one build output per artifact type and download it in later jobs. Do not
  rebuild after approval.
- PR #167 expanded wheel installation checks to Python 3.11–3.13 on Linux,
  macOS, and Windows. The RC4 candidate installation matrix passed; retain it for stable release.
- Keep the required GUI compatibility lanes green against FreeCAD 1.0.2
  (Qt5/PySide2) and the dynamically resolved latest stable FreeCAD release
  (Qt6/PySide6). Keep the dynamically resolved latest weekly build as a
  non-blocking early-warning lane, not as release evidence. Extend the same
  stable-version coverage to headless integration before the first release.
- Update MCP initialize smoke tests from the hard-coded 2024-11-05 revision to a
  negotiation matrix. Keep an older revision only if compatibility is intentional.
- Validate workbench archives by extracting them into a temporary FreeCAD user
  directory and starting FreeCAD with an isolated profile.
- Use PyPI and TestPyPI Trusted Publishing bound to the new repository, exact
  workflow, and protected environment. Remove long-lived publication tokens where
  OIDC is available.
- Pin third-party GitHub Actions to full commit SHAs and let Dependabot maintain
  them.
- Add workflow timeouts, least-privilege job permissions, environment approvals
  for stable release, and concurrency that cannot cancel a publication halfway
  through.
- Generate SHA-256 files for every archive, sign or attest them, and attach the
  SBOM/provenance to the GitHub release.
- Make post-publication verification fail visibly if any channel has the wrong
  version, digest, command behavior, documentation URL, or server identity.
- PR #167 added a partial-release recovery runbook. Exercise its recovery steps
  without replacing immutable PyPI artifacts or moving published tags.

## Staged implementation roadmap

**Historical roadmap:** Phases 0-4 were written before the stable `0.7.0`
tags and PyPI publication. Use the current priority list to reconcile completed
release work and remaining acceptance evidence before treating any historical
phase item as outstanding.

### Phase 0: Record release policy and threat model

**Goal:** Make product boundaries and trust assumptions explicit before changing
code.

- Approve `0.7.0` as the next release because the MCP 2.3 migration is a breaking
  runtime change.
- Decide whether arbitrary Python remains a supported feature and, if so, require
  explicit enablement.
- Decide whether XML-RPC remains compatibility-only and when it can be deprecated.
- Set the supported FreeCAD, Python, OS, client, and protocol matrices.
- Add `SECURITY.md` and a private reporting route before publishing sensitive
  findings externally.

**Exit gate:** A maintainer can state exactly who is trusted, what privileges the
server grants, and which combinations are supported.

### Phase 1: Make `0.7.0` installable and internally consistent

**Goal:** Certify the merged MCP 2.3 artifacts and repair release packaging.

- Keep the tested MCP 2.3 range, lockfile, and protocol-level first-call tests.
- Preserve the corrected CLI/server version identity.
- Preserve the XML-RPC default and explicit embedded-mode selection from PR #162.
- Preserve the license and workbench archive repair from PR #161; verify the
  exact tagged artifacts before publication.
- Upgrade package verification for Metadata 2.5.
- Replace all stale repository URLs.
- Reconfigure PyPI/TestPyPI Trusted Publishers.
- Synchronize release notes for every change since `0.6.2`, including PRs #122
  and #147 plus the compatibility fixes selected above.

**Exit gate:** A clean machine can install the built wheel without the lockfile,
run `--version`, initialize over stdio, and see correct current metadata.

### Phase 2: Close the privileged transport boundary

**Goal:** Make the local architecture defensible before wider distribution.

- Preserve the per-user pairing and bridge authentication added by PR #155.
- Preserve loopback bridge binding and the loopback HTTP default.
- Preserve the default opt-in for explicit arbitrary-code tools; ordinary CAD
  tools still execute generated Python through the authorized bridge.
- Remove or enforce misleading security flags.
- Add request, connection, queue, output, and execution-state limits.
- Sanitize remote errors and add structured local audit logs.
- Add adversarial tests for unauthenticated calls, oversized payloads, slow
  clients, replayed credentials, timeout races, and traceback leakage.

**Exit gate:** No unauthenticated caller can execute code or mutate a document,
and published configuration cannot accidentally expose that capability on a LAN.

### Phase 3: Certify `0.7.0` release candidates

**Goal:** Test the exact artifacts users will receive.

- Run all static, unit, packaging, docs, secrets, dependency, and security gates.
- Run stable FreeCAD GUI and headless integration on all supported platforms.
- Test PyPI-style wheel install, Docker-to-host bridge, manual workbench archive,
  and Addon Manager developer installation.
- Publish `0.7.0rc1` to TestPyPI and a GitHub prerelease; test from clean systems.
- Resolve all critical/high security findings and all release workflow failures.

**Exit gate:** Release checklist is green using immutable candidate artifacts and
recorded digests.

### Phase 4: Publish and verify `0.7.0`

**Goal:** Restore a trustworthy public stable release.

- Publish PyPI, Docker, GitHub server/workbench releases, and versioned docs.
- Verify public installs and digests independently of the build workspace.
- Announce the privileged execution model and security-supported FreeCAD floor.
- Monitor installation and crash reports for at least one week.

**Exit gate:** Every advertised channel serves the same expected version and all
critical user paths pass.

### Phase 5: Continue post-release MCP modernization

**Goal:** Improve tool safety and discoverability after the SDK 2.3 release.

- Expand safe errors, tool annotations, and capability profiles.
- Add Inspector, conformance, and ten-plus task-completion evaluations.
- Add and validate MCP Registry metadata.
- Test older clients through protocol negotiation and maintain the `0.6.x`
  migration guide.

**Exit gate:** At least 80% of the end-to-end evaluation set completes without
manual tool selection, protocol conformance passes, and default sessions do not
expose unsafe code.

### Phase 6: Addon Index and `1.0.0` readiness

**Goal:** Make installation and long-term maintenance predictable.

- Complete FreeCAD Addon Index review and address all catalog feedback.
- Run a compatibility soak with stable FreeCAD and several major MCP clients.
- Define semantic-versioning guarantees for tool names, input/output schemas,
  profiles, saved configuration, and workbench preferences.
- Establish monthly dependency/security maintenance and a supported-version
  retirement policy.
- Cut `1.0.0` only after release-candidate evidence supports those guarantees.

**Exit gate:** Installation is discoverable, upgrades are documented, the support
contract is explicit, and no P0/P1 release findings remain.

## Release checklist

### Product and security

- [ ] Threat model and privileged execution warning are public.
- [ ] `SECURITY.md` provides private disclosure instructions.
- [x] Bridge requires pairing/authentication and loopback binding (PR #155).
- [ ] Remote HTTP is disabled by default and production configuration is secured.
- [x] Explicit arbitrary-code MCP tools are opt-in (PR #155); authorized
  bridge clients and ordinary CAD tools can still execute Python.
- [ ] Request, queue, body, output, and concurrency limits are tested.
- [ ] Full tracebacks stay in local logs.
- [ ] Supported FreeCAD floor includes required upstream security fixes.

### Compatibility and MCP

- [ ] Dependency constraints cannot resolve an incompatible MCP major.
- [ ] Server identity reports the correct version and metadata.
- [ ] Claimed protocol revisions pass conformance and negotiation tests.
- [ ] Tool annotations are complete and reviewed for accuracy.
- [ ] Default tool profile is small enough for reliable model selection.
- [ ] At least 8 of 10 representative task evaluations pass.
- [ ] MCP Inspector smoke test passes for each public transport.

### Quality

- [ ] Unit tests and configured coverage pass.
- [ ] Workbench tests and type/lint checks include the `freecad` tree.
- [ ] Stable FreeCAD GUI and headless integration pass.
- [ ] Windows, macOS, and Linux installation paths pass.
- [ ] Dependency vulnerability checks complete successfully from two sources.
- [ ] Secrets history and current-tree scans pass.
- [ ] Documentation builds strictly with link validation.

### Packaging and publication

- [ ] Wheel, sdist, workbench archives, and container are built once from the tag.
- [ ] Package metadata verification passes.
- [ ] License files and SPDX identifiers agree everywhere.
- [ ] Version and repository URLs agree everywhere.
- [ ] PyPI/TestPyPI Trusted Publishing targets the renamed repository.
- [ ] Exact artifacts pass clean installation and startup tests.
- [ ] SBOM, checksums, provenance, and attestations are attached.
- [ ] GitHub Actions are SHA-pinned and use least privilege.
- [ ] FreeCAD Addon Index status is described accurately.
- [ ] Post-publication verification passes on every channel.
- [ ] Partial-release recovery runbook has been exercised in a dry run.

## Recommended next work session

**Historical session plan from the RC4 cycle.** Use the current
[research-informed priorities](#research-informed-priorities) instead; retain
the following as evidence of checks that may still need reconciliation.

1. Complete hands-on RC4 testing with both published components, including
   installation into each intended FreeCAD profile, pairing, representative CAD
   and CAM operations, screenshots, and the status tooltip. Run the corrected
   `just testing::integration-gui-release` end to end after PR #195 and record
   results; the separate macOS GUI CAM suite passed 18 tests.
2. Investigate the FreeCAD 27.1 accessibility crash and missing MCP console-log
   output independently. Reproduce where practical and collect evidence; avoid
   attributing the crash to the bridge without confirmation.
3. Complete Addon Manager lifecycle coverage before Index submission: verify
   graphical controls. Verify public Index discovery after the listing is
   accepted.
   Use an unlisted custom repository and disposable FreeCAD profiles on macOS,
   Windows, and Linux; exercise install, startup and pairing, upgrade, disable,
   uninstall, and reinstall through the actual manager. Verify isolation,
   workbench loading, listener cleanup, metadata, and Report view. Archive
   tests do not establish Addon Manager lifecycle coverage.
4. Confirm the listening indicator and opt-in auto-start with the FreeCAD team;
   review privacy, licensing, and the `released` branch plan in #169. Obtain
   independent user testing and prepare a reviewed stable release before Index
   submission. RC4's TestPyPI and exact-artifact gates passed; still verify
   post-publication channels and rehearse partial-release recovery.
5. **Lower priority:** research whether the explicitly invoked GUI and headless
   standalone startup scripts can avoid modifying `sys.path`, using namespaced
   imports or an isolated bootstrap. These scripts support development, CI,
   and headless automation, but not the normal interactive workbench flow.
   Preserve those workflows and verify startup, pairing, shutdown, and namespace
   isolation before adopting an alternative.

## Authoritative references

- [MCP Python SDK releases and v1/v2 support policy](https://github.com/modelcontextprotocol/python-sdk/releases)
- [MCP Python SDK v1-to-v2 migration guide](https://py.sdk.modelcontextprotocol.io/migration/)
- [MCP 2026-07-28 Streamable HTTP security requirements](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
- [MCP security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [MCP tool annotations and their limits](https://blog.modelcontextprotocol.io/posts/2026-03-16-tool-annotations/)
- [MCP Registry publishing quickstart](https://modelcontextprotocol.io/registry/quickstart)
- [MCP Registry PyPI package requirements](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/package-types.mdx)
- [Published PyPI package and provenance](https://pypi.org/project/freecad-robust-mcp/)
- [Current GitHub releases](https://github.com/spkane/freecad-addon-robust-mcp-server/releases)
- [Current FreeCAD releases and security notices](https://github.com/FreeCAD/FreeCAD/releases/)
- [FreeCAD Addon Index quality requirements](https://freecad.github.io/Addon-Academy/Topics/Addon-Index/Index/Qualities)
- [FreeCAD addon compatibility guidance](https://freecad.github.io/Addon-Academy/Guides/Maintaining/Compatibility/)
- [Apple notarization guidance](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)

## Audit limits

- This was a source, configuration, packaging, and release-readiness audit, not a
  penetration test.
- Local Qt6 GUI and headless integration passed after PR #147. The GUI workflow
  now defines required FreeCAD 1.0.2/Qt5 and latest-stable/Qt6 lanes plus a
  non-blocking latest-weekly/Qt6 canary. The first remote runs of the two
  required stable lanes and the local release-artifact matrix remain release
  gates; the weekly canary is early-warning evidence only.
- External registries and release pages were checked on the audit date and may
  change later.
- Safety 3.8.1 and Trivy 0.76.1 passed on the PR #147 dependency refresh. These
  are point-in-time results and must be repeated on the exact release artifacts.
- Existing working-tree changes to `AGENTS.md` and `CLAUDE.md` were preserved and
  were not part of this audit.
