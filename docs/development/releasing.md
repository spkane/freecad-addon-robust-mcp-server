# Release the MCP server or workbench

Maintainers use this procedure to prepare a version, publish one component
and verify the exact artifacts before releasing another. If publication
stops or a version is already in use, start with the
[recovery runbook](release-recovery.md). Never move or reuse a published tag.

## Choose the component and version

The server and workbench have independent versions. Coordinate both releases
when the bridge protocol changes. Complete one release and merge its
[CAM inventory update](#close-the-release) before tagging the next.

| Component | Tag                           | Version source                                   | Release notes                              |
| --------- | ----------------------------- | ------------------------------------------------ | ------------------------------------------ |
| Server    | `robust-mcp-server-vX.Y.Z`    | `setuptools-scm` reads the Git tag               | `src/freecad_mcp/RELEASE_NOTES.md`         |
| Workbench | `robust-mcp-workbench-vX.Y.Z` | Bridge module and both versions in `package.xml` | `freecad/RobustMCPBridge/RELEASE_NOTES.md` |

Use [semantic versioning](https://semver.org/). A stable release uses
`X.Y.Z`. For prereleases use `-alpha`, `-beta` or a numbered suffix such as
`-alpha.1`, `-beta.1` or `-rc.1`. The commands below use sample versions.
Substitute an unused version and use only the commands for your component.

## Prepare a reviewed change

1. Review the last published versions and the component diff. Generate a
   starting point for the notes from conventional commits.

   ```bash
   just release::status
   just release::list-tags
   just release::latest-versions
   just release::changes-since mcp-server
   just release::draft-notes mcp-server
   ```

   Substitute `workbench` for `mcp-server` in the last two commands when
   preparing the addon.

2. Prepend a section to the component release notes. Use the exact tag
   version including any prerelease suffix, without the leading `v`.
   Include compatibility constraints, upgrade actions and user-visible
   changes. Omit empty headings.

   ```markdown
   ## Version 1.0.0 (2026-01-15)

   ### Added

   - Describe the new capability.

   ### Changed

   - Explain any action required during an upgrade.

   ### Fixed

   - Describe the previously observable failure.
   ```

3. **Workbench only.** Run `just release::bump-workbench 1.0.0`. Review
   `__version__` in `freecad/RobustMCPBridge/freecad_mcp_bridge/__init__.py`
   and both package and workbench versions and dates in `package.xml`.
   The server has no manual version bump.

4. Inspect the extracted notes and preview the tag. Check the actual heading
   too, since the local extractor uses a substring match and can match an
   earlier prerelease when a stable heading is missing.

   ```bash
   just release::extract-changelog workbench 1.0.0
   just release::dry-run-tag workbench 1.0.0
   just release::dry-run-tag mcp-server 1.0.0-rc.1
   ```

   The dry run checks the tag format. Its generic server summary says
   PyPI even for prereleases. The publication workflow sends prereleases
   to TestPyPI.

5. Run `just all` on the change branch and relevant [integration tests](contributing.md#testing).
   Use `just all-with-integration` for the combined checks with headless
   FreeCAD. Before release, run `just testing::release-test` with FreeCAD
   and Docker available. All five steps must pass, including GUI, headless,
   Docker and command tests. Review and commit the selected changes, then
   merge through a PR.
   Verify the cross-platform authentication workflow against the isolated
   wheel, including the sketch regression from [#87](https://github.com/spkane/freecad-addon-robust-mcp-server/issues/87).

## Before tagging

Check that local `main` is clean and matches the reviewed `origin/main`.
Resolve any fetch warning before proceeding. The tag recipes can continue
with local state if a fetch fails. Check [Actions](https://github.com/spkane/freecad-addon-robust-mcp-server/actions)
for an active publication. Both workflows share the
`cam-component-publication` queue. A later pending run can displace another.

### Stable workbench release branch

Merge the reviewed `main` commit into `released` before tagging a stable
workbench. The complete trees must match, even if the commit IDs differ.
The manifest must point both the repository and README to `released`.
Update version and date for each published branch update.

From the reviewed `main` checkout, verify the remote tree and manifest.

```bash
git fetch --no-tags origin refs/heads/released:refs/remotes/origin/released
uv run python -m scripts.verify_released_workbench source
```

The workflow repeats the check before packaging and publication and compares
the ZIP contents with a package rebuilt from the tagged source. Keep
`released` unchanged throughout publication. Prereleases skip this branch
requirement.

### Server publication credentials

Verify separate Trusted Publisher registrations for `freecad-robust-mcp` on
PyPI and TestPyPI. Each must identify GitHub owner `spkane`, repository
`freecad-addon-robust-mcp-server`, workflow `mcp-server-release.yaml` and
the corresponding environment `pypi` or `testpypi`. The GitHub configuration
alone cannot establish registry-side settings. Check Docker Hub access via
`DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`. Use a fresh prerelease and
clean TestPyPI install to exercise the candidate workflow.

## Publish one component

The following commands **create and push an annotated tag after confirmation**.
Run just one from `main`. The workbench recipe also verifies the version in
the bridge and both manifest locations.

| Release          | Example                                   |
| ---------------- | ----------------------------------------- |
| Server candidate | `just release::tag-mcp-server 1.0.0-rc.1` |
| Stable server    | `just release::tag-mcp-server 1.0.0`      |
| Stable workbench | `just release::tag-workbench 1.0.0`       |

### CAM compatibility gate

Each workflow builds the other component from the same tagged commit for
testing. Only the tagged component is published. The shared
[CAM action](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/actions/test-cam-release/action.yml)
pairs the exact wheel and workbench ZIP and runs a real FreeCAD CAM job.
It also checks how the server reports an older pre-CAM workbench and
incompatible CAM interfaces. It tests the candidate wheel against each
supported ZIP and the candidate ZIP against each supported wheel pinned
in `cam-compatibility.toml`.

The gate compares the tagged inventory with current `main` and checks
published releases against their pinned assets. CI stages a GitHub draft
with a `cam-gate-v1.json` receipt binding the tag, asset name and SHA-256
to the tested wheel or ZIP. An unresolved draft or missing receipt can block
the next publication. Keep inventory and support policy unchanged during
publication. Repeated checks cannot lock the branch against concurrent merges.

Both workflows use the GitHub CLI to stage the tested assets, release notes
and CAM marker together on a draft. After the publication checks pass,
`gh release edit` publishes that draft without uploading the assets again.
Release builds avoid shared dependency and image caches. FreeCAD setup
verifies the downloaded AppImage before making it executable and extracting it.

### Publication order

- **[Server workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/workflows/mcp-server-release.yaml).**
  CI builds the wheel and source distribution once. It checks the normalized
  Python version and tests wheel installation on Ubuntu, macOS and Windows
  with Python 3.13.18. After the CAM gate it builds a Linux amd64/arm64
  image and tests the candidate digest against real FreeCAD on the native
  runner. Only that architecture receives this smoke test. After staging the
  draft, CI promotes the digest to `spkane/freecad-robust-mcp` under the version
  and `<version>-mcp-server` tags. Stable releases also update `latest`.
  It publishes Python distributions to PyPI for stable releases or TestPyPI
  for prereleases, then publishes the GitHub release. Server tags also
  trigger the separate [documentation workflow](mkdocs-guide.md#versioned-documentation).
- **[Workbench workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/workflows/mcp-workbench-release.yaml).**
  CI verifies source versions, packages and verifies the ZIP and tar.gz,
  runs the CAM gate, stages the draft and publishes the verified archives
  on GitHub after the applicable branch checks.

## Close the release

1. Check the workflow for your exact tag. Download the public artifacts,
   compare their versions and digests with the tested candidates, and verify
   the receipt. Check the server image digest separately. In a disposable
   environment install the exact Python package, using PyPI for dependencies
   if testing a TestPyPI candidate. Install the matching workbench archive
   into an isolated profile, pair and exercise a real tool via stdio and HTTP.
   Record versions, digests and FreeCAD and Python versions. Verify public
   Addon Manager discovery [separately](addon-manager-testing.md).
2. Review the automated inventory PR against current `main`. The job needs
   `contents: write`, `pull-requests: write` and permission for GitHub Actions
   to open PRs. Approve required workflow runs if prompted. Verify the exact
   asset name and digest before merging. If the PR is missing, follow the
   [recovery runbook](release-recovery.md#recovering-an-interrupted-cam-release).
3. Fetch the updated `main` before preparing any further tag. Every gated
   release, including prereleases, stays supported until a reviewed PR
   moves the tag to `retired_servers` or `retired_workbenches` with a reason.
   Treat retirement or an incompatible interface as an explicit policy change.
