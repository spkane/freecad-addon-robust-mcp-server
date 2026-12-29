# Choosing and checking a FreeCAD connection

Use this guide to choose the server-to-FreeCAD connection and isolate a
failed connection. For settings and assistant examples, see
[MCP configuration](../getting-started/configuration.md). For FreeCAD
controls and startup, see the [workbench guide](workbench.md).

## Choosing a mode

The client transport (stdio or HTTP) and the FreeCAD connection mode are
independent. Use **socket with the FreeCAD GUI** for interactive work.
Use a paired headless process for automation that does not need the GUI.

| Server mode        | FreeCAD process                    | Platform              | Local code and file review |
| ------------------ | ---------------------------------- | --------------------- | -------------------------- |
| `socket` (default) | Separate, JSON-RPC on port 9876    | Linux, macOS, Windows | Available with GUI         |
| `xmlrpc`           | Separate, XML-RPC on port 9875     | Linux, macOS, Windows | Unavailable                |
| `embedded`         | Inside the MCP server, no listener | Linux only            | Unavailable                |

### Headless vs GUI mode

Both network modes support modeling in either FreeCAD environment.
Screenshots, view controls and interactive selection need the GUI.
With default review settings, supported file operations such as export
require a GUI socket connection. See the [feature matrix](workbench.md#features-available-by-mode)
for automation limits.

## Security boundary

The XML-RPC and socket bridges listen on loopback and require pairing with the
MCP server before accepting requests. A paired client can execute Python
with your user permissions. Keep both listeners on loopback.

For Docker Desktop, forwarding to host loopback and providing the credential
are separate requirements. Docker Engine on Linux cannot reach that
listener through its host gateway. Run the server directly on the host.
See [container networking](../getting-started/configuration.md#container-networking).

## Test a listener

Run the check under the same OS account, using the same executable and port
as the assistant. The command connects, reads the FreeCAD version and GUI
availability, then exits. Use the reported GUI state to distinguish a
headless process from an interactive one.

### Socket mode (recommended)

```bash
freecad-mcp --check --mode socket --host localhost --port 9876
```

### XML-RPC mode

```bash
freecad-mcp --check --mode xmlrpc --host localhost --port 9875
```

If only one check succeeds, inspect the listener details in FreeCAD.
The server uses the selected mode without switching protocols on failure.
An XML-RPC connection does not restore local review when the socket fails.

### Embedded mode (Linux only)

Use embedded mode only for a Linux installation with matching FreeCAD
libraries and Python minor version. The server imports FreeCAD directly
and needs no running workbench. CI covers this mode with mocked unit tests.
A mismatched runtime can crash during import. On macOS or Windows use
a network bridge even when Python versions match.

```bash
# Replace this example with the directory containing FreeCAD's extension.
export FREECAD_PATH=/usr/lib/freecad/lib
freecad-mcp --check --mode embedded
```

## Troubleshooting

| Observation                                        | Next check                                                                                                                                                                                      |
| -------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Executable missing                                 | Run the [installation checks](../getting-started/installation.md#verifying-installation) with the absolute path.                                                                                |
| Connection refused or only one port responds       | Check [listener status and port conflicts](workbench.md#connection-refused-from-robust-mcp-server).                                                                                             |
| Authentication error                               | Check the OS account, private directory permissions and [pairing settings](../getting-started/configuration.md#pairing-the-freecad-bridge).                                                     |
| Command succeeds but assistant cannot connect      | Compare the client's executable, environment and working directory. Reconnect after changing them. Check the [HTTP key](../getting-started/configuration.md#http-authentication) if using HTTP. |
| Connected to the wrong document or GUI unavailable | Compare the reported version and GUI state with the intended FreeCAD process. Check for another instance using the selected port.                                                               |
| Modeling works but review is unavailable           | Verify GUI mode and the socket listener. Check [tool and file review](security.md#tools-files-and-approvals) before changing preferences.                                                       |
| Timeout                                            | Inspect the document before retrying. A started operation may finish later. Check [execution timeouts](../getting-started/configuration.md#execution-timeouts) before adjusting the deadline.   |
