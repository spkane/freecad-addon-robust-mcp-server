<!-- markdownlint-disable-next-line MD041 -->
![FreeCAD Robust MCP Server](https://raw.githubusercontent.com/spkane/freecad-addon-robust-mcp-server/main/Resources/Icons/Logo.svg)

# FreeCAD Robust MCP Server

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://www.apache.org/licenses/LICENSE-2.0)
[![PyPI Version](https://img.shields.io/pypi/v/freecad-robust-mcp)](https://pypi.org/project/freecad-robust-mcp/)
[![Python Versions](https://img.shields.io/pypi/pyversions/freecad-robust-mcp)](https://pypi.org/project/freecad-robust-mcp/)
[![Docker Image Version](https://img.shields.io/docker/v/spkane/freecad-robust-mcp?sort=semver&label=docker)](https://hub.docker.com/r/spkane/freecad-robust-mcp)
[![Documentation](https://img.shields.io/badge/docs-latest-blue.svg)](https://spkane.github.io/freecad-addon-robust-mcp-server/)

[![CI Tests](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/test.yaml/badge.svg)](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/test.yaml)
[![Docker Build](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/docker.yaml/badge.svg)](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/docker.yaml)
[![Pre-commit](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/pre-commit.yaml/badge.svg)](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/pre-commit.yaml)
[![CodeQL](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/codeql.yaml/badge.svg)](https://github.com/spkane/freecad-addon-robust-mcp-server/actions/workflows/codeql.yaml)

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) server that enables integration between AI assistants (Claude, GPT, and other MCP-compatible tools) and [FreeCAD](https://www.freecadweb.org/), allowing AI-assisted development and debugging of 3D models, macros, and workbenches.

## Quick Start

The **Robust MCP Bridge** runs inside FreeCAD; the **Robust MCP Server** runs
on the same computer and connects your assistant to the bridge. You need
FreeCAD 1.0.2 or newer (1.1.4 or newer recommended), Python 3.11 or newer,
and an MCP-compatible assistant. The commands below use Python 3.11; substitute
an installed Python 3.11 or newer if needed.

1. **Install the bridge:** In FreeCAD, open **Tools > Addon Manager**, search
   for **Robust MCP Bridge**, and install it. If you previously installed the
   bridge manually, quit FreeCAD and remove the old copy from the active
   profile before restarting, so FreeCAD does not load two copies. See the
   [installation guide](docs/getting-started/installation.md#installing-the-robust-mcp-bridge-workbench).
2. **Install the server:** Open Terminal on macOS/Linux or PowerShell on
   Windows. These commands install it with pip in its own environment and pair
   the bridge for your user account. If you already paired, skip the
   `--pair-bridge` command and keep the existing credential:

   <details>
   <summary>macOS or Linux</summary>

   ```bash
   python3.11 -m venv "$HOME/.freecad-robust-mcp"
   "$HOME/.freecad-robust-mcp/bin/python" -m pip install --upgrade freecad-robust-mcp
   "$HOME/.freecad-robust-mcp/bin/freecad-mcp" --pair-bridge
   echo "$HOME/.freecad-robust-mcp/bin/freecad-mcp"
   ```

   </details>

   <details>
   <summary>Windows PowerShell</summary>

   ```powershell
   py -3.11 -m venv "$HOME\.freecad-robust-mcp"
   & "$HOME\.freecad-robust-mcp\Scripts\python.exe" -m pip install --upgrade freecad-robust-mcp
   & "$HOME\.freecad-robust-mcp\Scripts\freecad-mcp.exe" --pair-bridge
   Join-Path $HOME '.freecad-robust-mcp\Scripts\freecad-mcp.exe'
   ```

   </details>

   Copy the executable path printed by the last command for the next step.
   Use the same operating-system account for FreeCAD, pairing, and your assistant.
3. **Start the bridge:** In FreeCAD, select the **Robust MCP Bridge**
   workbench and click **Start MCP Bridge**.
4. **Connect your assistant:** Replace `/absolute/path/to/freecad-mcp` below
   with the path you copied. On Windows, use the path to `freecad-mcp.exe` with
   forward slashes or escaped backslashes in configuration files. Keep any
   existing server entries.

   <details>
   <summary>Codex Desktop or Codex CLI</summary>

   Add this to `~/.codex/config.toml`, then start a new Codex session:

   ```toml
   [mcp_servers.freecad]
   command = "/absolute/path/to/freecad-mcp"
   ```

   Alternatively, run `codex mcp add freecad -- "/absolute/path/to/freecad-mcp"`.

   </details>

   <details>
   <summary>Claude Desktop</summary>

   Edit `claude_desktop_config.json` in `~/Library/Application Support/Claude/`
   on macOS or `%APPDATA%\Claude\` on Windows, then fully quit and reopen Claude:

   ```json
   {
     "mcpServers": {
       "freecad": {
         "command": "/absolute/path/to/freecad-mcp"
       }
     }
   }
   ```

   </details>

   <details>
   <summary>Claude Code</summary>

   ```bash
   claude mcp add --transport stdio --scope user freecad -- "/absolute/path/to/freecad-mcp"
   ```

   Use `/mcp` in Claude Code to check the connection.

   </details>

   <details>
   <summary>Cursor</summary>

   Add the following to `~/.cursor/mcp.json` for all projects, or to
   `.cursor/mcp.json` in a project. Reconnect the server in Cursor's MCP settings.

   ```json
   {
     "mcpServers": {
       "freecad": {
         "command": "/absolute/path/to/freecad-mcp"
       }
     }
   }
   ```

   </details>

   For another assistant, configure a local **stdio** MCP server using the same
   executable. See the [client configuration guide](docs/getting-started/configuration.md#mcp-client-configuration).
5. **Try it:** Ask your assistant, “Check the FreeCAD connection and tell me the
   FreeCAD version.” Keep FreeCAD and the bridge running while using the tools.

**Updating:** In FreeCAD's **Tools > Addon Manager**, check for updates and update
**Robust MCP Bridge**, then restart FreeCAD. Update the server using the command
for your platform below, then restart or reconnect your assistant. Keep both
components on [compatible releases](docs/getting-started/installation.md#component-compatibility).
In [0.8.2](CHANGELOG.md#082), the server improves error reporting and the
workbench fixes CAM simulation. Update both to get all fixes. Your existing
pairing normally remains in place.

```bash
# macOS or Linux
"$HOME/.freecad-robust-mcp/bin/python" -m pip install --upgrade freecad-robust-mcp
```

```powershell
# Windows PowerShell
& "$HOME\.freecad-robust-mcp\Scripts\python.exe" -m pip install --upgrade freecad-robust-mcp
```

These update commands apply to the environment created above. For other install
methods, see the [installation guide](docs/getting-started/installation.md).
The bridge allows paired clients to run Python with your FreeCAD user's
permissions; see [Security](#security) before connecting an assistant.

## Table of Contents

<!--TOC-->

- [FreeCAD Robust MCP Server](#freecad-robust-mcp-server)
  - [Quick Start](#quick-start)
  - [Table of Contents](#table-of-contents)
  - [Features](#features)
  - [Security](#security)
  - [Installation and configuration](#installation-and-configuration)
  - [Development](#development)
  - [Architecture](#architecture)
  - [Acknowledgements](#acknowledgements)
    - [Related Projects](#related-projects)
  - [License](#license)

<!--TOC-->

## Features

- Model with Part, PartDesign, Sketcher, spreadsheets, and other FreeCAD tools.
- Create CAM jobs and toolpaths; inspect, simulate, and export machining work.
- Manage documents, objects, views, macros, and supported import/export formats.
- Connect over a local socket or XML-RPC, with GUI and headless workflows.

The server provides 150+ tools. See the [tools overview](docs/guide/tools.md)
and [MCP tools reference](docs/MCP_TOOLS_REFERENCE.md) for the full inventory,
parameters, and examples. Screenshots and other view operations require the GUI;
console history depends on the session and is unavailable in embedded mode.

## Security

The bridge accepts Python from paired clients and runs it with the FreeCAD
user's permissions, including access to files and the network. Bridge listeners
are limited to loopback. The bridge requires pairing before accepting Python
execution in workbench 0.7.0 and later. Stop
the bridge when it is not needed. Pairing does not protect against malicious
software running as the same user or malicious instructions followed by a
trusted assistant.

The server does not expose arbitrary Python and macro execution tools by
default. Ordinary modeling tools still execute Python through the bridge.
With a supported GUI/socket connection, version 0.8.0 and later can request
local review for optional Python execution, macros, and supported file tools;
review behavior and overrides depend on the tool and preferences. An assistant's
own tool approval is separate from FreeCAD's review.

![FreeCAD with the bridge permissions warning in the status bar](docs/assets/images/bridge-permissions-full.png)

See the [security guide](docs/guide/security.md) for pairing, approval dialogs,
file access, connection-mode limitations, and remote access.

## Installation and configuration

The [Quick Start](#quick-start) covers the standard Addon Manager and pip
installation. Other supported workflows and details are in:

- [Installation guide](docs/getting-started/installation.md): release archives,
  source installations, profile locations, pairing, verification, and removal.
- [Configuration guide](docs/getting-started/configuration.md): client setup,
  environment variables, authentication, and transport configuration.
- [Connection modes](docs/guide/connection-modes.md): socket, XML-RPC, and
  embedded mode. Socket is the default; embedded mode is supported on Linux
  and requires a Python minor version matching FreeCAD.
- [Workbench guide](docs/guide/workbench.md): bridge controls and preferences.

The [Docker image](https://hub.docker.com/r/spkane/freecad-robust-mcp) contains
only the server. The host bridge listens on loopback and needs pairing. Docker Desktop
can forward to the host socket, but container credential provisioning
has not yet been validated as a portable standard setup. Docker Engine on Linux
cannot reach the host-loopback bridge through its host gateway. Run the server
on the host for the standard setup; do not expose the bridge on `0.0.0.0`.

The [PyPI package](https://pypi.org/project/freecad-robust-mcp/) is named
`freecad-robust-mcp`; the executable is `freecad-mcp`. See
[GitHub Releases](https://github.com/spkane/freecad-addon-robust-mcp-server/releases)
for component-specific releases and changelogs.

## Development

Install [mise](https://mise.jdx.dev/) and FreeCAD, then clone and set up the
repository:

```bash
git clone https://github.com/spkane/freecad-addon-robust-mcp-server.git
cd freecad-addon-robust-mcp-server
mise trust
mise install
just setup
```

The project pins its development tools in `.mise.toml`. The external server
supports Python 3.11 and newer; in embedded mode the Python minor version must
match FreeCAD's bundled version.

```bash
just                        # List command modules
just mcp::run               # Run the server from the checkout
just freecad::run-gui       # Start FreeCAD with the bridge
just testing::unit          # Unit tests
just testing::integration-gui-release  # Start FreeCAD and run GUI integration tests
just quality::check         # Run pre-commit checks
just all                    # Quality checks and tests
```

See the [contributing guide](docs/development/contributing.md) for development
workflow, tests, and quality checks; the [configuration guide](docs/getting-started/configuration.md#mcp-client-configuration)
covers connecting an assistant to a source checkout.

## Architecture

The assistant starts the MCP server, which translates tool calls into requests
to the paired bridge inside FreeCAD. The bridge executes FreeCAD operations
and returns results to the server. The server and bridge are released separately.
See the [architecture guide](docs/development/architecture.md) and
[detailed architecture](docs/development/architecture-detailed.md) for the
protocols, component boundaries, and execution model.

The macros previously maintained under this repository's `/macros` directory
have moved to [cut-for-magnets](https://github.com/spkane/freecad-macro-cut-for-magnets)
and [3D print multi-export](https://github.com/spkane/freecad-macro-3d-print-multi-export).
For discussion, see the [FreeCAD forum post](https://forum.freecad.org/viewtopic.php?p=866012).

## Acknowledgements

This project was developed after analyzing several existing FreeCAD Robust MCP implementations. We are grateful to these projects for their pioneering work and the ideas they contributed to the FreeCAD + AI ecosystem:

### Related Projects

- **[neka-nat/freecad-mcp](https://github.com/neka-nat/freecad-mcp)** (MIT License) - The queue-based thread safety pattern and XML-RPC protocol design (port 9875) were directly inspired by this project. Our implementation maintains protocol compatibility while being a complete rewrite with additional features.

- **[jango-blockchained/mcp-freecad](https://github.com/jango-blockchained/mcp-freecad)** - Inspired our connection recovery mechanisms and multi-mode architecture approach.

- **[contextform/freecad-mcp](https://github.com/contextform/freecad-mcp)** - Informed our comprehensive PartDesign and Part workbench tool coverage.

- **[ATOI-Ming/FreeCAD-MCP](https://github.com/ATOI-Ming/FreeCAD-MCP)** - Inspired our macro development toolkit including templates, validation, and automatic imports.

- **[bonninr/freecad_mcp](https://github.com/bonninr/freecad_mcp)** - Influenced our simple socket-based communication approach.

See [docs/COMPARISON.md](docs/COMPARISON.md) for a detailed analysis of these implementations and the design decisions they informed.

---

## License

Code is distributed under [Apache License 2.0](LICENSE-CODE); previously
MIT-licensed contributions retain their [original MIT terms](LICENSE-MIT).
Workbench icons use [CC BY-SA 4.0](LICENSE-ICON). See [NOTICE](NOTICE) for
attribution.
