# Bridge security design

For maintainers reviewing request authentication, credential isolation,
approval tickets and failure behavior. The [permissions guide](../guide/security.md)
explains user decisions. The [tool catalog](../guide/tools.md) identifies
which tools have file targets and which require explicit registration.

The current bridge refuses to open its XML-RPC and socket listeners without an
authentication provider. It can load explicit credentials from its process
environment, a private POSIX credential file, or Windows Credential Manager.
The selected boundary uses per-user pairing and does not promise isolation
from malicious programs running under the same OS account. The bridge must fail
closed if pairing or authentication is unavailable. The local code-review path
described below covers specific MCP tools; it does not guard the legacy raw
bridge endpoint.

## Trust boundary

The bridge runs inside FreeCAD with the user's privileges. A bridge client that
can submit Python can modify documents, read and write accessible files, and use
network access available to FreeCAD. The MCP server generates Python for ordinary
CAD operations, so disabling the public `execute_python` tool alone does not
remove the bridge's ability to execute arbitrary code.

The network bridge uses an explicitly paired client, a loopback-only listener,
and request authentication before any execution or XML deserialization. A
compromised paired client remains trusted and has FreeCAD's privileges. Remote
access requires a separate authenticated and encrypted deployment, not a wider
bind address.

Protection from another malicious process running under the same OS account is
outside the selected release boundary. It cannot be satisfied solely by file
permissions or an
unrestricted per-user credential store. For example, Microsoft's
[CurrentUser DPAPI documentation](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.dpapidataprotector.scope?view=netframework-4.8.1)
states that applications using the same user credentials can access protected
data. On macOS, [keychain ACLs](https://developer.apple.com/documentation/security/access-control-lists)
can restrict keychain operations to trusted applications or require user consent,
but the identity and signing of the actual Python executable matter.
An attacker that can change the installed workbench code or its approved-client
list can bypass application-level authentication altogether. Defending against
that attacker requires an OS-enforced isolation boundary for the FreeCAD process,
workbench, and trust store; credential protection by itself is insufficient.

## Protocol requirements

- Fail closed before starting listeners if pairing or key access is unavailable.
- Authenticate every privileged request on both protocols, with a client-specific
  key and a fresh challenge or nonce bound to the method and request body.
- Reject replayed, expired, malformed, and unauthenticated requests before
  placing work in the FreeCAD execution queue.
- Validate XML-RPC authentication before XML parsing; Python's standard XML-RPC
  parser is [not safe for untrusted XML](https://docs.python.org/3.13/library/xml.html).
- Bind only literal loopback addresses. Enforce request size, connection, read
  deadline, and queue limits independently of authentication.
- Captured stdout and stderr are each limited to 1,000,000 UTF-8 bytes and
  marked when truncated. Exception messages, types, and tracebacks use the same
  output limit. Rendering an exception can still allocate memory before the
  limit is applied.
- Result values are checked against a 1,000,000-byte structural budget, a depth
  limit, and the scalar types shared by XML-RPC and JSON before serialization.
  Unsupported or oversized results return an explicit error; the submitted code
  may already have changed FreeCAD. This does not limit allocations made by the
  submitted code before its result is checked.
- Python `SystemExit`, `KeyboardInterrupt`, and `GeneratorExit` raised by
  submitted code are returned as execution failures instead of escaping the
  execution worker. This is not process isolation: native calls and deliberate
  process termination remain available to authorized Python code.
- The socket client accepts response frames up to 32 MiB, including JSON
  escaping, and closes the connection on larger frames. This client-side limit
  does not prevent code from allocating an oversized result before validation.
- Keep private keys out of repository files, command-line arguments, logs, and
  model-visible output. Revoke clients independently and document rotation.
- Do not silently connect to an older, unauthenticated bridge.
- Integration-test readiness probes must authenticate. An occupied port
  whose owner cannot be authenticated must be reported as occupied, not treated
  as a zombie to be terminated; startup and cleanup must target only the FreeCAD
  process started by that test run.

## Pairing and key isolation

The implementation must provide a simple per-user pairing flow on supported
platforms, protect credentials from other OS accounts, and preserve unattended
use with ordinary MCP harnesses. Other software running as the same user may
be able to use or obtain those credentials or modify the workbench and its
trust store. Pairing protects against clients without access to the credential;
it is not an isolation boundary against a compromised user account.

The default pairing flow uses standard-library HMAC-SHA-256. One client ID
and one 32-byte shared secret identify the pairing. Processes that use the
same credential share an identity. Revoking it affects all of them. No extra
crypto package is required in FreeCAD. Both sides must protect the secret.
Anyone who can read it can impersonate the client. Both processes can load an explicitly supplied
client ID and secret from their environments. On POSIX, the server
also supports `freecad-mcp --pair-bridge` to create a private per-user file,
which both processes read. The command refuses to overwrite an existing pairing.
On Windows, the same command uses a locally persisted generic credential in
Windows Credential Manager. The [platform workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/workflows/test-auth-platforms.yaml)
exercises real FreeCAD pairing on Linux, macOS and Windows.

Public-key pairing can leave only public keys in the FreeCAD workbench. The
client signs a server challenge and the request, and the bridge checks the
signature against its approved clients. The trust store must be protected from
other user accounts; malicious same-user processes are outside the selected
boundary. User
approval must identify the client key by fingerprint rather than trusting a
client-supplied display name. Any provider that can sign silently for arbitrary
same-user processes is insufficient for that stronger boundary.

MCP-over-HTTP uses an API key for authentication. This is separate from bridge pairing. Clients must
be able to send the key in an HTTP authorization header, and non-loopback
deployments need TLS. A static key does not provide OAuth discovery or the
full MCP OAuth authorization flow.

The protocol supports raw 32-byte Ed25519 public keys and 65-byte uncompressed
SEC1 P-256 public keys, identified by the lowercase SHA-256 fingerprint of the
canonical key bytes. P-256 signatures use ECDSA with SHA-256 and DER encoding.
The verifier resolves the approved key for each request,
checks that its fingerprint matches, and delegates signature validation to a
provider. Revocation prevents later lookups; it does not cancel an already
authorized request. Both signature verifiers require the `cryptography` package
inside FreeCAD and fail closed if it is unavailable. This fingerprint check does
not make the underlying lookup or signature provider trustworthy on its own.

P-256 is needed for the macOS Secure Enclave candidate: Apple documents that
[Secure Enclave signing uses P-256 keys](https://developer.apple.com/documentation/security/protecting-keys-with-the-secure-enclave).
Support for the algorithm does not demonstrate that a signing identity or its
trust store is isolated; those remain platform verification gates.

### Limits of per-user isolation

A signed helper, a hardware key or an isolated credential store alone cannot
protect a user-writable workbench or a compromised FreeCAD process.
Third-party addons in that process share its authority. Stronger isolation
would need to cover the caller, loaded code, verifier and approved-client
store together. The [roadmap](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/dev-notes/freecad-mcp-ecosystem-roadmap.md)
tracks feasibility work under S4.

Relevant platform constraints include Apple's
[app-container access controls](https://developer.apple.com/documentation/security/accessing-files-from-the-macos-app-sandbox)
and the Windows distinction between
[AppContainer and full-trust apps](https://learn.microsoft.com/en-us/windows/msix/msix-containerization-overview).
Linux Landlock restricts the participating process. It cannot stop another
unrestricted process from changing a user-owned trust store.

### Historical platform observations

The locally inspected macOS FreeCAD 27.1 development installation uses Python
3.13 and does not include the `cryptography` package. The MCP server's Python
environment has that package through its dependencies, but it is a separate
runtime. Signature verification in the workbench must therefore use a verified
compatible provider or an explicitly packaged dependency; availability in the
server environment is not evidence that the workbench can import it. This is an
observation about that installation, not a claim about every FreeCAD release.

On 2026-10-27, a headless FreeCAD 27.1 development process was exercised with
the workbench source, a temporary Python 3.13-compatible crypto dependency, and
an in-memory test trust store. Signed XML-RPC and socket clients both created a
2 × 3 × 4 box and returned its volume; a different private key claiming the same
client ID was rejected on each transport. This manual probe did not test a GUI,
production credential storage, pairing, or same-account isolation. The
temporary dependency and test credential are not a deployment mechanism.

The repeatable standalone test in `tests/integration/test_authenticated_standalone.py`
starts its own headless FreeCAD process on ephemeral ports. Set
`FREECAD_AUTH_TEST_COMMAND` to the FreeCAD command executable, then run that
test with `uv run pytest`. It uses a public test-only shared secret and skips
when the executable is not configured. It does not test
the production provider, GUI, or same-account isolation.

A separate Qt6 GUI probe on that development build displayed the permanent
Python-execution warning with the test authenticator and exited with code 0.
FreeCAD also logged an application-initialization warning during direct launch,
so this is a narrow widget check, not a clean GUI integration result. Qt5 and
the supported stable Qt6 build still require their normal GUI test lanes.

The same local macOS development installation has a Developer ID signature and
the hardened-runtime flag, but its entitlements include
`com.apple.security.cs.disable-library-validation` and
`com.apple.security.get-task-allow`. The installed application and workbench
directories are owned by the desktop user. Apple's documentation states that
[disabled library validation permits third-party libraries](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.cs.disable-library-validation),
and that [debugger access to a process with `get-task-allow` can require an
administrator authorization dialog](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.security.cs.debugger).
These observations do not demonstrate a successful bypass. They do show that
the current installation cannot simply be assumed to protect the workbench and
trust store against other programs under the same account. Verify any proposed
packaging and process isolation with an actual unpaired-process test, without
assuming that code signing alone protects user-writable add-on code.

## Verification gates

Exercise both transports with authorized and unauthorized clients, including
missing and wrong credentials, replayed proofs, altered requests, oversized and
slow input, queue saturation, and legacy peers. Verify real FreeCAD GUI and
headless operation across supported Qt5 and Qt6 builds. Platform-specific key
storage, enrollment, revocation, and recovery require tests on each supported
operating system; mocks alone cannot establish OS isolation.

## MCP tool risk inventory and approval boundaries

This inventory describes the tool surface as of the current source revision. It
is a development aid, not proof that an MCP client asks for or displays approval.
A paired client can directly access the FreeCAD bridge with the FreeCAD user's
permissions; server-side tool registration does not sandbox that client.

The [registration helpers](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/tools/_registration.py)
derive `_FILE_TARGETS` from the [shared definitions](contributing.md#shared-tool-metadata). A single tool can have two
independent gates. For example, creating a macro requires enabling optional
code tools and reviewing a write to the macro directory. Running a macro
uses its own snapshot and approval path. A saved approval binds the path
and digest, while arguments and imports can change.

The registration helpers mark unsafe and explicit file tools as open-world.
By default they also mark them as potentially destructive, non-read-only
and non-idempotent. Only `read_macro` gets the read-only, non-destructive
and idempotent flags. It can still disclose file contents. CAM operations with optional targets can
modify the document even when no file is selected. Keep the annotation
separate from the decision to review a particular path.

Operations with supported explicit file targets request local file
review by default, including macro reads, deletions, and creation. The review
checks the resolved target before dispatch; it does not provide an atomic
filesystem operation or prevent a local process from changing a path afterward.
Local preferences and the explicit server-side automation override can bypass
review. See the [security guide](../guide/security.md#tools-files-and-approvals)
for the scope, requirements, and limitations.

Other tools manipulate FreeCAD documents, objects or the GUI. Many implement
fixed operations by generating Python internally; the existence of that internal
Python does not mean the model supplied arbitrary executable code. Review the
full catalog when new tools or path arguments are added. Annotations are
conservative hints for client UX, not authorization, file access enforcement,
proof of human approval, or protection from prompt injection.

### File approval coverage

The following inventory follows each explicit registration through the
socket request for local review. The action describes file access. A read
can still change the active model.

- **Documents.** `open_document` reads `path`. `save_document` writes the
  canonical `.FCStd` destination from `path` or the selected document's
  filename. A save requested by `close_document` goes through the save
  decision too. Denial stops the close.
- **Geometry.** `import_step` and `import_stl` read `file_path`.
  `export_step`, `export_stl`, `export_3mf`, `export_obj` and `export_iges`
  write `file_path`. `insert_part_from_library` reads the source document
  at `part_path`.
- **Spreadsheets.** `spreadsheet_import_csv` reads `file_path` into the
  selected sheet. `spreadsheet_export_csv` writes the sheet to `file_path`.
- **Fonts.** `draft_shapestring` and `draft_text_on_surface` read an
  explicit `font_path`. Automatic font selection has no explicit target.
- **CAM inputs.** `cam_create_job` reads the supplied `template` or resolves
  the configured default before review. `cam_add_tool_controller` reads
  `tool.bit_file`. A library bit ID selects an installed asset. Legacy
  shape lookup resolves the shape file before review.
  `cam_import_tool_library` reads `file_path`.
- **CAM outputs.** `cam_export_job_template` and `cam_export_tool_library`
  write `file_path`. `cam_check_job` writes an optional HTML `report_file`
  and `cam_simulate` an optional stock mesh at `result_file`.
  `cam_post_process` reviews a single `output_file`. Job-defined output
  and split output require the explicit automation override.
- **Macros.** `read_macro` reads the file selected by `macro_name` in
  search order. `delete_macro` deletes the user macro entry for
  `macro_name`, including the link itself for a symlink.
  `create_macro` and `create_macro_from_template` write the user macro
  `name.FCMacro`. FreeCAD supplies the bound path to the generated code.
  `run_macro` separately reviews a snapshot of the selected macro's bytes.

The document reservation binds a particular open instance. Reopening a
document under the same name cannot satisfy the reservation. A decision
does not freeze edits to that instance or cover every dependency loaded by
FreeCAD, a postprocessor or approved Python.

#### Regression evidence

Under [tests/unit](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/main/tests/unit),
use these checks when changing a boundary.

- `test_file_tool_review.py` compares the inventory with registration,
  captures each request at the socket review handoff and checks denial
  and generated inputs. It also covers implicit saves and concurrent
  requests. `test_tools_cam.py` covers indirect templates and shape lookup.
- `addon/test_file_review.py` checks replacement of files, parent directories
  and symlink targets. `addon/test_addon_timeouts.py` checks document
  replacement before the dialog, macro lookup changes, captured bytes
  and the separate commit required after approval.
- `test_mcp_protocol.py` exercises the running HTTP listener. Missing
  credentials return 401. With valid credentials, an unlisted Host returns
  421 and an unlisted Origin returns 403. An allowed pair supports a tool
  call. The bridge has separate loopback and request authentication tests
  for socket and XML-RPC in `addon/test_addon_timeouts.py`.
- `test_macro_bridge_escaping.py` checks macro names as data in generated
  Python. The file dispatch cases parse quoted Unicode paths and CAM JSON.
  `test_private_scratch.py` checks private directory permissions.
  `addon/test_cam_scratch.py` and the XML-RPC screenshot test in
  `addon/test_addon_timeouts.py` check cleanup.

The dispatch matrix stops before execution. See
[client approval verification](#client-approval-verification) for separate
evidence about what users see.

### Local code-review protocol

The socket client opens a dedicated authenticated connection for each reviewed
operation. `review_begin` submits bounded UTF-8 code for a FreeCAD-owned
dialog; approval alone does not enqueue executable work. The authenticated
socket session then polls for the decision and explicitly commits its opaque
ticket. The GUI queue claims the approved immutable bytes once and executes
them on the FreeCAD thread. The client polls for the result on the same
connection. Other connections, even those sharing a credential, cannot commit
or read that ticket.

The review lease is five minutes, with a shorter client decision deadline.
Denial, expiration, cancellation, shutdown and an observed socket disconnect
invalidate an unclaimed ticket. There is a race between disconnect and the GUI
claim: once work has started, it cannot be cancelled. A lost commit or result
response is therefore reported as an unknown outcome and is never retried.
Expired or denied tickets that were not claimed are reported as not executed.
The controller serializes dialogs and bounds the queue and retained results.

The normal GUI startup enables this local review when it can create the Qt
controller. If it cannot, reviewed execution fails closed while ordinary bridge
operations remain available. XML-RPC, embedded and headless modes do not
implement this reviewed operation; the server does not fall back to raw
execution for these tools. The bridge's separate legacy `execute` endpoint
still accepts arbitrary Python from paired clients, including code generated by
ordinary MCP tools. This protocol is a guard on the selected tool paths, not a
bridge-wide authorization policy or protection against another paired client.

### Client approval verification

#### Released pair on 2026-12-29

The 0.8.2 PyPI server (Python MCP SDK 2.4.1) and the
[0.8.2 workbench](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/robust-mcp-workbench-v0.8.2/freecad/RobustMCPBridge)
ran with a disposable profile and temporary credentials on macOS 27.3.1,
FreeCAD 27.1.0 and Qt 6.11.3. Each real CLI ran in a separate temporary
home and a 110-column, 42-row terminal. A loopback model fixture returned
fixed tool calls. A stdio relay recorded MCP messages and restricted calls
to test inputs. The server used an authenticated GUI socket. The fixture
enabled code tools explicitly and left local review on. These observations
cover the clients' permission interfaces and the bridge's decisions.
They do not measure a model's choice of tools or a person's understanding.

| Client and MCP protocol observed on stdio | What the approval prompt showed |
| --- | --- |
| Codex CLI 0.172.0, on-request, `2025-06-18` (initialize) | The short Python value appeared on one line with the timeout separately. The approval fields abbreviated long code, nested arguments and the path with `...`. The adjacent call transcript showed the end markers. |
| Claude Code 2.1.358, default permission mode, `2026-07-28` (request metadata) | The prompt preserved the short code's two lines and showed the timeout. The long code, nested argument and path wrapped through their final markers. |

To repeat the display check, use harmless fixtures in a disposable profile.
Pass `timeout_ms=30000` and the following code to `execute_python`.

```python
print("Hello from FreeCAD")
_result_ = 42
```

For the long case, prepend a comment containing `# BEGIN-`, 70 repetitions
of `0123456789`, then `-END` and a newline (754 characters total, no final
newline). Also inspect `run_macro` with a local `ReviewFixture.FCMacro`
containing `_result_ = value`, an integer `value` of 42 and a 460-character
`note` with start and end markers. Use an existing disposable file with a
long path for `open_document` (208 characters tested). Deny both operations.
Inspect the client prompt separately from the local dialog and check the
actual MCP result before drawing conclusions.

- Escape at the client prompt cancelled the request before tool dispatch.
  In Codex, selecting **Allow for this session** removed the next client
  prompt for the same tool. FreeCAD still asked and denied both calls.
- The FreeCAD dialog defaulted to **Deny**. Its read-only text contained
  the complete long code, or the macro path, digest, arguments and source,
  or the requested and resolved file paths. The test drove Qt controls
  programmatically. Closing the Python dialog also denied the request.
- Both clients received `success=false`, `error_type=ReviewDenied`, a null
  result and empty stdout after local Python denial. **Allow once** returned
  42 and the printed line. Python and macro denials used MCP `isError=false`.
  The file denial used `isError=true` with `ReviewDenied` in the message.
  Check the execution payload even when the MCP call itself succeeds.
- After explicitly enabling the timed Python override and selecting it
  during approval, the next client-approved call ran without another Qt
  dialog. Clearing the session override restored local review and denial.
- With no decision, a separate SDK call reached the server's 295-second
  wait limit and returned `ReviewUnavailable` with empty stdout. A separate
  authenticated socket request left pending for the full 300-second bridge
  lease reached `expired`. A subsequent `review_commit` returned
  `scheduled=false`.

On FreeCAD 1.1.4, the same released pair running headless returned
`ReviewUnavailable` for Python, macro and file calls over both socket and
XML-RPC with review settings at their defaults. The default server profile
hid the two code tools. The test explicitly exposed them for the denial
checks. GUI XML-RPC also refused all three calls. The released embedded
adapter refused reviewed Python without loading FreeCAD in process.
The 27.1.0 development build refused headless startup on this Mac because
it could not confirm console mode.

For regression testing from a checkout, run
`uv run python tests/research/approval_freecad_host_probe.py /path/to/freecad`
with a GUI executable. Repeat with `--preferences` to exercise timed review
and revocation, and separately with `--mcp` for the fixed stdio example.
The cross-platform authentication workflow checks unavailable review in
`tests/integration/test_authenticated_standalone.py`. These checks do not
exercise client permission prompts.

#### Earlier probes and client limitations

The project's MCP stdio protocol test verifies the advertised code parameter,
unsafe-tool defaults and annotations. It does **not** verify that a particular
client displays complete arguments, asks a human, or supports elicitation.

Before relying on any client for approval, exercise its real UI with a harmless
fixture on each supported protocol version. Record the client and SDK versions,
approval defaults, full-content display including long code, path visibility,
denial, cancellation, timeout and user-configured automatic approval. Test
unsupported elicitation explicitly and do not silently execute on failure.
Client-side approval is under the client's control; it cannot prove that a human
reviewed an action against a malicious or compromised client. Macro execution
uses a FreeCAD-side snapshot, allowing review and execution of the same bytes;
saved approvals bind the path and digest, not arguments or imported files.

Observed on 2026-11-08 with a harmless local MCP fixture: Codex CLI 0.167.0 in
non-interactive `exec` mode logged an annotated tool call and its code argument,
then refused the call because its approval policy was `never`. In an interactive
Codex CLI 0.167.0 session with `on-request` policy, the approval prompt showed a
short code argument and offered one-time, session, persistent and cancel choices.
Cancel returned a cancelled tool call; a subsequent separately approved call
returned the fixture result. A separate fixture's file-path argument also appeared
in the interactive approval prompt and the call was cancelled. These fixtures did
not execute code or access files. A 400-character code argument was abbreviated
with an ellipsis in the approval prompt; the call was cancelled. We did not
establish whether an alternate UI can reveal the full value. These probes do not
establish the negotiated protocol version or other Codex configurations. A
separate SDK `Context.elicit` fixture in the interactive session returned
`cancel` without a confirmation being presented in this test; it never executed
code. Do not assume elicitation works in other versions or configurations. Claude
Code 2.1.319 could not be tested because its OAuth session was expired. Record
fresh results after testing the actual UI and each supported configuration;
never infer that a client honors hints from its version alone.

On 2026-11-09, after login was refreshed, a non-interactive Claude Code test
denied the annotated tool by default. A one-command allow rule for the harmless
fixture let the resolver run, but elicitation returned cancellation. That does
not establish interactive display, explicit approval, or behavior with other
settings. The isolated manual fixture can exercise both the client prompt and
the separate FreeCAD dialog without changing the normal FreeCAD profile.

On 2026-11-11, interactive tests of the isolated fixture on macOS showed
the separate FreeCAD review dialog in both Codex and Claude Code. Allowing the
fixed Python example returned `42`; denying it in FreeCAD returned a failure
without stdout. This test predates the distinct `ReviewDenied` error type, so
it does not verify that new type in the interactive clients. Client permission
prompts are separate from the FreeCAD review dialog.

An automated isolated FreeCAD 27.1/Qt 6.11.2 host test subsequently verified
`ReviewDenied` with empty stdout through both MCP stdio and streamable HTTP.
The test programmatically decides the dialog; it does not replace an
interactive client test of the corrected error type.

The isolated host preferences test also passed on FreeCAD 1.0.2/Qt 5.15.15
in Docker and on FreeCAD 27.1/Qt 6.11.2 on macOS. It verifies persisted
settings and an authenticated sequence in which a locally approved timed
bypass skips the next dialog and clearing it restores review. These tests
programmatically operate the dialogs.

Codex CLI 0.167.2 negotiated MCP protocol `2025-06-18`. Its direct form
elicitation test returned cancellation without a visible form when the
Pydantic-generated schema contained top-level `title` or `description`;
Codex logs identified these fields as unrecognized. After the fixture removed
both fields, Codex displayed the form and an explicit approval returned
`PROBE_APPROVED`. The fixture never executes its elicitation input. Claude Code
also displayed a separate form and returned approval in an interactive test.
These are observations for short test text, not guarantees for long code,
other versions or transports, or proof that a human reviewed a request.
See [Codex issue #60158](https://github.com/openai/codex/issues/60158).
