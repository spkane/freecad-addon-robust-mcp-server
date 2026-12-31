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
two complete circular rims per bore. Split faces, arbitrary rotations and
STEP round trips need separate verification.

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
