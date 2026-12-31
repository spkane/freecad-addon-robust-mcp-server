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

The checkout pins Python 3.11 and development tools. `just setup` syncs all
extras into the uv environment and installs pre-commit and commit message
hooks. Prefer `just` recipes. Run Python tools with `uv run`.

When testing against FreeCAD, check the effective connection mode. The
checkout's mise environment sets `FREECAD_MODE=xmlrpc` while the installed
server defaults to socket. Use a paired GUI socket bridge for local review
tests. Embedded mode requires a compatible FreeCAD Python ABI on Linux.
See [configuration](../getting-started/configuration.md).

### Dependency scanning

[Safety CLI](https://safetycli.com/) runs in an isolated environment so its
dependencies stay separate from the MCP runtime. Register once or sign in
with an existing account before running the security checks.

```bash
# Register
uvx --python 3.11 --from safety==3.8.1 safety auth

# Or sign in
uvx --python 3.11 --from safety==3.8.1 safety auth login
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

### Adding MCP tools

1. Choose the matching domain in `src/freecad_mcp/tools/`. For a new domain
   wire its registration function into `register_all_tools`. Include types,
   units, document selection, side effects and failure behavior in the tool
   description.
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
   Update the [tool reference](../guide/tools.md) and the capabilities
   resource in `src/freecad_mcp/resources/freecad.py`. Update affected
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

Use disposable documents and profiles for integration tests. For changes to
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
