# Connecting an installed Robust MCP Bridge

Use this checklist after installing the FreeCAD workbench. It covers first
startup and connection checks. The [installation guide](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/getting-started/installation/)
covers server installation, alternate layouts and upgrades.

1. Install the **Robust MCP Server** separately under the same account as
   FreeCAD. Pair once with `freecad-mcp --pair-bridge`. Keep existing credentials
   when updating. A paired client can run Python with your user permissions.
2. In FreeCAD, select **Robust MCP Bridge** and click **Start MCP Bridge**.
   Check the status indicator for listener errors.
3. In the environment containing the server, run `freecad-mcp --version`
   and `freecad-mcp --check`. For a source checkout, prefix these commands
   and the pairing command with `uv run`.
4. [Configure your assistant](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/getting-started/configuration/#mcp-client-configuration)
   and ask it for the FreeCAD version. Stop the bridge when finished.

See [connection troubleshooting](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/guide/connection-modes/),
[approvals](https://spkane.github.io/freecad-addon-robust-mcp-server/latest/guide/security/)
and [support](https://github.com/spkane/freecad-addon-robust-mcp-server/issues).
