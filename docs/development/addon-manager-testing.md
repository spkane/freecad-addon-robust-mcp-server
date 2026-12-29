# Testing Addon Manager installation and updates

Use this procedure to verify public catalog discovery, exercise installation
and upgrades through FreeCAD's GUI, or reproduce the automated lifecycle test.
For a normal install, use the [installation guide](../getting-started/installation.md).
Archived release packages have a [separate verification process](releasing.md#close-the-release).

Use a disposable OS account or VM for pairing. **A separate FreeCAD profile
does not isolate account credentials.** Keep lifecycle tests away from your
normal profile and credentials. Install Git and the FreeCAD version under
test. Include the [supported GUI matrix](contributing.md#freecad-compatibility-and-security)
and use only trusted fixtures.

## Choose the source

### Public catalog

Use a clean profile without custom repositories. Refresh the standard
catalog, search for **FreeCAD Robust MCP Bridge** and record the version
offered. If the entry is missing, record the catalog and refresh details.
A custom repository test cannot establish public visibility.

### Custom repository

Use this path to exercise the installer independently of catalog discovery.
From a development checkout, run `just freecad::addon-test-start`.
Set `FREECAD_ADDON_GUI_COMMAND` to choose a different GUI executable.
The helper launches FreeCAD in the background and reports the profile and
log locations. It refuses a second launch while the previous instance is open.
Close FreeCAD and rerun the same command to restart with the same profile.

For manual setup without the helper, open **Edit → Preferences → Addon Manager**
(on macOS, use the application menu for Preferences). Under **Custom
repositories**, add `https://github.com/spkane/freecad-addon-robust-mcp-server`
with branch `main`.

The helper requests `main` only. FreeCAD 1.0.2 can substitute the branch in
`package.xml`, which currently specifies `released`. Verify the actual
installed commit before attributing any result to a particular revision.
To test another ref, configure a separate test repository manually whose
manifest names that repository and ref. Record any metadata changes that
distinguish it from the release artifact.

## Manual lifecycle checks

1. Open **Tools → Addon Manager** and install **FreeCAD Robust MCP Bridge**.
   Restart. Verify a single workbench entry, available commands and no
   unexpected errors in Report view. Check the profile's `Mod` directory
   for duplicate copies.
2. Install a matching server and pair it with the disposable account.
   Verify that listeners stay stopped until explicitly started or auto-start
   is enabled. Start the bridge, exercise a basic MCP operation, then stop
   it and confirm the listeners close.
3. For upgrade coverage, install a prior release and use the Addon Manager
   update flow. Restart and verify the expected version, metadata,
   behavior and single installation directory.
4. Disable the workbench, restart and check that it stays unloaded. Re-enable
   it and restart. Uninstall and restart again. Confirm the workbench is
   absent, listeners are stopped and unrelated addons, data and separately
   managed credentials remain intact.
5. Reinstall and repeat the startup and pairing checks. Record the OS,
   FreeCAD and Addon Manager versions, installation source, actual ref,
   observed results and sanitized Report view messages for each run.
   Repeat on macOS, Windows and Linux.

After a helper-based run, close FreeCAD and use
`just freecad::addon-test-clean`. It removes only its own profile. A small
coordination lock file remains in the temporary directory to prevent races
between startup and cleanup. Handle account credentials separately.

## Public catalog release check

Run the [cross-platform workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/test-auth-platforms.yaml)
with **public_catalog** enabled on a trusted ref. Use disposable runners.
The check downloads and runs code from the public catalog and PyPI.

```bash
gh workflow run test-auth-platforms.yaml --ref main -f public_catalog=true
```

Each runner starts FreeCAD with two separate profiles. One starts empty.
The other loads a copy of the previous workbench tag under
`Mod/RobustMCPBridge` before refreshing the catalog. The Addon Manager
must report an available update for that installation. Neither profile
has a custom repository.

The test uses FreeCAD's catalog worker to select the compatible entry by
ID, checks the display name, repository and branch, then passes that entry
to the default installer. After restarting FreeCAD it checks workbench
commands, pairs the PyPI server and uses MCP over stdio with the socket
bridge to create, read back and close an unsaved document. The job log
records the catalog digest, archive URL, FreeCAD, Qt and release versions.
Use the manual checks above for search filters and graphical controls.

When testing a new release, update the PyPI pin in the workflow and the
previous tag in `tests/addon_manager/test_lifecycle.py`. The checkout's
`package.xml` supplies the expected version for both released components.
Record any catalog lag before retrying. A successful fixture run cannot
establish public availability.

### Release 0.8.2

On 2026-12-29 UTC the [public catalog run](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/runs/52479981409)
passed on Ubuntu 26.04, macOS 15.8.3 (Apple silicon) and Windows Server
2025 with FreeCAD 1.1.4 and Qt 6.8.3.
The [bundled Addon Manager](https://github.com/FreeCAD/AddonManager/blob/937b6877239dc78ef59eeefe8099e5f14243eda1/package.xml)
was 2026.2.19. The fresh catalog offered **FreeCAD Robust MCP Bridge**
0.8.2 as `RobustMCPBridge` on `released`. Both a clean installation and
an update from 0.8.1 loaded after restart and completed the document
check with the 0.8.2 PyPI server.

The [catalog](https://addons.freecad.org/addon_catalog_cache.zip) refresh
returned SHA-256 `243aa369bc84c61bfc1039850d873568d2ef3de1b9ac87be2f730e4e8ce66fea`.
The cached ZIP's `package.xml` and all 38 files under `freecad/` matched
[the released commit](https://github.com/spkane/freecad-addon-robust-mcp-server/tree/6fdac9b16df8c2f5a65cba73a96aac637171cfc9)
byte for byte in a separate comparison. Both downloads change over time.

## Automated lifecycle test

The Linux GUI matrix runs `tests/addon_manager/test_lifecycle.py` in
isolated containers. The test uses FreeCAD's Addon Manager installer and
addon operations with a Git fixture, a previous release and the current
checkout. It checks restarts, manifest, discovery, listener state, pairing,
update, disable, enable, uninstall, reinstall and preservation of unrelated
data. It does not exercise the graphical controls or the public catalog.

The [cross-platform workflow](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/.github/workflows/test-auth-platforms.yaml)
also runs the lifecycle test on disposable native macOS and Windows runners.
The earlier FreeCAD 1.1.4 runs passed on both. For a local reproduction use
a disposable account or VM, the project dependencies and a FreeCAD GUI.

- Set `FREECAD_ADDON_GUI_COMMAND` to the executable and
  `FREECAD_ADDON_LIFECYCLE_DISPOSABLE=1`. The test refuses a data directory
  outside its disposable profile.
- On Windows also set `FREECAD_ADDON_DISPOSABLE_WINDOWS=1`. The test uses
  offscreen Qt, refuses to replace an existing bridge credential and removes
  the credential it creates. Prefer the isolated GUI container on Linux.
- Run `uv run pytest tests/addon_manager/test_lifecycle.py -v`.
