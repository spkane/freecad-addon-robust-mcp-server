# Changelog

Use this summary to coordinate server and workbench upgrades. Each component
is versioned independently. See [component release notes](#component-release-notes)
for detailed fixes, compatibility changes and contributor credits.

## Unreleased

- The standalone server now requires Python 3.13.18 or newer. Recreate older
  virtual environments and update the server path in your MCP client. The
  Docker image includes Python 3.13.18. The workbench continues to run with
  the Python bundled by each supported FreeCAD release.

## 0.8.2

- The [server](src/freecad_mcp/RELEASE_NOTES.md#version-082-2026-12-24)
  reports failed tool and resource requests clearly. Timeouts distinguish
  cancelled requests from operations that may still be running.
- The [workbench](freecad/RobustMCPBridge/RELEASE_NOTES.md#version-082-2026-12-24)
  fixes missing helical cuts, drilling depths and simulated volumes. Path
  inspection and simulation share motion state across operations. Model checks
  report gouge locations and identify inconclusive comparisons.
- The [Quick Start](README.md#quick-start) covers installation and updates
  through FreeCAD's Addon Manager and pip. Upgrade both components for all
  fixes. Existing pairing credentials remain valid.

## 0.8.1

The [workbench](freecad/RobustMCPBridge/RELEASE_NOTES.md#version-081-2026-12-16)
leaves FreeCAD's shared status messages alone and disconnects clients that
send malformed JSON. The [server](src/freecad_mcp/RELEASE_NOTES.md#version-081-2026-12-16)
adds elliptical sketch arcs and native MCP screenshot images while preserving
the existing base64 screenshot tool. The development lockfile updates
`filelock` to 4.3.0 for security fixes.

## 0.8.0

Version 0.8.0 adds local review of enabled Python, macros, and supported file
operations, with explicit preferences for automation. It defaults to socket
mode, hardens XML-RPC and generated code, protects temporary artifacts, and
improves document, sketch, and console handling. The
[coordinated changelog](src/freecad_mcp/RELEASE_NOTES.md#version-080-2026-11-23)
covers both components since 0.7.0, including workbench 0.7.1 and 0.7.2.

## 0.7.1 (workbench)

- Point the workbench manifest to the `released` branch and verify stable
  release archives against the Addon Manager source.

## 0.7.0

Version 0.7.0 updates both the server and workbench. It adds authenticated
bridge pairing and CAM tooling, migrates to MCP Python SDK 2, improves FreeCAD
Qt5/Qt6 compatibility, and fixes screenshot, modeling, startup, and timeout
reliability. The component release notes below contain details and limitations.
Install or update both components together; FreeCAD 1.1.4 or newer is
recommended for security.

## Component Release Notes

| Component              | Release Notes                                                        | Description                                           |
| ---------------------- | -------------------------------------------------------------------- | ----------------------------------------------------- |
| **Robust MCP Server**  | [RELEASE_NOTES.md](src/freecad_mcp/RELEASE_NOTES.md)                 | MCP server for AI assistant integration (PyPI/Docker) |
| **Robust MCP Bridge**  | [RELEASE_NOTES.md](freecad/RobustMCPBridge/RELEASE_NOTES.md)         | FreeCAD workbench addon                               |

## Versioning Scheme

Each component follows [Semantic Versioning](https://semver.org/) independently:

- **Robust MCP Server**: Released via git tags `robust-mcp-server-vX.Y.Z`
- **Robust MCP Bridge**: Released via git tags `robust-mcp-workbench-vX.Y.Z`

## Latest Versions

To see the current latest versions of each component:

```bash
just release::latest-versions
```

## Full Documentation

For detailed release process and contribution guidelines, see:

- [Release Process](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/development/releasing/)
- [Contributing Guide](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/development/contributing/)
