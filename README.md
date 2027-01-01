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

Connect an [MCP](https://modelcontextprotocol.io/) assistant to [FreeCAD](https://www.freecad.org/)
to build parametric parts, inspect existing documents and prepare exports.
This README covers the standard local setup and directs you to the operating
guides and contributor documentation.

**Robust MCP Bridge** runs inside FreeCAD. Your assistant starts the separate
**Robust MCP Server**. A paired client can execute Python with your FreeCAD
user's permissions. Read [Security](#security) before pairing.

## Quick Start

Use FreeCAD 1.0.2 or newer (1.1.4 or newer recommended), Python 3.13.18 or
newer and a trusted MCP client on the same computer.

1. In FreeCAD, install **Robust MCP Bridge** from **Tools > Addon Manager**.
   Restart FreeCAD. If you have an older manual installation, follow the
   [migration instructions](docs/getting-started/installation.md#installing-the-robust-mcp-bridge-workbench)
   to avoid loading two copies.
2. In a dedicated virtual environment, install the
   [server package](https://pypi.org/project/freecad-robust-mcp/).
   Run the pairing command once under the account that runs FreeCAD.
   Keep an existing pairing when updating.

   ```sh
   python -m pip install --upgrade freecad-robust-mcp
   freecad-mcp --pair-bridge
   ```

3. Select **Robust MCP Bridge** in FreeCAD, click **Start MCP Bridge** and
   run `freecad-mcp --check` in the same environment.
4. [Configure your assistant](docs/getting-started/configuration.md#mcp-client-configuration)
   to launch the absolute path to `freecad-mcp` over stdio. Reconnect and ask
   “Which FreeCAD version is running, and is the GUI available?”

The [installation guide](docs/getting-started/installation.md) includes
copyable macOS, Linux and Windows commands, alternate installation methods
and upgrades. Update **both** components for the [0.8.2 fixes](CHANGELOG.md#082).

## Features

The [tool reference](docs/guide/tools.md) lists **176 tools by default**
and five optional tools. Availability depends on FreeCAD, the bridge mode
and the server's configuration.

- Build Part solids, PartDesign features, constrained sketches and spreadsheet-driven models.
- Inspect objects, validate documents and capture GUI views.
- Import STEP or STL. Export STEP, STL, 3MF, OBJ or IGES.
- Create CAM jobs, inspect toolpaths and simulate material removal. Simulation
  is approximate and cannot establish machine safety.

| I want to…                                                  | Start here                                                                                                                                                  |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Build a part or diagnose a modeling error                   | [Modeling workflows](docs/guide/workflows.md)                                                                                                               |
| Start the bridge or change preferences                      | [Workbench controls](docs/guide/workbench.md)                                                                                                               |
| Choose GUI, headless, socket, XML-RPC or embedded operation | [Connection modes](docs/guide/connection-modes.md)                                                                                                          |
| Understand the context an assistant can retrieve            | [Resources and prompts](docs/guide/resources.md)                                                                                                            |
| Find a release or report a problem                          | [Releases](https://github.com/spkane/freecad-addon-robust-mcp-server/releases) · [Issues](https://github.com/spkane/freecad-addon-robust-mcp-server/issues) |

## Security

The bridge listens on loopback and requires pairing before accepting Python
execution. Pairing cannot prevent other software running under your account
from using your credentials. It also cannot prevent a trusted assistant
from following malicious instructions in a document.

The default socket connection supports FreeCAD-side review of supported file
operations and optional code tools in GUI sessions. General modeling tools
also use Python internally. Review the [permissions and approval rules](docs/guide/security.md)
and stop the bridge when it is idle. Report vulnerabilities [privately](SECURITY.md).

![FreeCAD bridge permissions warning in the status bar](docs/assets/images/bridge-permissions-full.png)

The [Docker image](https://hub.docker.com/r/spkane/freecad-robust-mcp) contains
only the server. Docker Desktop can forward to host loopback but still needs
secure credential provisioning. Docker Engine on Linux cannot reach the
loopback bridge through its host gateway. Run the server on the host instead
of exposing the bridge. See [container networking](docs/getting-started/configuration.md#container-networking).

## Development

Use [Contributing](docs/development/contributing.md) for setup, testing and
quality checks. The [architecture guide](docs/development/architecture.md)
traces calls across the two processes. The [ranked roadmap](dev-notes/freecad-mcp-ecosystem-roadmap.md)
tracks open work. See [the changelog](CHANGELOG.md) for shipped changes.

The macros previously maintained under this repository's `/macros` directory
have moved to [cut-for-magnets](https://github.com/spkane/freecad-macro-cut-for-magnets)
and [3D print multi-export](https://github.com/spkane/freecad-macro-3d-print-multi-export).
For discussion, see the [FreeCAD forum post](https://forum.freecad.org/viewtopic.php?p=866012).

## Acknowledgements

Thanks to [neka-nat](https://github.com/neka-nat/freecad-mcp),
[jango-blockchained](https://github.com/jango-blockchained/mcp-freecad),
[contextform](https://github.com/contextform/freecad-mcp),
[ATOI-Ming](https://github.com/ATOI-Ming/FreeCAD-MCP) and
[bonninr](https://github.com/bonninr/freecad_mcp). The
[design influences](docs/development/architecture.md#design-influences)
explain how these projects informed the bridge and tools.

## License

Code is distributed under [Apache License 2.0](LICENSE-CODE). Previously
MIT-licensed contributions retain their [original MIT terms](LICENSE-MIT).
Workbench icons use [CC BY-SA 4.0](LICENSE-ICON). See [NOTICE](NOTICE) for
attribution.
