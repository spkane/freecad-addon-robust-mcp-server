# Robust MCP Bridge Workbench Release Notes

This history tracks workbench releases and their compatibility with the
server. See the [suite changelog](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/CHANGELOG.md)
for coordinated upgrades.

## Version 0.8.2 (2026-12-24)

### Fixed

- `cam_simulate` and path summaries share motion handling across operations.
  Full circles and helices retain the programmed coordinates even when
  FreeCAD rounds the simulated position. Arcs support signed radii, center
  words, multiple turns and all three principal planes. Bounds include arc
  extrema. Invalid geometry produces an inspection warning and stops simulation.
- Leading zeros, omitted axes, incremental moves and repeated vertical drilling
  cycles now work consistently. G98 returns to the initial height or R if
  higher. G99 returns to R. Low XY rapid warnings use known heights.
- Simulating a selection restores each operation's original starting position
  and modes, including across gaps. Skipped operations leave stock intact.
  The simulation includes the cutter footprint at the start of a feed move.
- `cam_simulate` measures removal against uncut voxels and returns serializable
  gouge locations. The model check reports its tolerance (1.25 voxels),
  excludes surfaces outside stock, samples overlapping models once and marks
  results `inconclusive` when no points can be checked.

Thanks to [@kkunzelm](https://github.com/kkunzelm) for the original fixes and
regression cases in [#305](https://github.com/spkane/freecad-addon-robust-mcp-server/pull/305).

Update **Robust MCP Bridge** in FreeCAD's Addon Manager and restart FreeCAD.
Use server 0.8.2 for the matching tool descriptions and clearer failure reports.
Existing pairing credentials remain valid. The simulation is a three-axis
estimate and cannot verify machine or holder clearance.

## Version 0.8.1 (2026-12-16)

### Fixed

- The bridge now updates only its dedicated warning widget. FreeCAD and other
  workbenches retain their status messages during refresh and shutdown.
  Listener state, client permissions and review bypasses remain visible.
- Malformed UTF-8 or JSON in a socket frame or authenticated request closes
  that connection without sending repeated parse errors. Other clients can
  continue working. Existing pairing credentials remain valid.

## Version 0.8.0 (2026-11-23)

Use with Robust MCP Server 0.8.0 for the file-review workflow. Existing paired
credentials remain valid. The bridge executes with the FreeCAD user's full
permissions and is not a sandbox.
Review applies to supported operations through the MCP server; a paired client
can communicate directly with the bridge and bypass these prompts. Pair only
clients you trust.

### Added

- Local GUI review of unsafe Python and macro execution, including the code,
  macro contents, and explicit allow or deny. Users may configure review and
  opt into a time-limited bypass; exact macro versions may also be approved.
- Local review of supported file operations, showing the operation, requested
  and resolved paths, target details, and generated code. A target is checked
  again before dispatch, but this is not an atomic filesystem operation.
- A persistent bridge status indicator and warnings about client permissions
  and review overrides.

### Changed

- XML-RPC validates loopback Host and Origin headers. Temporary screenshot and
  CAM artifacts use private per-user directories where supported.
- Review requires an authenticated socket connection to a GUI workbench;
  explicit overrides are available for unattended workflows.

### Fixed

- Reclaim unclaimed document reservations when their capture connection closes.
  A queued review takes ownership of its reservation and renews its expiry.
  Pending reviews are cancelled if their own connection closes.

See the [coordinated changelog since 0.7.0](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/src/freecad_mcp/RELEASE_NOTES.md#version-080-2026-11-23)
for server changes and the full release comparisons.

## Version 0.7.2 (2026-11-07)

### Changed

- Workbench command identifiers now use the `RobustMCPBridge_` prefix to avoid
  collisions with other addons. Custom shortcuts using the old command names
  must be configured again. Startup no longer logs routine messages when the
  bridge is disabled.
- Direct-launch bridge scripts use a private package for their imports, avoiding
  generic module names and modifications to the global Python import path.

## Version 0.7.1 (2026-11-06)

### Fixed

- The workbench manifest now points to the dedicated `released` branch for
  Addon Manager installation and updates. Stable release archives are checked
  against the same source as that branch before publication.

## Version 0.7.0 (2026-11-06)

Update the workbench and MCP server together. Pair the bridge before connecting;
an existing pairing credential can be retained. FreeCAD 1.0.2 is the minimum
supported version, and FreeCAD 1.1.4 or later is recommended for security.

### Added

- Paired, authenticated loopback bridge access and a versioned CAM runtime for
  compatible MCP servers.
- Packaged release archives with license and attribution information. The
  workbench is not yet listed in the public FreeCAD Addon Manager.

### Changed

- Prefer FreeCAD's neutral Qt wrapper on supported Qt5 and Qt6 builds, with
  compatible binding fallbacks. The status tooltip reports the bridge version.
- Bridge execution uses the FreeCAD user's permissions. Pairing does not isolate
  programs running as that same user.

### Fixed

- Clear pairing instructions and listener startup errors, including independent
  recovery when one bridge port is occupied.
- GUI startup and shutdown, Qt timer ownership, and execution timeout handling.

## Version 0.7.0-rc.5 (2026-11-03)

### Changed

- **Bridge version**: The status bar tooltip shows the installed workbench
  version in each bridge state.
- **Installation guidance**: Workbench documentation and headless startup
  examples clarify the archive layout and version-specific FreeCAD profiles.

This candidate is tested against the compatible server candidates listed in
the CAM compatibility inventory; a new server candidate is not required.

## Version 0.7.0-rc.4 (2026-11-01)

### Changed

- **FreeCAD Qt compatibility**: Prefer FreeCAD’s neutral PySide wrapper on Qt5
  and Qt6. If the wrapper lacks a module, fallback uses the detected host
  binding. If the host Qt version cannot be detected, it tries PySide6 and
  then PySide2, so the selected binding may not match the host.

## Version 0.7.0-rc.3 (2026-11-01)

### Added

- **CAM interface**: A versioned, allowlisted CAM dispatcher provides the
  FreeCAD-side implementation for compatible MCP server CAM tools.

### Fixed

- **Bridge listener startup**: An occupied JSON-RPC or XML-RPC port no longer
  disables the other listener. The bridge reports the affected port and recovery
  steps, and fails cleanly if neither listener can start.

## Version 0.7.0-rc.1 (2026-10-29)

This candidate pairs with the `0.7.0-rc.1` MCP server. The bridge executes
FreeCAD operations with the permissions of the FreeCAD user; pairing protects
against unauthenticated local clients but does not isolate malicious programs
running as the same user.

### Added

- **Authenticated pairing**: XML-RPC and socket bridge access requires a
  paired client credential, and the bridge listens on loopback.
- **Release packaging**: ZIP and tarball archives share the installable
  workbench layout and include the applicable licenses and notices.

### Changed

- **FreeCAD compatibility CI**: GUI integration now runs in parallel against the final Qt5/PySide2 release, the latest stable Qt6/PySide6 release, and a non-blocking latest-weekly Qt6 canary.

### Fixed

- **Installed imports and shutdown**: The workbench uses package-relative
  imports, starts safely in headless mode, and releases its owned Qt timers on
  the correct thread during shutdown.
- **Execution timeout propagation**: XML-RPC and socket requests now receive the
  caller's effective timeout, while one-argument XML-RPC clients retain the
  30-second default. Requests that time out before execution are removed from
  the queue; already-running FreeCAD code reports that it may continue.
- **Qt binding selection**: The bridge now selects PySide6 for Qt 6 FreeCAD builds and PySide2 for Qt 5 builds, prefers PySide6 only when the host version cannot be detected, and refuses unsafe cross-major fallback.
- **GUI thread safety during startup**: A GUI bridge now refuses to start if neither supported Qt binding can provide the main-thread queue timer. Background queue processing remains limited to genuine headless sessions.

## Version 0.6.2 (2026-01-18)

This release fixes some auto-start issues and improves the overall startup experience across all supported modes.

### Added

- No new features in this release.

### Changed

- **Repository restructured**: This addon now focuses solely on the MCP Bridge Workbench. Standalone macros have been moved to dedicated repositories for independent release cycles.
- **Cleaner startup messages**: Removed duplicate success messages when bridge auto-starts.

### Fixed

- **Auto-start not working at FreeCAD startup**: Fixed bug where auto-start only worked when manually selecting the workbench. For FreeCAD workbench addons, `Init.py` does NOT run at startup - only `InitGui.py` module-level code runs. Auto-start logic has been moved to `InitGui.py`.
- **Status bar not appearing after auto-start**: The status bar widget now syncs immediately after the bridge starts, instead of on a timer that ran before the bridge was ready.
- **Integration test crashes**: Fixed race condition where the bridge could start before `FreeCAD.GuiUp` was `True`, causing Qt operations to run on a background thread and crash FreeCAD. Auto-start is now deferred with `QTimer.singleShot()` to allow the GUI to stabilize.

### Note

The standalone macros (Cut Object for Magnets and Multi Export) are now maintained in separate repositories:

- [freecad-macro-cut-for-magnets](https://github.com/spkane/freecad-macro-cut-for-magnets)
- [freecad-macro-3d-print-multi-export](https://github.com/spkane/freecad-macro-3d-print-multi-export)

Each macro can now be installed independently via the FreeCAD Addon Manager.

## Version 0.6.1 (2026-01-12)

Release notes for changes between v0.5.0-beta and v0.6.1.

### Major Change: Macro to Workbench

The MCP Bridge has been completely rewritten from a simple macro (`Start MCP Bridge`) to a full **FreeCAD Workbench**. This provides:

- Native FreeCAD Addon Manager installation
- Integrated toolbar with start/stop/status controls
- Preferences panel for configuration
- Real-time status widget showing connection state
- Proper lifecycle management with FreeCAD

### Added

- **FreeCAD Workbench**: Full workbench with toolbar, icons, and menus
- **Addon Manager support**: Install directly from FreeCAD's Addon Manager
- **Preferences panel**: Configure ports, auto-start, and logging from Edit > Preferences
- **Status widget**: Real-time display of bridge status, connected clients, and uptime
- **Auto-start option**: Optionally start the bridge automatically when FreeCAD launches
- **Start/Stop commands**: Toolbar buttons and menu items to control the bridge
- **Custom icons**: Professional SVG icons for all commands and status indicators
- **GUI mode support**: Full integration with FreeCAD's 3D view for screenshots
- **Headless mode support**: Works with `freecadcmd` for automation pipelines

### Changed

- **Architecture**: Complete rewrite from single macro to modular workbench structure
- **Server code**: Bridge server now lives in `freecad_mcp_bridge/` package within the addon
- **Configuration**: Settings now stored in FreeCAD's preference system instead of environment variables
- **Startup behavior**: Bridge waits for GUI initialization before starting (prevents crashes)

### Fixed

- **GUI crash on macOS**: Fixed race condition where bridge started before Qt event loop was ready
- **Thread safety**: All FreeCAD operations now execute on the main thread via queue processor
- **Startup timeout**: Increased GUI wait timeout to 60 seconds for slow FreeCAD startups
- **Clean shutdown**: Proper cleanup of servers and threads when FreeCAD exits

### Removed

- **Start MCP Bridge macro**: Replaced by the workbench (macro no longer needed)

### Installation

**Via FreeCAD Addon Manager (Recommended):**

1. Open FreeCAD
2. Go to Tools > Addon Manager
3. Search for "Robust MCP Bridge"
4. Click Install
5. Restart FreeCAD

**Manual Installation:**

For current installation instructions, including finding the active profile,
see the [installation guide](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/getting-started/installation/).
Historical unversioned profile examples from this release:

- **macOS**: `~/Library/Application Support/FreeCAD/Mod/`
- **Linux**: `~/.local/share/FreeCAD/Mod/`
- **Windows**: `%APPDATA%/FreeCAD/Mod/`

### Upgrade Notes

- **Uninstall the old macro**: If you had `StartMCPBridge.FCMacro`, you can delete it
- **Auto-start disabled by default**: Enable in Preferences if you want the bridge to start automatically
- **Same ports**: Default ports remain 9875 (XML-RPC) and 9876 (JSON-RPC Socket)
