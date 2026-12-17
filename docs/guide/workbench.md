# Robust MCP Bridge Workbench

The Robust MCP Bridge Workbench is a FreeCAD addon that provides the server-side connection point for the Robust MCP Server. It runs inside FreeCAD and exposes XML-RPC and JSON-RPC interfaces.

---

## Overview

The workbench provides:

- **Toolbar controls** for starting/stopping the MCP bridge
- **Status indicator** showing connection state
- **XML-RPC server** on port 9875 (default)
- **JSON-RPC socket server** on port 9876 (default)
- **Headless mode support** for automation and CI/CD

---

## Installation

The workbench is not yet in the public FreeCAD Addon Manager catalog. Follow
the [installation guide](../getting-started/installation.md) to install the
compatible 0.7.0 or later server and workbench releases, or use both
components from the same source checkout for development. The source installer
creates `Mod/RobustMCPBridge/freecad/RobustMCPBridge/` inside the
selected FreeCAD user profile. Release archives instead include their own
versioned package directory; follow the guide when using a compatible archive.

---

## GUI Mode Usage

### Starting the Bridge

1. Switch to the **MCP Bridge** workbench in FreeCAD
1. Click **Start Bridge** in the toolbar
1. Check the status indicator or startup output to confirm the bridge is running

In workbench 0.8.0 and later, the running status includes a Python
permissions warning. Older releases may show a different status message.

You'll see a confirmation message:

```text
MCP Bridge started!
  - XML-RPC: localhost:9875
  - Socket: localhost:9876
```

### Stopping the Bridge

Click **Stop Bridge** in the toolbar. The status indicator turns gray.

### Status Indicator

Starting with 0.8.1, the bridge updates only its dedicated indicator. Other
FreeCAD messages remain visible during updates and when the bridge stops.

Hover over the status indicator to see the installed bridge version, listener
status, and the permissions available to authorized clients. The running
warning remains visible without interrupting automation. It also appears when
the bridge is started without selecting the workbench.

| Color  | Status                                                       |
| ------ | ------------------------------------------------------------ |
| Amber  | Bridge running, accepting Python with the user's permissions |
| Gray   | Bridge stopped                                               |
| Yellow | Bridge starting                                              |
| Red    | Bridge error                                                 |

See the [security guide](security.md) for what pairing and the warning do and
do not protect against.

---

## Headless Mode Usage

The workbench includes a blocking bridge script for running in server mode (keeps FreeCAD running).

### Starting Headless Mode

**Linux:**

```bash
# Use FreeCADCmd instead if that is the executable installed on your system.
freecadcmd ~/.local/share/FreeCAD/v1-1/Mod/RobustMCPBridge/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py
```

**macOS:**

```bash
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd \
    ~/Library/Application\ Support/FreeCAD/v1-1/Mod/RobustMCPBridge/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py
```

**Using just commands (from source):**

```bash
just freecad::run-headless
```

The paths above are FreeCAD 1.1 examples for a source installation. Use the
active FreeCAD profile’s `Mod` directory; in FreeCAD’s Python console, print
`App.getUserAppDataDir()` to find its user data directory. For a release
archive, use its extracted package directory instead of `RobustMCPBridge`.

### Headless Output

```text
FreeCAD version: 1.0.0
============================================================
MCP Bridge started in headless mode!
  - XML-RPC: localhost:9875
  - Socket: localhost:9876

Note: Screenshot and view features are not available in headless mode.
Press Ctrl+C to stop.
============================================================
```

---

## Features Available by Mode

| Feature                  | GUI Mode | Headless Mode |
| ------------------------ | -------- | ------------- |
| Object creation          | Yes      | Yes           |
| Boolean operations       | Yes      | Yes           |
| Export (STEP, STL, etc.) | Yes      | See below     |
| MCP macro execution      | Socket   | **No**        |
| Document management      | Yes      | See below     |
| Screenshots              | Yes      | **No**        |
| Object colors            | Yes      | **No**        |
| Object visibility        | Yes      | **No**        |
| Camera/view control      | Yes      | **No**        |
| Interactive selection    | Yes      | **No**        |

MCP macro execution also requires unsafe tools to be enabled and is reviewed
in FreeCAD by default. See [macro review](security.md#macro-review-and-saved-versions).

In headless mode, supported file operations, including opening, saving, and
exporting documents, require `FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS=true`.
This explicit override bypasses local file review; other document operations do
not require it. See the [security guide](security.md) for coverage and limitations.

!!! info "GUI-Only Features"
When a GUI-only feature is requested in headless mode, the Robust MCP Server returns a structured error response instead of crashing: `{"success": false, "error": "GUI not available - screenshots cannot be captured in headless mode"}`

---

## Configuration

### Workbench Preferences (FreeCAD Side)

The workbench has its own preferences that control how the bridge runs inside FreeCAD. Access them via:

- **Edit → Preferences → Robust MCP Bridge** (in FreeCAD's main Preferences dialog)
- **Robust MCP Bridge → MCP Bridge Preferences...** (from the workbench menu)

| Setting                          | Description                                       | Default  |
| -------------------------------- | ------------------------------------------------- | -------- |
| Auto-start bridge (GUI)          | Start the bridge when the FreeCAD GUI launches    | Disabled |
| Auto-start in console FreeCAD    | Start the bridge in long-running console sessions | Disabled |
| Also auto-start in batch runs    | Allow console auto-start for scripts and commands | Disabled |
| Show status indicator            | Display status in FreeCAD's status bar            | Enabled  |
| XML-RPC Port                     | Port for XML-RPC connections                      | 9875     |
| Socket Port                      | Port for JSON-RPC socket connections              | 9876     |

Console and GUI auto-start are independent. Batch auto-start additionally
requires console auto-start, and can cause short-lived jobs to compete for the
same ports. Unknown command-line options are treated as batch invocations.
Pair the bridge before enabling either auto-start option; see
[Configuration](../getting-started/configuration.md).

!!! note "Port Configuration"
    If you change the ports in the workbench preferences while the bridge is running, it will automatically restart with the new configuration.

### MCP Server Configuration (Client Side)

The external Robust MCP Server (used by Claude Code, etc.) is configured separately using environment variables. **These must match the workbench ports:**

| Environment Variable  | Description                                    | Default     |
| --------------------- | ---------------------------------------------- | ----------- |
| `FREECAD_MODE`        | Connection mode: `xmlrpc`, `socket`, `embedded`| `socket`    |
| `FREECAD_XMLRPC_PORT` | XML-RPC server port                            | 9875        |
| `FREECAD_SOCKET_PORT` | JSON-RPC socket server port                    | 9876        |
| `FREECAD_SOCKET_HOST` | Socket/XML-RPC server hostname                 | `localhost` |

Example MCP client configuration with custom ports:

```json
{
  "mcpServers": {
    "freecad": {
      "command": "freecad-mcp",
      "env": {
        "FREECAD_MODE": "xmlrpc",
        "FREECAD_XMLRPC_PORT": "9877"
      }
    }
  }
}
```

!!! info "Choosing a Connection Mode"
    - **`xmlrpc`**: Connects via XML-RPC. Local file and code review are unavailable.
    - **`socket`** (recommended): Connects via JSON-RPC and supports local review in GUI mode.
    - **`embedded`**: Direct Python import of FreeCAD (Linux only). Does not require the workbench but crashes on macOS due to library linking issues. Not recommended for production use.

!!! warning "Port Matching Required"
    The ports configured in the MCP Server (via environment variables) **must match** the ports configured in the FreeCAD workbench preferences. If they don't match, the server won't be able to connect to FreeCAD.

---

## Architecture

```text
┌─────────────────────────────────────────────────────────────┐
│                    FreeCAD (GUI or Headless)                │
│  ┌───────────────────────────────────────────────────────┐  │
│  │           Robust MCP Bridge Workbench/Plugin          │  │
│  │  ┌─────────────────┐  ┌─────────────────┐             │  │
│  │  │ XML-RPC Server  │  │ Socket Server   │             │  │
│  │  │   (port 9875)   │  │   (port 9876)   │             │  │
│  │  └────────┬────────┘  └────────┬────────┘             │  │
│  │           │                    │                       │  │
│  │           └────────┬───────────┘                       │  │
│  │                    │                                   │  │
│  │           ┌────────▼────────┐                          │  │
│  │           │ FreecadMCPPlugin│                          │  │
│  │           │ (Thread-safe    │                          │  │
│  │           │  queue system)  │                          │  │
│  │           └────────┬────────┘                          │  │
│  │                    │                                   │  │
│  │           ┌────────▼────────┐                          │  │
│  │           │ FreeCAD Python  │                          │  │
│  │           │     Console     │                          │  │
│  │           └─────────────────┘                          │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                           ▲
                           │ Network (localhost)
                           ▼
┌─────────────────────────────────────────────────────────────┐
│           FreeCAD Robust MCP Server (External Process)      │
└─────────────────────────────────────────────────────────────┘
```

The workbench uses a **queue-based thread safety system** to ensure FreeCAD operations run on the main GUI thread, preventing crashes from thread-unsafe operations. It selects the PySide binding that matches FreeCAD's active Qt major version. When the host version cannot be detected, it prefers PySide6 and falls back to PySide2. It never falls back across a known Qt major version because Qt 5 and Qt 6 cannot safely share a process. If a GUI session cannot load its matching Qt binding, the bridge refuses to start instead of moving GUI work to a background thread. Genuine headless sessions continue to use the background queue processor.

---

## Troubleshooting

### Bridge Won't Start

**Problem:** Clicking "Start Bridge" does nothing or shows an error.

**Solution:**

1. Check the FreeCAD Python console for error messages
1. Ensure no other process is using ports 9875/9876
1. Try restarting FreeCAD

If the console reports that FreeCAD's matching PySide binding could not be loaded, verify that the FreeCAD installation includes its expected Qt binding. This is a FreeCAD runtime problem; do not install PySide separately with `pip`, because its Qt and Python ABI may not match FreeCAD.

### Connection Refused from Robust MCP Server

**Problem:** Robust MCP Server reports "Connection refused"

**Solution:**

1. Verify the bridge is running using its status indicator or startup output
1. Check that ports match between workbench and Robust MCP Server config
1. On Docker Desktop, verify that `FREECAD_SOCKET_HOST` is set to
   `host.docker.internal`
1. On Docker Engine for Linux, run the MCP server directly on the host; its
   container gateway cannot reach the bridge's loopback-only listener

Do not rebind the bridge to `0.0.0.0` to resolve this error. The bridge accepts
Python execution from paired clients, so non-loopback access is unsafe until
protected remote transport is implemented.

### Headless Mode Hangs

**Problem:** `FreeCADCmd` with headless server never outputs anything

**Solution:**

1. Ensure you're using `FreeCADCmd` (not `freecad`)
1. Check the script path is correct
1. Try running with `-c "print('test')"` first to verify FreeCAD works

---

## Macro Tools

The MCP server provides tools for working with FreeCAD macros. See [Macros](macros.md) for details on using macro tools.
