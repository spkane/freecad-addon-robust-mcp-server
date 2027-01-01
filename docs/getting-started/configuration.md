# MCP server and client configuration

Use this reference to register `freecad-mcp` in an assistant, set its
environment and manage credentials. Start with [installation](installation.md)
if you have not installed and paired both components. FreeCAD-side settings
are in the [workbench guide](../guide/workbench.md).

## MCP client configuration

For the default **stdio** transport, start the FreeCAD bridge first.
Configure the assistant to launch the server with the absolute path printed
during installation. On Windows the executable ends in `.exe`. Preserve
existing servers and restart or reconnect the assistant after editing settings.

### Codex Desktop and CLI

Add this entry to `~/.codex/config.toml`, replacing the example path with
the installed executable.

```toml
[mcp_servers.freecad]
command = "/absolute/path/to/freecad-mcp"
```

Alternatively, register the executable from the command line.

```bash
codex mcp add freecad -- "/absolute/path/to/freecad-mcp"
```

Start a new Codex session after changing the configuration. On Windows, use
`freecad-mcp.exe` and forward slashes or escaped backslashes in TOML.

### Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` on
macOS or `%APPDATA%\Claude\claude_desktop_config.json` on Windows. If you
used `uv tool install`, find its executable directory with `uv tool dir --bin`.
Fully quit and reopen Claude Desktop after editing the file.

```json
{
  "mcpServers": {
    "freecad": {
      "command": "/absolute/path/to/freecad-mcp",
      "env": {
        "FREECAD_MODE": "socket"
      }
    }
  }
}
```

On Windows use the path to `freecad-mcp.exe`, with backslashes escaped as
`\\` in JSON.

### Cursor

Use the [same `mcpServers` JSON entry](#claude-desktop) in
`~/.cursor/mcp.json` for all projects or `.cursor/mcp.json` in a project.
Reconnect the server in Cursor's MCP settings.

### Claude Code CLI

Add the server for your user account, replacing the example path with the
installed executable.

```bash
claude mcp add --transport stdio --scope user freecad -- "/absolute/path/to/freecad-mcp"
```

Run `/mcp` inside Claude Code to check the connection. See the
[Claude Code MCP guide](https://code.claude.com/docs/en/mcp) for project-scoped
configuration and additional options.

### Other MCP clients

Register the installed executable as a local stdio MCP server. Client settings
and configuration file locations vary.

For a source checkout, supply the absolute paths to `uv` and the project.
For example, a client using the `mcpServers` JSON format can launch it this way.

```json
{
  "mcpServers": {
    "freecad": {
      "command": "/absolute/path/to/uv",
      "args": ["run", "--project", "/path/to/freecad-addon-robust-mcp-server", "freecad-mcp"],
      "env": {
        "FREECAD_MODE": "socket"
      }
    }
  }
}
```

### Optional modeling guidance

If the client supports MCP prompts or resources, include this request in its
instructions or your first message. See [resources and prompts](../guide/resources.md)
for the complete catalog. Client support for loading guidance varies.

```text
Run freecad_startup before modeling. Read freecad://best-practices for
validation and recovery tips, and use freecad_guidance with task_type
set to partdesign for PartDesign workflows.
```

## Environment variables

Set variables in the environment of the server process that your client
starts. The server does not automatically load a local `.env` file. Explicit
CLI options override the corresponding environment settings.
The packaged server uses the following defaults. This repository's
`.mise.toml` explicitly selects `xmlrpc` in its development environment.

| Server variable                                     | Default               | Purpose                                                             |
| --------------------------------------------------- | --------------------- | ------------------------------------------------------------------- |
| `FREECAD_MODE`                                      | `socket`              | Bridge mode. Use `--mode` to override it.                           |
| `FREECAD_SOCKET_HOST`                               | `localhost`           | Socket or XML-RPC destination (`--host`).                           |
| `FREECAD_SOCKET_PORT`                               | `9876`                | Socket port (`--port` in socket mode).                              |
| `FREECAD_XMLRPC_PORT`                               | `9875`                | XML-RPC port (`--port` in XML-RPC mode).                            |
| `FREECAD_PATH`                                      | Auto-detect           | FreeCAD library directory for Linux embedded mode.                  |
| `FREECAD_TIMEOUT_MS`                                | `30000`               | Execution timeout in milliseconds, 1000–600000.                     |
| `FREECAD_LOG_LEVEL`                                 | `INFO`                | `DEBUG`, `INFO`, `WARNING` or `ERROR` (`--log-level`).              |
| `FREECAD_TRANSPORT`                                 | `stdio`               | MCP client transport, `stdio` or `http` (`--transport`).            |
| `FREECAD_HTTP_HOST`                                 | `127.0.0.1`           | Server bind address for HTTP only.                                  |
| `FREECAD_HTTP_PORT`                                 | `8000`                | HTTP port (`--http-port`).                                          |
| `FREECAD_HTTP_API_KEY`                              | Unset                 | Required for HTTP. See [HTTP authentication](#http-authentication). |
| `FREECAD_HTTP_ALLOWED_HOSTS`                        | Loopback hosts        | JSON array of HTTP Host values.                                     |
| `FREECAD_HTTP_ALLOWED_ORIGINS`                      | HTTP loopback origins | JSON array of browser Origin values.                                |
| `FREECAD_BRIDGE_CLIENT_ID`, `FREECAD_BRIDGE_SECRET` | Local pairing         | Explicit credential pair for a provisioned environment.             |
| `FREECAD_TOOL_PROFILES`                             | Unset                 | Comma-separated [tool profiles](#tool-profiles) to register.        |
| `FREECAD_ALLOW_UNSAFE_CODE`                         | `false`               | Register Python execution and macro creation and execution tools.   |
| `FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS`          | `false`               | Bypass local file review for all supported file operations.         |

### Migrating retired settings

The server rejects the following settings at startup, even if they have
empty values or their former defaults. Remove them from the MCP client
configuration, shell, service or container environment and restart the
server. Setting a flag to `false` still supplies it. Python callers must
also remove the corresponding `ServerConfig` arguments.

- `FREECAD_ENABLE_SANDBOX` (`enable_sandbox`) never isolated Python.
- `FREECAD_ALLOW_FILE_ACCESS` (`allow_file_access`) never restricted file access.
- `FREECAD_ALLOW_NETWORK_ACCESS` (`allow_network_access`) never blocked connections.
- `FREECAD_MAX_OUTPUT_SIZE` (`max_output_size`) never changed output limits.
  In socket and XML-RPC modes, the workbench caps stdout and stderr at
  1,000,000 UTF-8 bytes each and checks result size and nesting separately.
  Embedded mode captures output in memory without these limits and skips
  the workbench's result checks.

If you relied on these flags for isolation, restrict the FreeCAD process
with OS permissions and network policy before reconnecting clients.
Keep `FREECAD_ALLOW_UNSAFE_CODE` and `FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS`
disabled unless you need those capabilities. They control tool registration
and local review of supported file operations, respectively. Neither
restricts what Python running in FreeCAD can access. See the
[security guide](../guide/security.md).

## Connection modes

The bridge mode determines how the server reaches FreeCAD. Choose a
[mode and verify its listener](../guide/connection-modes.md) separately from
the client transport. To use a custom port, set it in the workbench, restart
the bridge and configure the same value in the client. For example, a
socket listener moved to 9877 needs the following server environment.

```json
{
  "FREECAD_MODE": "socket",
  "FREECAD_SOCKET_PORT": "9877"
}
```

For a manually started headless bridge, set the listener ports in the
FreeCAD process environment as well. The source-installed script is under
`Mod/RobustMCPBridge/freecad/RobustMCPBridge/freecad_mcp_bridge/`.
See [headless startup](../guide/workbench.md#starting-headless-mode)
for the exact command and profile layout.

## Pairing the FreeCAD bridge

For socket or XML-RPC, run this once as the user who runs FreeCAD and the MCP server.

```bash
freecad-mcp --pair-bridge
```

Then start or restart the FreeCAD bridge and configure the client to launch the
MCP server. Both processes automatically use the shared credential. Keep the
secret out of client configuration. The command refuses to replace an existing
pairing. If either process cannot load valid credentials, the connection fails.

On macOS and Linux, the credential is stored in
`~/.freecad-robust-mcp/bridge-credential.json` inside a user-owned private
directory. Group or other-user permissions on the directory or file prevent
pairing. Keep virtual environments outside this directory. On Windows,
the implementation uses a locally persisted generic
credential named `FreeCADRobustMCPBridge:default` in Windows Credential Manager.

Both processes must run as the same user and see the same credential store. A
container or different user account needs separate credential provisioning.

Pairing blocks clients without the credential. It does not isolate FreeCAD from
malicious software already running as the same user, which may read or use the
credential or modify the workbench. The bridge can execute Python with the
FreeCAD user's privileges. Back up the credential only in a secure location.

To replace a compromised pairing, stop the bridge and MCP server, remove the
existing credential from its store, run `freecad-mcp --pair-bridge`, and restart
both processes. All clients using the previous credential will stop working.

If you explicitly provision credentials, supply both `FREECAD_BRIDGE_CLIENT_ID`
and `FREECAD_BRIDGE_SECRET` to the server and FreeCAD through a protected
environment. The secret must contain 64 hexadecimal characters. Leave
both unset for ordinary per-user pairing.

## HTTP authentication

The default stdio transport does not use an HTTP API key. When using
`FREECAD_TRANSPORT=http`, generate a key with `freecad-mcp --generate-http-api-key`,
store it securely, and supply it to the server in `FREECAD_HTTP_API_KEY`. HTTP
startup fails if the key is missing or malformed. Configure the client to send
`Authorization: Bearer <key>` on every request. The key must be at least 32
visible ASCII characters. The generation command produces a random key.

The default Host list accepts `localhost:*`, `127.0.0.1:*` and `[::1]:*`. The
Origin list uses these same patterns prefixed with `http://`. Match both
allowlists to your deployment. The default HTTP bind is loopback.
For remote access, use HTTPS with a trusted
TLS-terminating proxy and protect the key in transit and at rest. A static key
does not implement MCP OAuth discovery or automatic credential enrollment.
Rotate it by generating a new key, updating server and client configuration,
and restarting the server.

## Tool profiles

For mixed work, keep the full catalog. Clients with native tool search can
defer schemas while preserving access to every registered tool. Confirm
that your model actually uses deferral. Extra searches can increase total
input even when the first request is smaller. For resource-aware clients,
load [workflow guidance](../guide/resources.md#workflow-guidance) on demand.
A resource read alone does not remove schemas from an eager client's prompt.
See the [discovery comparison](../development/contributing.md#discovery-comparison-and-defaults).

Leave `FREECAD_TOOL_PROFILES` unset for the full catalog (176 tools by
default, 181 with unsafe tools enabled). To reduce the number of schemas
sent to a client, set the variable in the MCP server environment and restart.
For example, to model a part from a sketch and export STEP, use

```bash
FREECAD_TOOL_PROFILES=core,parametric,modeling freecad-mcp
```

For an MCP client that launches the server, add
`"FREECAD_TOOL_PROFILES": "core,printing"` to its `env` object to work
with existing documents and print files. All HTTP clients of one server
share its selection.

| Profile         | Default tools | Scope                                                        |
| --------------- | ------------: | ------------------------------------------------------------ |
| `core`          |            31 | Documents, inspection, validation, views and undo.           |
| `modeling`      |            47 | Objects, Part primitives, booleans, transforms and exchange. |
| `parametric`    |            60 | PartDesign, sketches, constraints and spreadsheets.          |
| `manufacturing` |            24 | CAM and STEP export.                                         |
| `printing`      |             3 | STL import and export, 3MF export.                           |
| `drawing`       |             6 | Draft text, fonts and ShapeString conversions.               |
| `development`   |            12 | Runtime, console, operation tracking and macro management.   |

Use lowercase names separated by commas. Spaces around names are ignored.
Each tool in the union appears once. No profile is implicit. For example,
`core,modeling` includes inspection tools only once. Empty entries and
unknown names fail startup, including the literal `null`. JSON arrays are
invalid. Unset the variable to restore the full catalog.

Profiles narrow registration. They cannot enable unsafe tools or bypass
review. With the separate unsafe flag enabled, `core` also selects
`safe_execute` and `development` adds the other four optional tools.
Profiles do not restrict direct bridge clients, resources or prompts.
Check [session discovery](../guide/resources.md#session-discovery) for
registered tools and [workflow guidance](../guide/resources.md#workflow-guidance)
for missing prerequisites. Include `development` for operation status
and retained results.

## Arbitrary code tools

Set `FREECAD_ALLOW_UNSAFE_CODE=true` before starting the MCP server to
allow registration of `execute_python`, `safe_execute`, `run_macro`, `create_macro` and
`create_macro_from_template`. Profile selection still applies. Restart after a change. Python and macro
execution require a current socket bridge in GUI mode. Macro creation is
also subject to file review. Read the [review rules](../guide/security.md#tools-files-and-approvals)
before enabling tools or bypasses. These flags change the MCP tool surface
or review path. A paired bridge client still has full Python access.

## Execution Timeouts

The server selects an execution timeout for each request. Reviewed Python
execution also requires GUI socket mode.

1. A per-call value such as `execute_python(timeout_ms=60000)` overrides
   the configured default.
1. Otherwise, `FREECAD_TIMEOUT_MS` supplies the server-wide default.
1. If neither is set, the default is 30000 milliseconds.

Both configured and per-call values must be between 1000 and 600000
milliseconds. XML-RPC sends the effective timeout to the FreeCAD workbench.
One-argument XML-RPC clients remain supported with the 30000 millisecond
workbench default.

When connected to an older Robust MCP Bridge workbench that accepts only
`execute(code)`, the MCP server retries only the specific XML-RPC arity fault
from that workbench. This preserves execution compatibility, but the older
workbench still uses its 30000 millisecond timeout. Upgrade the workbench to use
configured or per-call timeouts longer than 30 seconds.

> **Timeouts can leave work running.** The workbench cancels a request
> that misses its queue deadline. A caller can stop waiting sooner. FreeCAD
> cannot safely interrupt code already running. For tracked calls use
> [the original operation ID](../guide/tools.md#recovering-after-a-timeout)
> to check for late completion. Never automatically retry a timed-out change.

Socket requests that expire while waiting for the request lock or reconnecting
before any write attempt return `RequestNotSentError` and explicitly confirm
that the code was not executed. If a write was attempted, the result remains a
general `TimeoutError` because FreeCAD may have started the operation.

The workbench limits a returned value to a 1,000,000-byte structural budget
and portable XML-RPC/JSON values. A result exceeding that budget, including a
large screenshot, returns `ResultValidationError`. The operation may
already have modified the document when this error is
reported. Captured stdout and stderr are independently limited and marked when
truncated. Characters that XML cannot represent, such as a null byte, are
rendered as visible escape sequences in captured output.

## Container networking

### Docker Desktop Configuration

Docker Desktop forwards `host.docker.internal` to services listening on the
host loopback interface. This example sets up networking only. The
container must also receive the existing bridge pairing credential. Pairing on
the host does not automatically provision the container, and a portable secure
provisioning procedure has not yet been validated. Run the MCP server on the
host until the container's credential has been provisioned securely.

```json
{
  "mcpServers": {
    "freecad": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "-e", "FREECAD_MODE=socket",
        "-e", "FREECAD_SOCKET_HOST=host.docker.internal",
        "spkane/freecad-robust-mcp:0.8.2"
      ]
    }
  }
}
```

!!! danger "Do not expose the FreeCAD bridge"
    The bridge requires pairing before accepting Python execution inside FreeCAD.
    Keep it on loopback. Do not rebind ports 9875 or 9876 to `0.0.0.0` or a
    LAN address.

### Linux Docker Engine

The container-to-host setup is not currently supported with Docker Engine on
Linux. `host-gateway` resolves to the host's container-bridge address, but the
FreeCAD bridge listens on loopback. Consequently, adding
`host.docker.internal:host-gateway` does not make the bridge reachable.

Run `freecad-mcp` directly on the Linux host when connecting to a FreeCAD GUI
session. `FREECAD_SOCKET_HOST` selects the address that the MCP server dials. It
does not change the bridge's listening address. Protected remote transport is
required before non-loopback listening can be supported safely.
