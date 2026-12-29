# Python API

Use this reference when developing the Python server or a bridge adapter.
The signatures and docstrings come from the installed source. For model-facing
parameters, see the [MCP tools](../guide/tools.md). For deployment settings,
see [configuration](../getting-started/configuration.md).

## Server lifecycle

::: freecad_mcp.server
    options:
      members:
        - mcp
        - get_bridge
        - lifespan
        - register_all_components
        - check_freecad_connection
        - main

<a id="configuration-api-reference"></a>

## Configuration

::: freecad_mcp.config

<a id="bridge-api-reference"></a>

## Bridge interfaces

The network adapters use the same base interface. Embedded execution
requires a compatible Linux FreeCAD runtime. See
[connection modes](../guide/connection-modes.md) for limitations.

### Base classes

::: freecad_mcp.bridge.base

### Socket bridge

::: freecad_mcp.bridge.socket

### XML-RPC bridge

::: freecad_mcp.bridge.xmlrpc

### Embedded bridge

::: freecad_mcp.bridge.embedded
