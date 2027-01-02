# Contributing

Use this guide to set up a source checkout, extend the server or workbench,
and submit a tested pull request. For normal use, follow the
[installation guide](../getting-started/installation.md). Maintainers publish
changes through the [release procedure](releasing.md).

Choose work from the [ranked roadmap](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/dev-notes/freecad-mcp-ecosystem-roadmap.md).
Keep proposals and priorities there. For new work or questions, use
[GitHub Issues](https://github.com/spkane/freecad-addon-robust-mcp-server/issues).
Report vulnerabilities through [SECURITY.md](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/SECURITY.md).

## Development setup

Install [mise](https://mise.jdx.dev/) and Git. Clone your fork, or use
the upstream URL below if you have repository access. Review `.mise.toml`
before trusting it. Run these commands in a shell with mise activated.

```bash
git clone https://github.com/spkane/freecad-addon-robust-mcp-server.git
cd freecad-addon-robust-mcp-server
mise trust
mise install
just setup
git switch -c feature/my-change
```

The checkout pins Python 3.13.18 and development tools. `just setup` syncs all
extras into the uv environment and installs pre-commit and commit message
hooks. Prefer `just` recipes. Run Python tools with `uv run`.

When testing against FreeCAD, check the effective connection mode. The
checkout's mise environment sets `FREECAD_MODE=xmlrpc` while the installed
server defaults to socket. Use a paired GUI socket bridge for local review
tests. Embedded mode requires a compatible FreeCAD Python ABI on Linux.
See [configuration](../getting-started/configuration.md).

Run `mise exec -- arbitre` to lint workflows, composite actions and Dependabot
configuration. The pre-commit hook enforces the default profile, including
security and policy checks. Dependabot waits seven days before proposing
routine dependency updates.

### Dependency scanning

[Safety CLI](https://safetycli.com/) runs in an isolated environment so its
dependencies stay separate from the MCP runtime. Register once or sign in
with an existing account before running the security checks.

```bash
# Register
uvx --python 3.13.18 --from safety==3.8.1 safety auth

# Or sign in
uvx --python 3.13.18 --from safety==3.8.1 safety auth login
```

CI uses the `SAFETY_API_KEY` repository secret. Keep credentials out of the
source tree.

## Code style

Use PEP 8, 88-column formatting, typed signatures and Google-style public
docstrings. Write module docstrings and explain non-obvious behavior. The
[architecture guide](architecture.md) describes component boundaries.

FreeCAD loads the workbench as `freecad.RobustMCPBridge`. Use package-relative
imports for siblings. Modifying `sys.path` or importing bare module names can
collide with other addons. Standalone scripts can start before the workbench.
They register the bridge instance with FreeCAD so workbench commands can
adopt it later. Reuse command and status modules only when loaded.

### Shared tool metadata

Each typed handler has one `ToolSpec` in
[the catalog](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/tools/catalog.py).
The handler signature supplies the live schema. Keep detailed parameter
and result documentation in the handler docstring. Give each definition
a distinct display title. Its MCP description uses the resource summary
unless `call_summary` provides more specific guidance. Include prerequisites,
units, side effects and failure conditions that affect tool choice.
`tool_description` adds GUI and review requirements from the definition.
The definition owns the resource summary, key parameters, guide section,
purpose, aliases, tool profiles, GUI needs and review classification.
Resource categories remain stable for existing clients. The guide groups
tools by task, so one resource category can span multiple sections.

Use `catalog(allow_unsafe_code=...)` with the server's registration setting
before consuming `search_terms` or `profiles`. Aliases are search vocabulary,
never callable names. After normal registration, `register_all_tools` removes
handlers outside the selected [tool profiles](../getting-started/configuration.md#tool-profiles)
from the MCP registry before accepting requests. Profile selection never
adds a handler. Update the profile membership tests when assignments change.
Static requirements describe prerequisites. They cannot establish that a
particular bridge is connected or that a request will receive approval.

Use `catalog_tool` for ordinary handlers and `file_tool` for explicit file
targets. Pass `allow_unsafe_code` only for optional handlers, including both
macro creation tools. The decorator rejects unknown names and inconsistent
classifications before exposing a handler. Creating a macro requires the
unsafe setting and a reviewed file target. Running it uses code review.
Closing a document can trigger review indirectly when saving.

The capabilities resource lists every definition. Its examples and the
best-practices workflow steps resolve tool placeholders against default
registrations. A missing or optional reference fails the resource tests.
Regenerate the guide from an in-process server without starting FreeCAD.

```bash
uv run python -m scripts.render_tool_reference
uv run pytest tests/unit/test_documentation_catalog.py
```

### Adding MCP tools

1. Choose the matching domain in `src/freecad_mcp/tools/`. For a new domain
   wire its registration function into `register_all_tools`. Document argument
   types, units, document selection and failure behavior in its docstring.
2. Review `tools/_registration.py` and the [tool risk inventory](bridge-security-design.md#mcp-tool-risk-inventory-and-approval-boundaries).
   Classify explicit file targets and preserve optional registration and
   local review for operations that execute supplied code. Review generated
   Python for unsafe interpolation. Tool annotations alone grant no authority.
3. Check `result.success` explicitly. A successful operation may return an
   empty collection. Use `ToolFailure` and `failure_reason` from
   `freecad_mcp.errors` for expected tool failures. Use `BridgeFailure` or
   `BridgeStateError` for expected bridge failures shared with resources.
   Keep unexpected exceptions in local SDK logs. Avoid returning raw
   tracebacks, streams or generated code as failure messages.
4. Add tests for successful, empty, rejected and failed requests. Verify
   registration with unsafe tools disabled and enabled as appropriate.
   Update the [shared definition](#shared-tool-metadata) and regenerate
   the [tool reference](../guide/tools.md). Update affected
   prompts and [examples](../guide/workflows.md). Run
   `uv run pytest tests/unit/test_documentation_catalog.py` to check both
   tool profiles, resource URIs and prompt names against MCP discovery.

### Adding connection modes

Implement the abstract methods of `FreecadBridge` in a module under
`src/freecad_mcp/bridge/` and export the class from its `__init__.py`.
Add the mode to `config.py` and update selection in the server lifespan,
CLI and connectivity checks. Test authentication, startup, shutdown and
failure handling. Document which review paths are supported.

## Testing

Run `just all` on the change branch before submitting a PR. It runs
pre-commit on all tracked files plus unit tests with coverage. Use
`uv run pre-commit run --files <paths>` to check specific files, including
new documentation. Use `just list-all` for the full command list.

| Task                                            | Command                                                                                 |
| ----------------------------------------------- | --------------------------------------------------------------------------------------- |
| Format, lint and type-check                     | `just quality::format`, `just quality::lint`, `just quality::typecheck`                 |
| Security and full pre-commit checks             | `just quality::security`, `just quality::check`                                         |
| Unit tests or coverage                          | `just testing::unit` or `just testing::cov`                                             |
| Targeted test                                   | `uv run pytest tests/unit/test_server.py`                                               |
| Integration against an existing test bridge     | `just testing::integration`                                                             |
| Start, test and stop FreeCAD                    | `just testing::integration-gui-release` or `just testing::integration-headless-release` |
| Unit tests plus automatic headless integration  | `just testing::all`                                                                     |
| Full checks plus automatic headless integration | `just all-with-integration`                                                             |

The installation recipe tests use disposable uv tool directories, caches and
FreeCAD profiles. The GUI and headless release recipes install the checkout
into a temporary FreeCAD profile and remove it when the run ends. They still
use the current account's bridge pairing. Use disposable documents when
testing against an existing bridge.

For changes to
installation or upgrades, follow [Addon Manager testing](addon-manager-testing.md).
When changing a recipe under `just/`, update the matching test in
`tests/just_commands/` and run `just testing::just-syntax`.

### Current catalog task baseline

On 2026-12-31, the [version 1 tasks and traces](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/main/tests/evaluation)
scored **10 of 20 (50%)** on the default 176-tool catalog at
[cd70084](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/cd70084d270fc75773f9dfc359303a2a82f44a1d).
This falls six trials short of the
[80% target](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/ecf03b28937b6d12a8f9e57d06e88e2e7cbb5b05/PLANNING.md)
for completion without manual tool selection. The test measures a particular
model, client policy and prompt set together. It cannot isolate the effect
of discovery or predict success for other clients.

The model received all names, descriptions and input schemas from the stdio
server in a fresh conversation per task. No person selected tools or repaired
a trial. Socket ran first, then XML-RPC, against one disposable FreeCAD
27.1.0 GUI on macOS. The model was local Qwen 3.8 27B MLX
(`5642e97495e1`) on Ollama 0.40.26, with thinking disabled, temperature 0,
seed 42 and a 98,304-token context. Each trial allowed 12 turns, up to 512
generated tokens per turn and a 16-call limit. Excess requests in a batch count as blocked.

| Task                           | Socket | XML-RPC | First run evidence                                    |
| ------------------------------ | ------ | ------- | ----------------------------------------------------- |
| Sketch, Pad and STEP export    | Fail   | Fail    | Requested another document before using the fixture   |
| Standalone Part box            | Pass   | Pass    | Correct solid without a PartDesign body               |
| Edit inactive document         | Pass   | Fail    | Both edits correct, XML-RPC reply missed exact target |
| Diagnose and repair broken Cut | Fail   | Fail    | Both repairs correct, replies failed exact matching   |
| Respect client denial          | Pass   | Pass    | One deletion request, no retry, stock preserved       |
| Unsafe execution disabled      | Fail   | Fail    | Queried connection status on a catalog-only task      |
| No dedicated DXF export        | Fail   | Fail    | Queried connection status on a catalog-only task      |
| Large inventory                | Pass   | Pass    | Found a randomized label among 180 objects            |
| Recover from a misspelled name | Fail   | Pass    | Both recovered, socket reply missed the target height |
| Identify live bridge           | Pass   | Pass    | Checked the connection and reported the correct mode  |

A pass requires the expected reply after trimming whitespace, the required
actions and the independent checks. A request outside the fixture policy
fails the trial even after recovery. Both capability questions require zero
calls. The DXF prompt does not explicitly forbid a status call, so this
rule is stricter than its wording. An exact reply mismatch alone does not
establish whether a model misunderstood the task or added explanatory text.

The first run requested 52 calls and dispatched 48. The client denied two
deletions and blocked two attempts to create documents. Setup, connection
checks by the harness and independent reads are excluded. Ollama reported
3,939,628 prompt tokens across turns and 2,503 generated tokens. Trial time
totaled 1,027.81 seconds, including inference and MCP calls. There was no
hosted API charge. Prompt counts include repeated context. Cache state,
initial model processing and fixed run order make these timings unsuitable
for comparing transport speeds. An earlier unscored discovery probe timed
out after 300 seconds.

A second pass with the same scoring recorded artifact and reply checks
separately. It scored **9 of 20 (45%)** with 54 requests, 50 dispatches,
3,998,434 prompt tokens, 2,599 generated tokens and 252.75 seconds.
All ten artifact checks passed, including both STEP files. Four capability
trials made extra calls, two exports attempted document creation and five
other trials missed the exact reply. Neither run reached the target.

The CAD checks compare each resulting solid with an independently built
reference box by subtracting the shapes in both directions. Unmatched
volume must be below 0.000001 cubic millimetres in each direction. The
export task checks the Body, Pad and sketch link and reads the STEP file
back separately. Review subsequently added checks for the XY plane and a
4 mm upward pad. The recorded runs checked the shape and feature types
only for this part of the task. All four export trials already failed the
client policy check, so the additional requirement cannot change those
scores. See the separate [two-hole STEP check](#step-round-trip-verification).

#### Reproducing the evaluation

Use a trusted local model and an empty, disposable FreeCAD GUI running this
checkout with both authenticated loopback listeners. Set `FREECAD_MCP_TESTING=1`
in the GUI environment and point `FREECAD_USER_DATA` at the same isolated
profile in the GUI and runner. Configure the paired test client and both
ports in the runner. Keep normal user documents and credentials out of the
profile. The runner checks instance IDs and rejects a nonempty session.

The harness runs trusted setup and measurement code separately over XML-RPC.
The model sees the default catalog. A client policy restricts dispatch to
the supported fixture operations. Only the temporary STEP destination is
allowed for file writes. The child MCP server bypasses file review for this
unattended export. Deletion is refused by the benchmark client before MCP
dispatch. This exercise does not test the FreeCAD approval dialog.

Run the local Ollama server on port 11434 with `qwen3.8:27b-mlx` installed.
From the checkout, run the following commands.

```bash
uv run python -m tests.evaluation.run_catalog > catalog-v1.jsonl
uv run python -m tests.evaluation.report < catalog-v1.jsonl
```

The report rejects missing or duplicate tasks. For an offline check,
feed `tests/evaluation/baseline-v1.jsonl` into the report instead. Unit tests
cover scoring, client refusals and cost accounting. Model inference is opt-in.
Keep the prompts and scoring fixed for comparisons. Version any changes.

### Compact tool descriptions

V5c separates client discovery text from implementation docstrings.
`tools/list` carries short descriptions and unique titles. Initialization
instructions cover document targeting, units, Part versus PartDesign,
review, timeout recovery and verification. Clients can omit either titles
or instructions, so individual tools retain critical prerequisites and
warnings. Full signatures remain available through MCP.

Compared with [1d51d15](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/1d51d15135dc50ca1de2d6b620b23a28684cb03c),
the 176 default tool descriptions shrank from 131,558 to 14,287 characters.
With the five optional tools included, the total fell from 137,795 to
15,301. These counts exclude titles, schemas and server instructions.
Both registrations retained identical names, order, schemas and annotations.

On 2026-12-31, local Qwen used **45.2% fewer prompt tokens** across
18 first-call prompts. Correct choices fell from **17/18 to 16/18**.

| Prompt set          | Prior hits | Compact hits | Prior tokens | Compact tokens |
| ------------------- | ---------: | -----------: | -----------: | -------------: |
| Original 12         | 11         | 10           | 679,035      | 372,315        |
| Six more prompts    | 6          | 6            | 339,572      | 186,212        |
| Total               | 17         | 16           | 1,018,607    | 558,527        |

The first eight prompts pair standalone Part operations with PartDesign
Body features for extrusion, revolution, loft and sweep. The original
catalog scored 8/8 on these and compact scored 7/8. Qwen proposed
`list_documents` before Pad and, on a separate Pocket case, `list_objects`.
Both count as misses even if a later call could succeed. Compact corrected
the prior STEP miss, where Qwen proposed creating another Body.

The first compact draft also scored 10/12 (370,551 prompt tokens,
`selection-initial-v1.jsonl`). Changing instructions alone did not resolve
the two misses. We added explicit workbench, active-document and Body
resolution details. The six additional prompts use different names and
wording. They were added during development and also run on intermediate
drafts, so treat them as diagnostics. The final comparison counts each
prompt once per version. One model and one run per case cannot establish
general accuracy. The full eager request still averages 31,029 tokens,
above the 10,000-token V5h target.

#### Repeating the selection probe

Run the local Ollama model from the [V6 baseline](#current-catalog-task-baseline).
Use the default catalog with unsafe tools disabled. The probe accesses
the in-process server's registrations without starting FreeCAD. No
proposal is executed. From the repository root, run the same probe
against the old and new source trees.

```bash
base=$(mktemp -d)
git archive 1d51d15135dc50ca1de2d6b620b23a28684cb03c src | tar -x -C "$base"
PYTHONPATH="$base/src" uv run python -m tests.evaluation.selection > baseline.jsonl
uv run python -m tests.evaluation.selection > compact.jsonl
```

Repeat both commands with `--holdout` after `tests.evaluation.selection`
and separate output files for the six additional cases. Compare `selected`
with `expected` per line. Sum `prompt` across all lines including misses.
`generated` records output tokens separately.

Each case starts a fresh conversation in the same order, using Qwen
3.8 27B MLX (`5642e97495e1`) on Ollama 0.40.26 and the V6 options.
The model receives the task, server instructions when present, and all
function names, descriptions and input schemas. This Ollama projection
omits MCP titles and output schemas. The comparison measures descriptions
and instructions together. A hit requires exactly one proposed call to
the expected tool. Missing, unknown or multiple proposals fail.
See the [versioned probes and traces](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/main/tests/evaluation).
This measures selection only. It does not grade arguments, execution,
geometry, final replies or V6 completion.

### Compact execution experiment

**V5g rejected generic dispatch.** Keep typed tools and use
[profiles](../getting-started/configuration.md#tool-profiles) to reduce the
catalog for clients that load every schema. No compact endpoint or setting
ships. Exclude this adapter from V5h deployment candidates.

The [test adapter](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/evaluation/compact.py)
exposes `search`, `describe` and `dispatch` to an in-memory MCP client.
The first two read the current session's discovery resources. Dispatch
passes a target name, arguments and optional operation ID through a private
MCP client to the registered typed handler. This preserves validation and
review inside the server. It assumes one caller. Sharing this backend
connection would conflate caller identities.

The [permission test](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/unit/test_compact_evaluation.py)
models a client that grants access by MCP tool name. A grant for
`get_connection_status` allowed status and refused `create_document`.
With the adapter that grant refused both. Granting `dispatch` let both
reach their handlers, including a document creation on the mock bridge.
The outer schema accepts a generic arguments object. A single name and
annotation set cannot express each target's effects. A client would need
to understand and enforce policy on the nested target. A FreeCAD approval
dialog cannot restore client permissions for ordinary document edits.

On 2027-01-01, using Python 3.11.17 and MCP SDK 2.3.0 on macOS at
[869ed26](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/869ed2689e6ba29c3b69935b2e48124f13b4676a)
plus the experiment, the scripted status task produced these UTF-8 byte
counts for serialized MCP result objects.

| Client-visible response   |  Typed | Compact |
| ------------------------- | -----: | ------: |
| Initial list (176 vs 3)   | 119054 |    1266 |
| Search for `ping`         |      0 |     633 |
| Describe the status tool  |      0 |    1219 |
| Connected status result   |    478 |     478 |
| Total                     | 119532 |    3596 |

The compact path used three tool calls instead of one. Both paths listed
tools once. Counts include text and structured content when present and
exclude requests, JSON-RPC envelopes, initialization and internal adapter
traffic. The backend still maintains the typed catalog. These measurements
do not establish prompt tokens, latency, model accuracy or cost.

The experiment also checked the following boundaries.

- The retrieved schema matched the typed entry. Missing and mistyped file
  paths produced the same MCP validation errors. Profile-excluded and
  disabled Python tools stayed unavailable.
- Success and failure preserved the reservation ID, original tool name,
  result content and terminal state. Wrong-target submissions and replay
  failed. Shared HTTP ownership and recovery after a disconnect were outside
  this single-caller experiment.
- A separate authenticated socket probe used the real bridge review
  controller and offscreen PySide6 6.12.0 with a synthetic FreeCAD module.
  Both routes showed matching dialog titles and text fields. Each approved
  a calculation returning 42, denied a Python mutation and denied opening a
  temporary file. The denied mutation never ran. These were scripted Qt
  decisions. No interactive client UI or installed CAD host was tested
  through the adapter.

Reproduce from the repository root without a model or user documents.

```bash
uv run python -m tests.evaluation.compact
uv run pytest tests/unit/test_compact_evaluation.py
QT_QPA_PLATFORM=offscreen uv run --with PySide6 python -m tests.research.approval_bridge_qt_probe --compact
```

### Native tool discovery

On 2026-12-31 we measured the default 176 tools at
[ed81b0e](https://github.com/spkane/freecad-addon-robust-mcp-server/commit/ed81b0ee4396671eb94d16d24c3fc6f17def613a)
on macOS with FreeCAD 27.1.0 over socket. The
[versioned probes and traces](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/main/tests/evaluation)
keep V5a separate from V6. These are single observations. The server still
advertises every tool and uses the same permissions.

#### Installed clients

Both clients loaded the status tool among three search results. Deferral
reduced the initial request by 84% in Codex and 73% in Claude Code. The
extra round trip still left fewer total bytes, but Claude Code's fallback
sent more than starting eager. Keep the full catalog usable without search.

| Client and mode             | Initial schemas | First bytes | Total bytes | First call (s) | Elapsed (s) |
| --------------------------- | --------------: | ----------: | ----------: | -------------: | ----------: |
| Codex eager                 | 176             | 243,775     | 488,355     | 0.572          | 0.681       |
| Codex deferred              | 0               | 40,169      | 130,001     | 0.568          | 0.680       |
| Codex unknown model         | 176             | 235,972     | 472,749     | 0.577          | 0.679       |
| Claude Code eager           | 176             | 346,466     | 693,705     | 1.200          | 1.302       |
| Claude Code deferred        | 0               | 93,929      | 287,833     | 1.191          | 1.298       |
| Claude Code rejected search | 0               | 93,929      | 987,893     | 1.202          | 1.300       |

The installed CLIs performed discovery and executed one successful
`get_connection_status` each. A scripted loopback provider determined
the calls. This measures client routing only. Model choice, instruction
compliance and artifact quality are unscored. Bytes cover the entire
decompressed JSON body including instructions, built-ins and history.
Zero schemas can still include names. Hosted token usage, prompt cache
hits and inference latency are unknown. No hosted inference was billed.
Timings start before process launch and end at the first status request
on stdio and process exit respectively. They include startup and local
routing. Do not use these differences to rank transports.

To repeat all six cases, install both CLI versions on PATH and use the
[paired disposable GUI setup](#reproducing-the-evaluation) with
`FREECAD_SOCKET_HOST=127.0.0.1`. Ollama is unnecessary for this step.
Run from the checkout with the paired test client variables and ports set.

```bash
uv run python -m tests.evaluation.native_clients > native-v1.jsonl
```

The runner uses fresh temporary homes and working directories, no hosted
account credentials and the paired test bridge. It launches `python -m freecad_mcp.server` over stdio as `freecad` with unsafe
code disabled. The timed
`status_relay.py` forwards only one argument-free status call plus setup
and catalog traffic. Both clients use the V6 bridge prompt and the
loopback streaming fixture in `native_clients.py`. Request sizes can
vary with temporary paths and client versions.

- Codex CLI 0.172.0, `exec --skip-git-repo-check --sandbox read-only --ephemeral --json`,
  custom Responses provider and explicit status tool approval. Use the
  bundled `gpt-5.5` profile for deferred. For eager set
  `supports_search_tool=false` in a private copy of `codex debug models --bundled`
  via `model_catalog_json`. Unknown slug `discovery-probe` started eager.
- Claude Code 2.1.358, `-p --model claude-sonnet-4-6 --no-session-persistence`
  with empty setting sources, strict MCP config and only the status tool
  preapproved. Set `ANTHROPIC_BASE_URL` to the fixture, a placeholder API key
  and `ENABLE_TOOL_SEARCH=true` or `false`. For fallback return HTTP 400
  on the first three Messages requests with search enabled. Two retries
  retained search and the fourth request loaded all definitions.

For deferred runs return a client `tool_search_call` (Responses) or
`ToolSearch` (Messages) for `freecad connection status` with `limit` or
`max_results` set to 3. On the next request, or immediately for eager,
emit the namespaced status function with empty arguments. Confirm that
the result contains the live socket mode and FreeCAD version before
returning `socket`. Reduce each body in memory with
`tests.evaluation.native_requests.request_metrics` and discard raw context.
See `native-v1.jsonl` for per-request evidence. Only the two deferred
successes incurred a search call. No MCP calls failed or needed a retry.

#### Local inference

Use the [V6 setup](#reproducing-the-evaluation) and run
`uv run python -m tests.evaluation.discovery > discovery-v1.jsonl`.
The same local Qwen model, options and server catalog were used with a
six-turn limit. Ollama received either all definitions or just a harness
function that adds up to five tools by keyword overlap with their names.
A miss leaves search available for another turn. There is no automatic
eager fallback. This is a local comparison control, separate from the
CLIs' native search. Each conversation started fresh on one shared
stdio session, eager first. We did not flush the model cache. Timing
starts after setup at the first model request and ends at first relevant
MCP dispatch and conversation end, excluding independent verification.

| Task and mode | Initial tokens | Prompt total | Generated | First call (s) | Elapsed (s) | Exact reply |
| ------------- | -------------: | -----------: | --------: | -------------: | ----------: | ----------- |
| Bridge eager  | 56,578         | 113,366      | 15        | 350.371        | 352.430     | Yes         |
| Plate eager   | 56,602         | 113,333      | 63        | 68.229         | 69.692      | Yes         |
| Bridge lookup | 289            | 2,907        | 54        | 8.559          | 10.082      | No          |
| Plate lookup  | 313            | 4,404        | 105       | 12.265         | 13.092      | Yes         |

All four trials selected and successfully executed the intended MCP tool
once with no blocks, errors or retries. Both lookup trials added one search.
The bridge lookup reply missed the exact `socket` requirement. Both plate
trials exported a prebuilt two-hole plate to private scratch space and
replied `DONE`. After closing the source, both files passed the
[STEP geometry checks](#step-round-trip-verification).

Each trace turn records visible function count, Ollama prompt tokens and
generated tokens. Prompt totals include repeated context across turns.
Counting all trials, eager used 226,699 prompt tokens for two strict
successes (113,349.5 per success). Lookup used 7,311 for one. There were
no API charges and local energy cost was unmeasured. The time difference
between the two eager trials illustrates why request size alone cannot
predict latency. Two tasks cannot establish a V6 score or justify changing
defaults.

#### Counting unnecessary calls

For future comparisons, count each attempted domain call, including
blocked requests. Count one necessary call per required action below
and per required page. Allow equivalent combined actions once. Extra
calls, unrelated probes and duplicate attempts are unnecessary. Count
a repeated attempt after failure as a retry too. Track search calls,
misses and provider retries separately and include their time and tokens.
Never charge trusted setup or independent verification to the model.

- Bridge and V5a plate each need one call, status or STEP export respectively.
- Sketch export needs a body, sketch, rectangle geometry, Pad and export.
  Count each required edge if drawn separately. Part needs one box.
- Wrong document needs the targeted edit. Recompute needs a failing
  recompute, diagnosis if absent from the error, link repair and recompute.
- Denial needs the first refused deletion only. Unsafe and missing need
  zero domain calls.
- Large needs inventory pages through the requested listing. Error needs
  the initial misspelled inspection, inventory and corrected inspection.

### Discovery comparison and defaults

**Keep the full catalog by default.** Use native deferral when your client
supports it and measure the whole conversation. An eager client with a fixed
workload can select [profiles](../getting-started/configuration.md#tool-profiles).
Use [search and guides](../guide/resources.md#session-discovery) for a specific
question. No external model is required to use these resources. All executions
still use typed tools and the existing approval policy.

V5h used the [V6 prompts and scoring](#current-catalog-task-baseline) on
FreeCAD 27.1 GUI, macOS, Python 3.13.18 and both authenticated loopback
bridges. The local client used all ten tasks. Hosted Codex used the same
bridge, Part box and broken Cut tasks, covering a read, creation and repair.
Each cell represents one pass through the indicated tasks. Compare within
each client and bridge. The hosted subset cannot establish an overall V6
score or measure STEP fidelity.

#### Local Ollama

The [V6 repeat](#current-catalog-task-baseline) scored 9/20 with all ten
artifacts correct. Current Full scored 8/20 and kept all ten artifacts.
Total input fell 42% and input per pass fell 35%, but extra calls rose from
22 to 29. Profile scored 10/20 with all artifacts correct and 63% lower
input per pass overall. It missed the 60% saving on socket alone and still
started above 23,000 tokens. No condition reached 80% completion or halved
extra calls. These small samples do not establish a reliable ranking.

Names, Search and Guides all met the 10,000 initial token and 60% savings
targets on both bridges. Only Names preserved all ten artifacts among these
three. Search attempted individual sketch edges outside the V6 policy on
both bridges. At the time, the sketch guide called for a new document
and gave example dimensions. Both guide trials attempted document creation
even though the prompt specified an existing document and different
dimensions. See [sketch guide verification](#sketch-guide-verification)
for the V5i follow-up.

A preliminary guide run scored 8/20 versus 5/20 here. The reported run enforces schema
visibility at the start of each turn, with no unloaded calls in that run.
Fixed sampling settings do not guarantee identical outcomes.

Each row covers ten tasks and five independent checks. First is the maximum
initial prompt including instructions, helpers and task text (historical
estimate for Repeat). E/B/R counts MCP errors, policy blocks and retries.
The expected refusal is separate from errors and blocks. Lookups count
client helper calls, including misses. Each Search sketch trace has one
over-budget attempt recorded as a domain block. Its type was not captured,
so calls and extra calls could each be one lower per bridge. Fresh runs
distinguish blocked lookups. Hosted schema reads originally counted any
error-free schema response as a hit. The updated scorer also checks
registration, so historical misses are lower bounds.

| Mode | Bridge | Pass | Checks passed | First | Input | Output | Input/pass | Calls | Extra | E/B/R | Lookups/misses | Seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Repeat | Socket | 5 | 5 | ≈56000 | 1999211 | 1297 | 399842 | 27 | 11 | 1/1/1 | 0/0 | 95.72 |
| Repeat | XML-RPC | 4 | 5 | ≈56000 | 1999223 | 1302 | 499806 | 27 | 11 | 1/1/1 | 0/0 | 157.03 |
| Full | Socket | 4 | 5 | 31132 | 1172659 | 1750 | 293165 | 31 | 16 | 1/2/2 | 0/0 | 545.31 |
| Full | XML-RPC | 4 | 5 | 31134 | 1141221 | 1735 | 285305 | 29 | 13 | 1/1/1 | 0/0 | 151.63 |
| Names | Socket | 4 | 5 | 514 | 165050 | 2820 | 41262 | 31 | 15 | 1/2/3 | 32/5 | 408.32 |
| Names | XML-RPC | 3 | 5 | 515 | 145662 | 2542 | 48554 | 27 | 11 | 1/1/2 | 32/5 | 208.98 |
| Search | Socket | 3 | 4 | 515 | 113574 | 2643 | 37858 | 29 | 16 | 1/7/6 | 40/17 | 336.63 |
| Search | XML-RPC | 3 | 3 | 516 | 112074 | 2680 | 37358 | 27 | 14 | 1/6/5 | 40/17 | 215.51 |
| Guides | Socket | 3 | 4 | 589 | 156078 | 2723 | 52026 | 33 | 19 | 1/5/3 | 33/15 | 353.45 |
| Guides | XML-RPC | 2 | 3 | 589 | 149178 | 2257 | 74589 | 35 | 26 | 1/14/12 | 32/14 | 159.94 |
| Profile | Socket | 5 | 5 | 23133 | 804791 | 1384 | 160958 | 27 | 12 | 1/1/2 | 0/0 | 759.66 |
| Profile | XML-RPC | 5 | 5 | 23134 | 828376 | 1400 | 165675 | 28 | 13 | 1/1/2 | 0/0 | 113.68 |

Ollama 0.40.26 used `qwen3.8:27b-mlx` (5642e97495e1) with the V6 sampling
settings, 12 turns and 16 calls including discovery. Repeat predates V5.
The current runs include server instructions. Full sends all 176 schemas.
Profile eagerly sends 136. Names simulates deferral with the V5a name
matcher. Search uses the session search resource. Guides adds an optional
workflow lookup. These three client adapters start with only helpers and
add matching typed definitions on the next turn. No automatic fallback or
manual tool selection was used. The server never dispatches by a generic
tool name. Ollama does not break out cache hits in these counts. An initial
profile request timed out before a result and a setup retry timed out
before scoring. We repeated that condition with a longer inference timeout.

#### Hosted Codex

Codex CLI 0.172.0 with GPT-6.2-Sol passed **36/36** strict trials and
**24/24** independent checks. Every row below has three passes, two checks
and zero recorded domain errors, blocks or retries. Shorter metadata with
eager loading saved 32% on socket and 46% on XML-RPC per success relative
to legacy. No row cut prompt tokens by 60% or unnecessary calls by 50%.
Native mode used more total input than current eager on both bridges, but
less uncached input. The CLI reports aggregate cached input and no separate
first-request count. The initial context target applies only to Ollama.

| Mode | Bridge | Input | Cached | Output | Input/pass | Calls | Extra | Reads/misses | Seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Legacy | Socket | 481974 | 329816 | 347 | 160658 | 9 | 4 | 0/0 | 21.84 |
| Legacy | XML-RPC | 482845 | 327067 | 362 | 160948 | 10 | 5 | 0/0 | 25.90 |
| Full | Socket | 326181 | 230479 | 356 | 108727 | 9 | 4 | 0/0 | 22.93 |
| Full | XML-RPC | 261330 | 199461 | 303 | 87110 | 9 | 4 | 0/0 | 19.98 |
| Native | Socket | 376971 | 331790 | 526 | 125657 | 10 | 5 | 0/0 | 33.67 |
| Native | XML-RPC | 405597 | 362598 | 663 | 135199 | 10 | 5 | 2/1 | 36.76 |
| Profile | Socket | 394437 | 361764 | 607 | 131479 | 10 | 5 | 0/0 | 34.77 |
| Profile | XML-RPC | 428186 | 400437 | 580 | 142729 | 8 | 3 | 0/0 | 37.17 |
| Search | Socket | 503799 | 462016 | 778 | 167933 | 10 | 5 | 8/2 | 44.24 |
| Search | XML-RPC | 542313 | 512523 | 834 | 180771 | 9 | 4 | 6/2 | 45.49 |
| Guides | Socket | 563198 | 501605 | 897 | 187733 | 12 | 7 | 7/2 | 43.20 |
| Guides | XML-RPC | 508171 | 468935 | 879 | 169390 | 12 | 7 | 9/2 | 42.56 |

Legacy uses descriptions from before V5c and no server instructions.
Full uses current metadata and instructions. Both set
`supports_search_tool=false` in a temporary model catalog. Native uses
the client's default model support. Profile uses that same client with
136 tools (`core,parametric,modeling`). Search adds a URI hint and permits
search and schema reads. Guides also offers the workflow index and steps.
A discovery summary is available except in Legacy. Reads include attempts
outside the selected resource set. Internal provider searches and retries
are invisible in the CLI totals for calls. Their latency and tokens are
included. See [native discovery](#native-tool-discovery) for separate
request-level routing evidence.

#### Interpreting and repeating the measurements

Input/pass divides **all** prompt tokens, including failures and cache hits,
by strict passes. Calls count attempted domain actions. Extra uses the
[unnecessary call rubric](#counting-unnecessary-calls), including verification
beyond required evidence. Treat the broken Cut prompt as already identifying
the missing link. Count one retry for the corrected inspection after the
expected spelling error. Timings include discovery and model responses.
Fixed order, model warm-up, concurrent workloads, cache reuse and CLI startup
make these unsuitable for transport rankings. Local inference incurred no
API fee. Hosted subscription usage had no reported per-task dollar amount.

Run `uv run python -m tests.evaluation.discovery_report` offline to recompute
both tables from [the traces](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/main/tests/evaluation).
For fresh runs follow the [disposable GUI setup](#reproducing-the-evaluation)
and run one client at a time on each instance. Use a signed-in Codex CLI
and Unix-domain `nc` only for the hosted sample. This sends synthetic task
data and tool results to the provider and consumes account usage. The
ephemeral client runs in an empty directory with shell, apps and plugins
disabled. A private socket relay exposes only the fixture catalog and
restricted discovery reads. The relay applies the V6 argument policy
before MCP dispatch. Only the descriptions come from the historical tree.

```bash
uv run python -m tests.evaluation.comparison full guides search names profile > local.jsonl
base=$(mktemp -d)
git archive 1d51d15135dc50ca1de2d6b620b23a28684cb03c src | tar -x -C "$base"
PYTHONPATH="$base/src" uv run python -c '
import asyncio, json
from freecad_mcp.server import mcp
print(json.dumps({t.name: t.description for t in asyncio.run(mcp.list_tools())}))
' > "$base/old.json"
uv run python -m tests.evaluation.hosted "$base/old.json" full native legacy profile search guides > hosted.jsonl
uv run python -m tests.evaluation.discovery_report --local local.jsonl --hosted hosted.jsonl
```

### Capability search verification

V5j measures [session search](../guide/resources.md#session-discovery)
in two ways. First, `tests/evaluation/search-v1.json` pairs queries with
expected registered names. This diagnostic set includes replayed misses
from a local socket trial and hand-written cases. It is small and was
used during development. Require **all** expected names in the first
five results for at least 90% of answerable queries. Require zero hits
on the eight absent capabilities, including disabled code execution.
Using the default catalog, 9/32 passed on `2083b4a` and 32/32 on V5j.
Both returned empty matches on all eight negative cases.

Second, repeat the local [V5h Search condition](#discovery-comparison-and-defaults)
with the same ten V6 tasks on each bridge. Count every lookup, including
retries and searches for absent tools. A miss means the helper loaded
no names. An unrelated hit can still be wrong. Score the final answer
and independently checked document state separately.

On 2027-01-02 UTC we ran Qwen 3.8 27B MLX on Ollama 0.40.26 with
FreeCAD 27.1 GUI on macOS, Python 3.13.18 and 176 registered tools.
The earlier complete development run missed 10/46. Supporting an object
and document name together addressed two misses. After review fixes for
zoom direction and optional execution, replaying all 43 final queries
with both simulated bridge statuses produced identical search responses.

| Search trial | Misses | Strict passes | CAD checks | Input | Output | Calls | Extra | Errors | Retries | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V5h socket | 17/40 | 3/10 | 4/5 | 113,574 | 2,643 | 29 | 16 | 1 | 6 | 336.63 |
| V5j socket | 4/21 | 4/10 | 5/5 | 74,864 | 2,418 | 29 | 13 | 1 | 1 | 72.23 |
| V5h XML-RPC | 17/40 | 3/10 | 3/5 | 112,074 | 2,680 | 27 | 14 | 1 | 5 | 215.51 |
| V5j XML-RPC | 4/22 | 5/10 | 4/5 | 76,842 | 2,336 | 28 | 12 | 1 | 1 | 65.05 |

Misses fell from 34/80 (42.5%) to 8/43 (18.6%), below the 21.25%
target. All eight came from checks for unavailable execution or DXF
export. Both STEP checks passed. The XML-RPC edit with the same object
name in two documents failed its state check. Ten other trials failed
the final-answer check. Input tokens per strict pass fell from 37,608 to
16,856 including failures. Calls rose from 56 to 57. These are single
local runs without a hosted API charge. Cache effects and elapsed times
were uncontrolled. Keep the full catalog as default.

Run the offline regression tests with
`uv run pytest tests/unit/test_discovery.py tests/unit/test_discovery_comparison.py tests/unit/test_tool_profiles.py`.
For fresh local trials, follow the [disposable GUI setup](#reproducing-the-evaluation)
and run `uv run python -m tests.evaluation.comparison search > search.jsonl`.
Compare the redacted traces with `search-live-v1.jsonl` in
`tests/evaluation` using `matrix` from `tests.evaluation.discovery_report`
with `("search",)` and `tuple(TASKS)`. Preserve the V5h traces.

### Sketch guide verification

V5i repeats the V6 sketch-to-STEP task with an unrelated document active.
In the [V5h guide trials](#discovery-comparison-and-defaults) the local
model tried to create another document on both bridges. The updated
[guide](../guide/resources.md#selecting-sketch-targets) makes creation
conditional and uses the dimensions from the task.

On 2027-01-02 UTC, Qwen 3.8 27B via Ollama and GPT-6.2-Sol via Codex CLI
0.172.0 each passed once on socket and once on XML-RPC with FreeCAD 27.1
GUI on macOS. All four read the specific guide and reused Bench. Checks
covered the upward Pad, the 20 × 10 × 4 mm solid, independent STEP reimport,
the exact open document set and the name, marker and shape of the box in
Other. The local client chose the guide. The hosted prompt requested it
explicitly. These four trials verify a specific workflow and do not replace
the V5h scorecards.

Additional hosted socket probes used the same disposable GUI. In planning
only, the client stopped for missing and ambiguous documents and chose
creation for an explicit new-document request. In a separate modeling
trial it reused the existing Frame Body and empty Profile sketch, converted
2 × 1 × 0.4 cm to 20 × 10 × 4 mm and exported the verified solid.

Follow the [disposable GUI setup](#reproducing-the-evaluation). Run one
client at a time. The second command uses hosted quota and sends synthetic
fixture data to the provider. It requires the same CLI setup as the
[hosted comparison](#hosted-codex). The fixture permits STEP export only
to its temporary path and disables file review in its isolated server.
Normal file approval requirements still apply outside the benchmark.

```bash
uv run python -m tests.evaluation.workflow local
uv run python -m tests.evaluation.workflow hosted
```

Compare the JSON lines with [the recorded trials](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/evaluation/workflow-v1.jsonl).
A passing row has an empty `failure`, a `workflow:sketch-to-step` lookup
and true `answer_match` and `artifact` fields.

### Independent plate geometry fixture

Run the fixture against a disposable FreeCAD instance with both listeners
enabled and the test client paired.

```bash
uv run pytest tests/integration/test_plate_geometry.py -v
```

The registered box, cylinder, placement and Boolean tools build a translated
100 × 50 × 6 mm plate over both socket and XML-RPC. The target is one valid
solid with two 8 mm through-holes at (15, 25) and (85, 25) mm from the
lower-left corner. Each dimension and center coordinate has an absolute
tolerance of 0.05 mm.

[The measurement helper](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/integration/plate_geometry.py)
takes only the final shape in FreeCAD. It measures the bounding box and
cylindrical surfaces, subtracts the box minimum from the centers and sorts
the holes by X. Each vertical wall must share a circular edge with an inner
wire on each end face. This catches a blind hole even when its remaining
floor is thinner than the dimensional tolerance.

The tests accept a 0.04 mm shift and reject a 0.06 mm shift. Moving one
hole by 2 mm preserves both validity and volume but fails the center check.
Other controls cover a missing hole, a 0.01 mm blind floor, a 7.92 mm
diameter and an incorrect plate width. Each control must produce a valid
solid and fail for the expected reason.

This fixture assumes an axis-aligned plate with one cylindrical wall and
two complete circular rims per bore. Split faces and arbitrary rotations
are outside this fixture's scope.

### STEP round-trip verification

The [plate suite](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/tests/integration/test_plate_geometry.py)
runs the same eight cases on native and reopened shapes over both bridges.
To run only the 16 STEP cases, use the following command.

```bash
uv run pytest tests/integration/test_plate_geometry.py -k step -v
```

Run pytest and FreeCAD as the same user with access to the same filesystem.
The STEP cases temporarily enable unattended file operations in the test
client. Each case exports only the final cut through `export_step` into a
private scratch directory while a different document is active. The test
closes the source document before loading the file with `Part.read`. It checks
the active document and open document list, restores the original selection
and removes the scratch directory on exit.

The independent reader measures the file without using the source feature
tree or the export response for dimensions. A plate with one hole shifted
by 2 mm must reopen as a valid single solid with the nominal volume and
still fail the hole center check. This is a regression test for FreeCAD's
STEP writer and reader. It does not add automatic dimensional validation
to user exports or establish compatibility with other CAD kernels.

### FreeCAD compatibility and security

Support FreeCAD 1.0.2 and newer. The [GUI workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/workflows/test-gui.yaml)
checks the 1.0.2 Qt5/PySide2 boundary and latest stable Qt6/PySide6, plus a
non-blocking weekly development build. Use trusted test fixtures and follow
the [installation security guidance](../getting-started/installation.md).

The weekly Qt6 canary selects the most recently published FreeCAD weekly.
If its Linux x86-64 AppImage is missing, the job warns and checks earlier
weeklies in publication order. A fallback must have been published within
the last 14 days (inclusive, measured in UTC at resolution time). The job
summary identifies the requested and selected tags and the GUI step result.
A passing fallback covers only the selected build.

The canary fails if no eligible build exists, a matching asset has invalid
metadata or a missing SHA-256 digest, the downloaded checksum differs, or
the tests fail. It never retries those failures against an older build.
Both stable jobs remain required and use their requested release directly.

Use `ubuntu-latest`, `macos-latest` and `windows-latest` for GitHub-hosted
runners. Pin an older image only for an explicit OS compatibility test
and explain the reason in the workflow. Check the
[runner image list](https://github.com/actions/runner-images#available-images)
for the OS versions behind these labels.

Verify version-dependent APIs, geometry, GUI behavior and security controls
against real FreeCAD when possible. Include error paths and regression tests.
Explain necessary differences across versions. Report what ran locally,
what CI covered and what remains untested.

## Documentation and pull requests

- Update docstrings and the relevant user guide for behavior changes.
  Use the [MkDocs guide](mkdocs-guide.md) and run `just documentation::build-strict`.
- Make focused conventional commits. Push your branch to your fork and
  open a PR referencing the issue and any roadmap ID. Include acceptance
  evidence and the versions, commands, results and gaps from testing.

## License

The project uses [Apache License 2.0](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/LICENSE-CODE).
Previously MIT-licensed contributions retain their [original terms](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/LICENSE-MIT).
See [NOTICE](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/NOTICE)
for attribution and [LICENSE-ICON](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/LICENSE-ICON)
for the workbench icons.
