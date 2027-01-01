# Install and connect FreeCAD Robust MCP

Use this guide to install both components, pair them, verify the connection and
update them later. The quick start uses pip, FreeCAD's Addon Manager and the
local GUI. For other deployments, see [installation methods](#installation-methods)
and [connection modes](../guide/connection-modes.md).

## What you need

- FreeCAD 1.0.2 or newer. **Use 1.1.4 or newer for security.** Earlier
  versions have known file-writing vulnerabilities when opening untrusted
  documents. See the [1.1.4 release notes](https://github.com/FreeCAD/FreeCAD/releases/tag/1.1.4)
  and [FreeCAD advisories](https://github.com/FreeCAD/FreeCAD/security/advisories).
- Python 3.13.18 or newer for the separate MCP server, internet access for the
  downloads and an MCP-compatible assistant.
- A trusted client running under the same account as FreeCAD. Paired clients
  can execute Python with your user permissions. Read the
  [security guide](../guide/security.md) before connecting one.

Use the **0.8.2 server and workbench** together for the CAM and error
reporting fixes. See [component compatibility](#component-compatibility)
if upgrading only one component.

## Quick start

### 1. Install the MCP server

Create a dedicated Python environment and copy the executable path printed
by the last command. Run the version check first and confirm it reports
**3.13.18 or newer**. If you use a newer Python, substitute its selector in
both commands. For example, use `python3.14` on macOS or Linux and `py -3.14`
on Windows. For an older virtual environment, create a new one
with the newer interpreter and update the executable path in your MCP client.
FreeCAD continues to use its own bundled Python.
Keep the environment separate from the private pairing directory.

On macOS or Linux, run these commands in a terminal.

```bash
python3.13 --version
python3.13 -m venv "$HOME/.venvs/freecad-robust-mcp"
"$HOME/.venvs/freecad-robust-mcp/bin/python" -m pip install --upgrade freecad-robust-mcp
echo "$HOME/.venvs/freecad-robust-mcp/bin/freecad-mcp"
```

On Windows, use PowerShell.

```powershell
py -3.13 --version
py -3.13 -m venv "$HOME\.venvs\freecad-robust-mcp"
& "$HOME\.venvs\freecad-robust-mcp\Scripts\python.exe" -m pip install --upgrade freecad-robust-mcp
Join-Path $HOME '.venvs\freecad-robust-mcp\Scripts\freecad-mcp.exe'
```

### 2. Install the FreeCAD workbench

1. Open **Tools > Addon Manager** in FreeCAD. Find **Robust MCP Bridge** and install it.
2. Quit FreeCAD. Move any older manual installation out of the
   [active profile](#manual-installation-from-a-release-archive) to avoid loading two copies.
3. Restart FreeCAD. If the catalog entry is missing, use a compatible
   [workbench release archive](#manual-installation-from-a-release-archive).

### 3. Pair and start the bridge

If you already paired this OS account, keep the existing credential and
skip the pairing command. Otherwise, run the command for your platform once
as the user who runs FreeCAD.

On macOS or Linux, run the installed command in a terminal.

```bash
"$HOME/.venvs/freecad-robust-mcp/bin/freecad-mcp" --pair-bridge
```

On Windows, use PowerShell.

```powershell
& "$HOME\.venvs\freecad-robust-mcp\Scripts\freecad-mcp.exe" --pair-bridge
```

Select **Robust MCP Bridge** in the FreeCAD workbench selector. Click
**Start MCP Bridge** if the bridge is stopped. Hover over the status indicator
and check that JSON-RPC is listening. Keep FreeCAD open.

### 4. Connect your assistant

Configure your assistant to launch the executable from step 1 over **stdio**.
Choose your [client configuration](configuration.md#mcp-client-configuration).

- <a id="codex-desktop-or-codex-cli"></a>[Codex Desktop or CLI](configuration.md#codex-desktop-and-cli)
- <a id="claude-desktop"></a>[Claude Desktop](configuration.md#claude-desktop)
- <a id="claude-code-cli"></a>[Claude Code](configuration.md#claude-code-cli)
- [Cursor](configuration.md#cursor)
- [Another client or a source checkout](configuration.md#other-mcp-clients)

Reconnect the client. The normal socket setup needs no environment variables
or HTTP key.

### 5. Verify the connection

Ask your assistant to **check the FreeCAD connection and report the version**
using `get_connection_status`.
Confirm that it sees your GUI session. If it cannot connect, run the
[command-line checks](#verifying-installation).

### Try your first model

Ask your assistant to create a new document with a 20 × 10 × 5 mm box and
report its volume. Expect **1,000 mm³**. In the GUI, ask for an isometric view
and fit the model to the window. Continue with the [modeling workflows](../guide/workflows.md)
or the [tool catalog](../guide/tools.md).

## Component compatibility

Pairing requires 0.7.0 or later on both sides. Existing credentials survive
an upgrade.

| MCP server | Bridge workbench | Behavior                                                                                        |
| ---------- | ---------------- | ----------------------------------------------------------------------------------------------- |
| 0.8.2      | 0.8.2            | Improved failure reports and corrected CAM simulation and path inspection.                      |
| 0.8.2      | 0.8.1            | Improved failure reports. Update the workbench for the CAM fixes.                               |
| 0.8.1      | 0.8.2            | Corrected CAM calculations. Update the server for clearer errors and current tool descriptions. |

The server runs in your assistant's environment. CAM calculations run in the
workbench loaded by FreeCAD. Check the server with `freecad-mcp --version`
and the workbench in **Tools > Addon Manager**. See the
[CAM release inventory](https://github.com/spkane/freecad-addon-robust-mcp-server/blob/main/cam-compatibility.toml)
for the exact artifacts used in cross-version tests.

### Updating

Stop the assistant's server. Update the bridge in Addon Manager or replace
its archive in every profile you use. Repeat the pip upgrade command from
step 1 in the same environment, or update the server using its original
installation method. Keep the pairing. Restart FreeCAD, start the bridge
and reconnect your assistant.

## Installation methods

### Method 1: Addon Manager and pip

Use the [quick start](#quick-start). For an existing Python environment,
activate it and run `python -m pip install --upgrade freecad-robust-mcp`.
Use that environment's `freecad-mcp` executable in the remaining steps.

### Method 2: GitHub release assets

Install **both components**. Use matching release candidate (RC) versions
to test prereleases. Ordinary PyPI installation selects stable releases.

1. Open [server releases](https://github.com/spkane/freecad-addon-robust-mcp-server/releases?q=robust-mcp-server)
   and select the desired release. Under **Assets**, download
   `freecad_robust_mcp-<version>-py3-none-any.whl`. Choose a **Pre-release**
   only when you intend to test it.
2. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and
   open a new Terminal (macOS/Linux) or PowerShell (Windows). The following
   commands install the downloaded **0.8.2** wheel from Downloads. For a
   different release or download location, substitute the actual filename and
   path. Release candidates may use different version spelling in wheel names.

   On macOS or Linux, use the following commands.

   ```bash
   uv tool install --force "$HOME/Downloads/freecad_robust_mcp-0.8.2-py3-none-any.whl"
   uv tool update-shell
   ```

   On Windows, use PowerShell.

   ```powershell
   uv tool install --force "$env:USERPROFILE\Downloads\freecad_robust_mcp-0.8.2-py3-none-any.whl"
   uv tool update-shell
   ```

   `--force` replaces an existing uv-managed installation. Open a new terminal
   and run `freecad-mcp --version`. If the command is not found, see [uv's
   executable directory instructions](https://docs.astral.sh/uv/reference/storage/#executable-directory).
   Alternatively, use `python -m pip install --upgrade` with the downloaded
   wheel path inside your chosen Python environment. If an older server was
   installed by another method, update or remove it and confirm the assistant
   points to the intended executable.

Install the [matching workbench archive](#manual-installation-from-a-release-archive).
The `cam-gate-v1.json` asset is a CI receipt. GitHub's **Source code** archives
are repository snapshots. Neither is needed to install a packaged release.
Continue with [pairing](#3-pair-and-start-the-bridge), substituting the
uv-installed executable for the pip path.

### Method 3: From Source (development builds)

Install [Git](https://git-scm.com/install/) and
[uv](https://docs.astral.sh/uv/getting-started/installation/) first. In a new
Terminal (macOS/Linux) or PowerShell (Windows), clone and prepare the project.

```bash
git clone https://github.com/spkane/freecad-addon-robust-mcp-server.git
cd freecad-addon-robust-mcp-server
uv sync --all-extras
```

Use `uv run freecad-mcp` from this checkout for the server. You can omit
`mise` and `just` for this installation.
See the [contributor guide](../development/contributing.md) for development tools.

Quit FreeCAD and install the [workbench from this checkout](#from-the-same-source-checkout).
Continue with [pairing](#3-pair-and-start-the-bridge) using
`uv run freecad-mcp --pair-bridge` and the [source client example](configuration.md#other-mcp-clients).

### Method 4: Docker

For version 0.8.2, pull the versioned server image.

```bash
docker pull spkane/freecad-robust-mcp:0.8.2
```

For another release, use its matching image tag and compatible workbench. To
build from source instead, run `docker build -t freecad-robust-mcp .` from the
checkout and use a workbench built from that same checkout.

The image contains only the server. Install a compatible bridge in FreeCAD
on the host. The paired container workflow has no validated portable way to
provision credentials. For ordinary use, run the server on the host.
See [Docker Desktop configuration](configuration.md#docker-desktop-configuration)
and [Linux Docker Engine](configuration.md#linux-docker-engine) for limitations.

## Installing the Robust MCP Bridge Workbench

### Using the FreeCAD Addon Manager

Follow [step 2](#2-install-the-freecad-workbench) for a normal installation.
Choose one of the alternatives below for a specific release or checkout.

### From the same source checkout

From the checkout used for the server, install the workbench and restart FreeCAD.

```bash
uv run python scripts/install_workbench.py
```

This also works in Windows PowerShell. If you use `just`, the equivalent is
`just install::mcp-bridge-workbench`.

To select a specific profile, pass its `Mod` directory to the Python installer.

```powershell
uv run python scripts/install_workbench.py --mod-dir "$env:APPDATA\FreeCAD\v1-1\Mod"
```

With `just`, the Mod directory can also be supplied as an argument. Relative
paths are resolved from the directory where you run `just`.

```powershell
just install::mcp-bridge-workbench "$env:APPDATA\FreeCAD\v1-1\Mod"
```

The source installer creates `Mod/RobustMCPBridge/package.xml` and
`Mod/RobustMCPBridge/freecad/RobustMCPBridge/` in the selected user profile. It
selects the latest versioned FreeCAD profile when one exists. Otherwise it uses
the unversioned profile. The selected profile may differ from the version of
FreeCAD you launch. Verify the printed path and supply the correct `Mod`
directory explicitly if needed. The installer removes recognized older
workbench layouts after the new package is installed. Do not copy the
repository itself into `Mod`.

If you selected a profile explicitly, pass the same `Mod` directory to
`just install::status` or `just install::uninstall-mcp-bridge-workbench`. These
status and uninstall recipes require Bash, including on Windows.

### Manual installation from a release archive

Use a workbench archive compatible with the MCP server you installed.
For example, the 0.8.2 zip asset is `freecad-mcp-workbench-0.8.2.zip`.

1. If you need to find the active profile, follow the Python console step
   below while that version of FreeCAD is open. Then quit FreeCAD. Download the
   `freecad-mcp-workbench-<version>.zip` or `.tar.gz`
   asset from the desired [workbench release](https://github.com/spkane/freecad-addon-robust-mcp-server/releases?q=robust-mcp-workbench&expanded=true).
1. Move older Robust MCP Bridge installations out of the selected profile’s
   `Mod` directory, including prior `freecad-mcp-workbench-*` archive folders
   and the source-installed `RobustMCPBridge` folder.
1. Extract the archive's top-level package directory into the active FreeCAD
   `Mod` directory. Typical FreeCAD 1.1 locations include the following.
   - **Linux:** `~/.local/share/FreeCAD/v1-1/Mod/`
   - **macOS:** `~/Library/Application Support/FreeCAD/v1-1/Mod/`
   - **Windows:** `%APPDATA%\FreeCAD\v1-1\Mod\`
1. Restart FreeCAD.

Select the profile for the FreeCAD version you actually use. For example,
a development build may use `v27-1/Mod`.
Custom and older profiles may use a different or unversioned location. In the
running FreeCAD version, open **View > Panels > Python console** and run the
following code.

```python
import os
print(os.path.join(App.getUserAppDataDir(), "Mod"))
```

Use the printed directory, creating it if needed. Move the **entire top-level
package folder** into `Mod`. The 0.8.2 archive produces the following layout.

```text
Mod/
└── freecad-mcp-workbench-0.8.2/
    ├── package.xml
    ├── LICENSE-CODE
    ├── LICENSE-MIT
    ├── LICENSE-ICON
    ├── NOTICE
    └── freecad/
        └── RobustMCPBridge/
            ├── __init__.py
            ├── init_gui.py
            └── freecad_mcp_bridge/
```

Other releases use their version in the top-level folder name. The package
folder must directly contain `package.xml`. Check that extraction did not create
an extra folder of the same name. Repeat the installation for each profile you
use.

## Verifying installation

Run the installed command with the same connection mode, host and port as
your assistant. Use the full executable path from step 1 if necessary. In
PowerShell, prefix a quoted executable path with `&`. For a source checkout,
prefix each command with `uv run`.

```bash
freecad-mcp --version
freecad-mcp --help
freecad-mcp --check
```

The first two commands check the executable. The last connects to the
selected listener, reports the FreeCAD version and GUI availability and
exits. A successful check verifies the server-to-bridge connection. Repeat
step 5 to verify that your assistant uses the same setup.
See [connection diagnostics](../guide/connection-modes.md#troubleshooting)
if either check fails.
