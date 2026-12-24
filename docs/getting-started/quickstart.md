# Quick Start

Install the server and FreeCAD workbench, pair them once, and connect your AI
assistant. No source checkout or developer tools are required.

> **Compatibility:** Install both the server and workbench at version 0.7.0
> or later. Older 0.6.x releases do not support bridge pairing. Install both
> components at 0.8.1 for the local file-review workflow.

## What you need

- FreeCAD 1.1.4 or newer is recommended for security.
- An MCP-compatible assistant, such as Codex or Claude Desktop.
- Internet access to install the server and download the workbench.

The MCP server runs on the same computer and user account as FreeCAD. Install
and run software only from sources you trust: the bridge lets your assistant
execute Python with your FreeCAD user's permissions.

## 1. Install the MCP server

Use pip to install the server in a dedicated Python environment. Open Terminal
on macOS/Linux or PowerShell on Windows. The examples use Python 3.11;
substitute an installed Python 3.11 or newer if needed.

On macOS or Linux:

```bash
python3.11 -m venv "$HOME/.freecad-robust-mcp"
"$HOME/.freecad-robust-mcp/bin/python" -m pip install --upgrade freecad-robust-mcp
echo "$HOME/.freecad-robust-mcp/bin/freecad-mcp"
```

In Windows PowerShell:

```powershell
py -3.11 -m venv "$HOME\.freecad-robust-mcp"
& "$HOME\.freecad-robust-mcp\Scripts\python.exe" -m pip install --upgrade freecad-robust-mcp
Join-Path $HOME '.freecad-robust-mcp\Scripts\freecad-mcp.exe'
```

Copy the executable path printed by the final command for pairing and assistant
configuration below. For other installation methods, including `uv` and release
candidates, see the [installation guide](installation.md).

## 2. Install the FreeCAD workbench

1. In FreeCAD, open **Tools > Addon Manager** and search for **Robust MCP Bridge**.
2. Select it and install it.
3. If you previously installed the bridge manually, quit FreeCAD and remove the old copy from
   the active FreeCAD profile so that FreeCAD does not load two copies. For
   profile locations and manual installation, see the
   [installation guide](installation.md#manual-installation-from-a-release-archive).
4. Restart FreeCAD.

When updating, use the Addon Manager to update the bridge and update the server
using the pip command above in the same environment. Restart FreeCAD and reconnect your assistant. Keep both components on
compatible releases; your existing pairing normally remains in place. See the
[installation guide](installation.md) for other installation methods.

## 3. Pair and start the bridge

If you already paired this user account, keep the existing credential and skip
this step. Otherwise, run the installed executable with `--pair-bridge` in a
terminal on the same computer and user account that runs FreeCAD:

On macOS or Linux:

```bash
"$HOME/.freecad-robust-mcp/bin/freecad-mcp" --pair-bridge
```

In Windows PowerShell:

```powershell
& "$HOME\.freecad-robust-mcp\Scripts\freecad-mcp.exe" --pair-bridge
```

Open FreeCAD, select **Robust MCP Bridge** from the workbench selector, and
click **Start MCP Bridge**. If it is already running, leave it running. Pairing
is shared by compatible workbench installations under your user account.

The bridge cannot start until pairing is complete. See [pairing and security
settings](configuration.md#pairing-the-freecad-bridge) for troubleshooting.

## 4. Connect your assistant

Configure your assistant to launch `freecad-mcp` over **stdio**. If the app
cannot find the command, specify the full executable path printed during
installation. On Windows the executable is `freecad-mcp.exe`. Restart or
reconnect the assistant after changing its settings.

Choose your assistant below. Replace `/absolute/path/to/freecad-mcp` with the
actual executable path; quote paths containing spaces. On Windows, use the path
to `freecad-mcp.exe`.

### Codex Desktop or Codex CLI

Both use `~/.codex/config.toml`. Add the following entry, keeping any other
servers already in the file:

```toml
[mcp_servers.freecad]
command = "/absolute/path/to/freecad-mcp"
```

On Windows, use forward slashes or escaped backslashes in the TOML string.
Alternatively, the Codex CLI can add the same entry:

```bash
codex mcp add freecad -- "/absolute/path/to/freecad-mcp"
```

Start a new Codex session after updating the configuration.

### Claude Desktop

Edit `claude_desktop_config.json` in
`~/Library/Application Support/Claude/` on macOS or `%APPDATA%\Claude\` on
Windows. Add the `freecad` entry under `mcpServers`, preserving existing
entries:

```json
{
  "mcpServers": {
    "freecad": {
      "command": "/absolute/path/to/freecad-mcp"
    }
  }
}
```

On Windows, use forward slashes or double each backslash in the JSON path.
Fully quit and reopen Claude Desktop after editing the file.

### Claude Code CLI

Run this command to make the server available across your projects:

```bash
claude mcp add --transport stdio --scope user freecad -- "/absolute/path/to/freecad-mcp"
```

In a Claude Code session, use `/mcp` to check the connection.

Other agents have similar MCP settings: add a local stdio server with the same
executable path, following that agent's instructions. See the
[client configuration guide](configuration.md#mcp-client-configuration) for
more details. The default connection uses a local socket, so no environment
variables or HTTP API key are needed for this setup. Start FreeCAD and the
bridge before asking your assistant to use the tools.

## 5. Verify the connection

Ask your assistant:

```text
Check the FreeCAD connection and tell me the FreeCAD version.
```

If it cannot connect, verify the bridge is running, that the assistant is using
the installed executable, and that FreeCAD and the assistant run as the same
user. See [Installation](installation.md#verifying-installation) for additional
checks.

---

## Try your first model

Try these example prompts with your AI assistant:

### Simple Box

```text
"Create a new FreeCAD document and add a box that is 20mm x 10mm x 5mm"
```

### Parametric Part with Fillet

```text
"Create a parametric bracket:
1. Start with a 50x30mm rectangular sketch
2. Extrude it 10mm
3. Add a 3mm fillet to all edges"
```

### Export for 3D Printing

```text
"Export the current model to STL format for 3D printing"
```

---

## Explore available tools

The MCP server provides 150+ tools organized into categories:

| Category   | Examples                                             |
| ---------- | ---------------------------------------------------- |
| Primitives | `create_box`, `create_cylinder`, `create_sphere`     |
| PartDesign | `create_sketch`, `pad_sketch`, `pocket_sketch`       |
| Operations | `boolean_operation`, `fillet_edges`, `chamfer_edges` |
| Export     | `export_stl`, `export_step`, `export_3mf`            |
| View (GUI) | `get_screenshot`, `set_object_color`                 |

See the [Tools Reference](../guide/tools.md) for the complete list.

---

## Example Workflows

### Create a Mounting Bracket

```text
"Help me create a mounting bracket with:
- 60x40mm base plate, 5mm thick
- Two mounting holes (5mm diameter) at the corners
- A vertical wall 30mm tall on one edge
- 2mm fillets on all external edges"
```

### Modify an Existing Model

```text
"Open my_part.FCStd and:
1. List all the objects in the document
2. Change the height of the Pad feature from 10mm to 15mm
3. Save the document"
```

### Debug a Macro

```text
"Read the macro 'MyMacro' and explain what it does.
Then run it and show me any errors."
```

---

## Tips for Effective AI-Assisted Modeling

1. **Be specific about dimensions** - Include units (mm, cm, inches) in your requests
1. **Use parametric approaches** - Ask for PartDesign workflows instead of direct Part operations for parts you'll modify
1. **Check console output** - If something goes wrong, ask the AI to check the FreeCAD console for errors
1. **Take screenshots** - In GUI mode, ask for screenshots to verify the model looks correct
1. **Save frequently** - Ask the AI to save your document after significant changes

---

## Next Steps

- [Tools Reference](../guide/tools.md) - Complete API reference for all tools
- [User Guide](../USER_GUIDE.md) - Detailed workflows and best practices
- [Connection Modes](../guide/connection-modes.md) - Understanding connection modes
