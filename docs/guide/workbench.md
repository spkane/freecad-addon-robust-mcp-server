# Robust MCP Bridge workbench

Use this guide to start and stop the bridge, inspect its listeners, change
FreeCAD preferences and run a headless session. First
[install and pair the components](../getting-started/installation.md).
The [server configuration](../getting-started/configuration.md) lives in
the assistant's environment.

## GUI mode usage

### Starting the bridge

Select **Robust MCP Bridge** in the FreeCAD workbench selector. Use **Start MCP
Bridge** in the toolbar or workbench menu. Open **View → Panels → Report view**
to see startup messages. With both default listeners available, expect these
lines.

```text
MCP Bridge started!
  - XML-RPC: running (localhost:9875)
  - JSON-RPC: running (localhost:9876)
```

Use **MCP Bridge Status** to print the current instance ID, listener states,
ports, errors and processed request count when running.

### Status indicator

Hover over the indicator for the bridge version and per-listener details.
The running warning remains visible even if you disable the general status
indicator or switch workbenches. Since 0.8.1 the bridge updates its own
widget, leaving unrelated FreeCAD messages visible.

| State                         | Meaning                                                                                  |
| ----------------------------- | ---------------------------------------------------------------------------------------- |
| Starting (orange)             | Check listener status once startup finishes.                                             |
| Full user permissions (amber) | Authorized clients can execute Python. The indicator also reports local review bypasses. |
| Partial                       | One listener failed. Check which one is available before connecting.                     |
| Error (red)                   | Read the failure message in Report view.                                                 |
| Stopped (gray)                | The bridge is inactive.                                                                  |

A running listener does not imply that an assistant is connected. The
status indicator cannot see an external server's file-review override.
See [security and local review](security.md).

### Stopping the bridge

Select **Stop MCP Bridge**. Stopping clears temporary review bypasses.
It preserves pairing and saved macro approvals. Inspect document state
if a request was in progress before reconnecting.

## Workbench preferences

Open FreeCAD's **Preferences → Robust MCP Bridge** for all settings.
Use **Robust MCP Bridge → MCP Bridge Preferences...** for a smaller dialog
with startup, display, ports and current status.

| Setting                                                 | Default | Effect                                                                           |
| ------------------------------------------------------- | ------- | -------------------------------------------------------------------------------- |
| Auto-start bridge when FreeCAD GUI launches             | Off     | Starts after the GUI is ready.                                                   |
| Auto-start in console FreeCAD                           | Off     | Starts in long-running console sessions.                                         |
| Also auto-start in console batch runs                   | Off     | Requires console auto-start. Short jobs can contend for ports.                   |
| Show status indicator in status bar                     | On      | Controls the general indicator. The running permissions warning remains visible. |
| Review supported MCP Python requests in FreeCAD         | On      | Covers optional Python tools.                                                    |
| Review supported MCP file operations in FreeCAD         | On      | Covers supported file targets.                                                   |
| Offer a time-limited review bypass in the review dialog | Off     | Adds an optional bypass choice to supported reviews.                             |
| Saved macro approvals                                   | Empty   | Inspect or remove exact-version approvals.                                       |
| XML-RPC Port                                            | 9875    | Sets the loopback XML-RPC listener.                                              |
| Socket Port                                             | 9876    | Sets the loopback JSON-RPC listener.                                             |

GUI and console auto-start are independent. Unknown command-line options
count as batch invocations. Pair before enabling auto-start.

**Restart the bridge** after changing review or port settings in FreeCAD's
main Preferences dialog. The smaller workbench dialog restarts a running
bridge when ports change. Choose distinct ports from 1024 to 65535, update
the matching [server port](../getting-started/configuration.md#connection-modes)
and reconnect the assistant. Removing a [saved macro approval](security.md#macro-review-and-saved-versions)
takes effect immediately.

## Headless mode usage

### Starting headless mode

Use the console executable with the blocking bridge script. It keeps
FreeCAD running until you press **Ctrl+C**. The script uses
`FREECAD_SOCKET_PORT` and `FREECAD_XMLRPC_PORT` from the FreeCAD process
environment when starting its own listeners.

These examples assume a FreeCAD 1.1 source installation. Use the actual
[profile and package folder](../getting-started/installation.md#manual-installation-from-a-release-archive)
for your installation. An extracted release archive has a versioned
package folder in place of the first `RobustMCPBridge`.

On Linux, use `freecadcmd` or `FreeCADCmd` as installed.

```bash
freecadcmd ~/.local/share/FreeCAD/v1-1/Mod/RobustMCPBridge/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py
```

On macOS, use the console executable from the app bundle.

```bash
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd \
  "$HOME/Library/Application Support/FreeCAD/v1-1/Mod/RobustMCPBridge/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py"
```

From a development checkout, use `just freecad::run-headless` or
`just freecad::run-headless-custom /path/to/FreeCADCmd`. For an interactive
GUI session, use `just freecad::run-gui`. These recipes use bridge scripts
from the checkout.

Check the terminal for **MCP Bridge started in headless mode!** and the
listener states. Test the [chosen connection](connection-modes.md#test-a-listener)
from a second terminal.

## Features available by mode

| Capability                                                  | GUI                       | Headless bridge                        |
| ----------------------------------------------------------- | ------------------------- | -------------------------------------- |
| Create and inspect documents, model solids, apply booleans  | Yes                       | Yes                                    |
| Screenshots, colors, visibility, camera controls, selection | Yes                       | Unavailable                            |
| Open, save, import and export through reviewed tools        | Socket for local review   | Requires explicit file-review override |
| Run Python or macros through optional MCP tools             | Socket with tools enabled | Unavailable                            |

The file-review override `FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS=true`
applies to **all** supported file operations on that server. It bypasses the
local file dialog and does not enable reviewed code execution. Read the
[review rules](security.md#tools-files-and-approvals) before using automation.

## Troubleshooting

### Bridge won't start

Check Report view for pairing and startup errors. If FreeCAD cannot load
the PySide binding matching its Qt major version, repair the FreeCAD
installation. Installing a separate PySide with pip can introduce an
incompatible Qt or Python runtime. The bridge refuses to move GUI work to a
background thread when the matching binding is unavailable.

### Connection Refused from Robust MCP Server

1. Check **MCP Bridge Status** and the selected port. A conflict can leave the
   other listener active. Identify the process holding the port or change
   both the workbench and server port settings.
2. For Docker Desktop, check the [networking limitations](../getting-started/configuration.md#docker-desktop-configuration)
   and pairing credential. On Linux with Docker Engine, run the MCP server directly on the host.
3. Do not rebind the bridge to `0.0.0.0` or a non-loopback address.
   Check the [server diagnostics](connection-modes.md#troubleshooting)
   if the listener is running.

### Headless mode hangs

A running blocking script waits for requests. If there is no startup
message, check the console executable and script location. Verify that
the console can run a simple command such as `FreeCADCmd -c "print('test')"`
before troubleshooting the bridge.
