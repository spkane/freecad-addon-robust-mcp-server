"""FreeCAD Robust MCP Server - Main entry point.

This module provides the main Robust MCP Server implementation for FreeCAD
integration with AI assistants (Claude, GPT, and other MCP-compatible tools).
It exposes tools, resources, and prompts for interacting with FreeCAD.

Features:
    - Full Python console access (GUI and headless modes)
    - Document and object management
    - PartDesign workflow (sketches, pads, pockets, fillets)
    - Import/export (STEP, STL, OBJ, IGES)
    - Macro management
    - Screenshot capture
    - Multiple connection modes (embedded, XML-RPC, socket)

Example:
    Run as a module::

        $ python -m freecad_mcp.server

    Or use the installed command::

        $ freecad-mcp

    With environment variables::

        $ FREECAD_MODE=socket FREECAD_SOCKET_HOST=localhost freecad-mcp

    Show help::

        $ freecad-mcp --help
"""

import argparse
import logging
import os
import secrets
import sys
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from typing import TYPE_CHECKING, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from freecad_mcp.bridge.authentication import credentials_from_config
from freecad_mcp.config import (
    DEFAULT_FREECAD_MODE,
    FreecadMode,
    ServerConfig,
    TransportType,
    get_config,
)
from freecad_mcp.errors import CONNECTION_HINT, BridgeStateError

if TYPE_CHECKING:
    from freecad_mcp.bridge.base import FreecadBridge

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Generate unique instance ID at module load time
# This ID is stable for the lifetime of this server process
INSTANCE_ID: str = str(uuid.uuid4())

# Global bridge instance (initialized on startup via lifespan)
_bridge: Any = None


def get_instance_id() -> str:
    """Get the unique instance ID for this Robust MCP Server process.

    Returns:
        The UUID string that uniquely identifies this server instance.
    """
    return INSTANCE_ID


async def get_bridge() -> "FreecadBridge":
    """Get the active FreeCAD bridge.

    Returns:
        The active FreecadBridge instance.

    Raises:
        RuntimeError: If bridge is not initialized.
    """
    if _bridge is None:
        raise BridgeStateError(f"FreeCAD bridge not initialized. {CONNECTION_HINT}")
    return _bridge


def get_package_version() -> str:
    """Return the installed package version for MCP server metadata.

    Returns:
        The installed distribution version, or a source-tree fallback when the
        package metadata is unavailable.
    """
    try:
        return distribution_version("freecad-robust-mcp")
    except PackageNotFoundError:
        return "0.0.0.dev0+unknown"


def build_http_transport_security(
    config: ServerConfig,
) -> TransportSecuritySettings:
    """Build DNS-rebinding protection from the configured HTTP allowlists.

    Args:
        config: Validated server configuration.

    Returns:
        Transport security settings for the MCP HTTP server.
    """
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=config.http_allowed_hosts,
        allowed_origins=config.http_allowed_origins,
    )


@asynccontextmanager
async def lifespan(_server: MCPServer[Any]) -> AsyncIterator[None]:
    """Manage FreeCAD bridge lifecycle.

    This async context manager initializes the FreeCAD bridge on startup
    and disconnects it on shutdown.

    Args:
        _server: The MCP server instance (unused).

    Yields:
        None - the bridge is stored in the global _bridge variable.
    """
    global _bridge
    config = get_config()

    logger.info("Initializing FreeCAD bridge...")

    if config.mode == FreecadMode.EMBEDDED:
        from freecad_mcp.bridge.embedded import EmbeddedBridge

        _bridge = EmbeddedBridge(
            freecad_path=str(config.freecad_path) if config.freecad_path else None,
            execution_timeout_ms=config.timeout_ms,
        )
        logger.info("Using embedded bridge (headless mode)")

    elif config.mode == FreecadMode.XMLRPC:
        from freecad_mcp.bridge.xmlrpc import XmlRpcBridge

        client_id, signer = credentials_from_config(config)
        _bridge = XmlRpcBridge(
            host=config.socket_host,
            port=config.xmlrpc_port,
            execution_timeout_ms=config.timeout_ms,
            client_id=client_id,
            signer=signer,
        )
        logger.info(
            "Using XML-RPC bridge: %s:%d", config.socket_host, config.xmlrpc_port
        )

    else:  # SOCKET mode
        from freecad_mcp.bridge.socket import SocketBridge

        client_id, signer = credentials_from_config(config)
        _bridge = SocketBridge(
            host=config.socket_host,
            port=config.socket_port,
            execution_timeout_ms=config.timeout_ms,
            client_id=client_id,
            signer=signer,
        )
        logger.info(
            "Using socket bridge: %s:%d", config.socket_host, config.socket_port
        )

    try:
        await _bridge.connect()
    except ConnectionError:
        _bridge = None
        if config.mode != FreecadMode.EMBEDDED:
            logger.error(CONNECTION_HINT)
        raise
    logger.info("FreeCAD bridge connected")

    # Log FreeCAD version
    try:
        if config.mode == FreecadMode.EMBEDDED:
            version = await _bridge.get_freecad_version()
        else:
            status = await _bridge.get_status()
            if not status.connected:
                raise ConnectionError(status.error or "Bridge health unavailable")
            version = {
                "version": status.freecad_version,
                "gui_available": status.gui_available,
            }
        logger.info(
            "FreeCAD %s (GUI: %s)",
            version.get("version", "unknown"),
            {True: "available", False: "headless"}.get(
                version.get("gui_available"), "unknown"
            ),
        )
    except Exception as e:
        logger.warning("Could not get FreeCAD version: %s", e)

    try:
        yield
    finally:
        # Shutdown
        if _bridge:
            logger.info("Disconnecting FreeCAD bridge...")
            await _bridge.disconnect()
            _bridge = None


# Profile selection is fixed for this server, including all HTTP sessions.
_tool_profiles = get_config().tool_profiles
mcp = MCPServer(
    name="freecad-mcp",
    title="FreeCAD Robust MCP Server",
    instructions=(
        "This server exposes selected tool profiles. Check freecad://discovery "
        "for registered tools, schemas and workflows. Use internal names and "
        "explicit doc_name when several documents are open. Lengths in mm, "
        "angles in degrees unless specified. Respect local review and stop on "
        "denial. Do not replay uncertain edits after timeouts. Verify changes."
        if _tool_profiles is not None
        else "Read freecad://discovery for session tool search and individual schemas. "
        "Use supplied internal names directly when unambiguous. Look up missing "
        "targets before edits. Pass doc_name if several documents are open. "
        "Lengths in mm, angles in degrees unless specified. Use Part for "
        "standalone shapes. In a PartDesign Body, Pad adds material and Pocket "
        "removes it. Sketch point indices are 1=start, 2=end, 3=center. Prefer "
        "typed tools. Respect local review and stop on denial. After timeout, poll "
        "get_operation_status with the original ID. Do not replay uncertain edits. "
        "Verify changes with inspect_object or validate_document."
    ),
    description="Connect AI assistants to FreeCAD through a robust bridge.",
    version=get_package_version(),
    lifespan=lifespan,
)


def register_all_components() -> None:
    """Register all MCP components (tools, resources, prompts)."""
    # Register tools
    from freecad_mcp.tools import register_all_tools

    register_all_tools(
        mcp,
        get_bridge,
        allow_unsafe_code=get_config().allow_unsafe_code,
        profiles=_tool_profiles,
    )

    # Register resources
    from freecad_mcp.resources import register_resources

    register_resources(mcp, get_bridge, profiles=_tool_profiles)

    # Register prompts
    from freecad_mcp.prompts import register_prompts

    register_prompts(mcp, get_bridge)


# Register all components
register_all_components()


def _set_cli_environment(name: str, value: str) -> None:
    """Ensure a CLI value overrides all case variants of an environment key."""
    for existing in list(os.environ):
        if existing.lower() == name.lower() and existing != name:
            del os.environ[existing]
    os.environ[name] = value


def _effective_mode() -> str:
    """Read mode using the same case-insensitive environment order as settings."""
    mode = DEFAULT_FREECAD_MODE.value
    for name, value in os.environ.items():
        if name.lower() == "freecad_mode":
            mode = value
    return mode


async def check_freecad_connection(
    mode: str | None = None, host: str | None = None, port: int | None = None
) -> bool:
    """Test FreeCAD bridge connection.

    Args:
        mode: Connection mode override (xmlrpc, socket, embedded).
        host: Host override for connection.
        port: Port override for connection.

    Returns:
        True if connection successful, False otherwise.
    """
    # Apply overrides to env
    if mode:
        _set_cli_environment("FREECAD_MODE", mode)
    if host:
        _set_cli_environment("FREECAD_SOCKET_HOST", host)
    if port:
        if _effective_mode() == "xmlrpc":
            _set_cli_environment("FREECAD_XMLRPC_PORT", str(port))
        else:
            _set_cli_environment("FREECAD_SOCKET_PORT", str(port))

    config = get_config()
    print(f"Testing connection to FreeCAD ({config.mode.value} mode)...")

    try:
        bridge: FreecadBridge
        if config.mode == FreecadMode.EMBEDDED:
            from freecad_mcp.bridge.embedded import EmbeddedBridge

            bridge = EmbeddedBridge(
                freecad_path=(
                    str(config.freecad_path) if config.freecad_path else None
                ),
                execution_timeout_ms=config.timeout_ms,
            )
        elif config.mode == FreecadMode.XMLRPC:
            from freecad_mcp.bridge.xmlrpc import XmlRpcBridge

            client_id, signer = credentials_from_config(config)
            bridge = XmlRpcBridge(
                host=config.socket_host,
                port=config.xmlrpc_port,
                execution_timeout_ms=config.timeout_ms,
                client_id=client_id,
                signer=signer,
            )
            print(f"  Host: {config.socket_host}:{config.xmlrpc_port}")
        else:
            from freecad_mcp.bridge.socket import SocketBridge

            client_id, signer = credentials_from_config(config)
            bridge = SocketBridge(
                host=config.socket_host,
                port=config.socket_port,
                execution_timeout_ms=config.timeout_ms,
                client_id=client_id,
                signer=signer,
            )
            print(f"  Host: {config.socket_host}:{config.socket_port}")

        await bridge.connect()
        version_info = await bridge.get_freecad_version()
        await bridge.disconnect()

        print("✓ Connection successful!")
        print(f"  FreeCAD version: {version_info.get('version', 'unknown')}")
        print(f"  GUI available: {version_info.get('gui_available', 'unknown')}")
        return True
    except Exception as e:
        print(f"✗ Connection failed: {e}")
        return False


def apply_cli_args_to_env(args: argparse.Namespace) -> None:
    """Apply CLI arguments as environment variables.

    CLI arguments override existing environment variables.

    Args:
        args: Parsed command-line arguments.
    """
    if args.mode:
        _set_cli_environment("FREECAD_MODE", args.mode)
    if args.transport:
        _set_cli_environment("FREECAD_TRANSPORT", args.transport)
    if args.host:
        _set_cli_environment("FREECAD_SOCKET_HOST", args.host)
    if args.port:
        # Set appropriate port based on mode
        if _effective_mode() == "xmlrpc":
            _set_cli_environment("FREECAD_XMLRPC_PORT", str(args.port))
        else:
            _set_cli_environment("FREECAD_SOCKET_PORT", str(args.port))
    if args.http_port:
        _set_cli_environment("FREECAD_HTTP_PORT", str(args.http_port))
    if args.log_level:
        _set_cli_environment("FREECAD_LOG_LEVEL", args.log_level)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed arguments namespace.
    """
    parser = argparse.ArgumentParser(
        prog="freecad-mcp",
        description="FreeCAD Robust MCP Server - Connect AI assistants to FreeCAD",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment Variables:
  FREECAD_MODE           Connection mode: xmlrpc, socket, or embedded
                         (default: socket)
  FREECAD_SOCKET_HOST    Host for socket/XML-RPC connection (default: localhost)
  FREECAD_SOCKET_PORT    Port for socket connection (default: 9876)
  FREECAD_XMLRPC_PORT    Port for XML-RPC connection (default: 9875)
  FREECAD_TRANSPORT      Transport type: stdio or http (default: stdio)
  FREECAD_HTTP_HOST      Bind address for HTTP transport (default: 127.0.0.1)
  FREECAD_HTTP_PORT      Port for HTTP transport (default: 8000)
  FREECAD_HTTP_API_KEY   Required bearer key for HTTP transport
  FREECAD_HTTP_ALLOWED_HOSTS
                         JSON array of accepted Host values
  FREECAD_HTTP_ALLOWED_ORIGINS
                         JSON array of accepted browser Origin values
  FREECAD_LOG_LEVEL      Logging level: DEBUG, INFO, WARNING, ERROR
                         (default: INFO)

Examples:
  # Start with default settings (socket mode, stdio transport)
  freecad-mcp

  # Use XML-RPC mode
  FREECAD_MODE=xmlrpc freecad-mcp

  # Use local HTTP transport
  # Generate a key, store it securely, then set FREECAD_HTTP_API_KEY.
  freecad-mcp --generate-http-api-key
  FREECAD_TRANSPORT=http FREECAD_HTTP_PORT=8080 freecad-mcp

  # Use a custom local socket port. Set the GUI workbench Socket Port
  # preference to the same value, or set FREECAD_SOCKET_PORT for headless FreeCAD.
  FREECAD_SOCKET_PORT=9877 freecad-mcp

Prerequisites:
  The FreeCAD Robust MCP Bridge must be running before starting this server.
  Start it via:
    - FreeCAD GUI: Install Robust MCP Bridge workbench, enable auto-start
    - Headless: just freecad::run-headless
    - Development: just freecad::run-gui
""",
    )

    parser.add_argument(
        "--version",
        action="store_true",
        help="Show version information and exit",
    )

    parser.add_argument(
        "--generate-http-api-key",
        action="store_true",
        help="Generate an HTTP API key and exit; store the output securely",
    )
    parser.add_argument(
        "--pair-bridge",
        action="store_true",
        help="Create a private per-user FreeCAD bridge credential and exit",
    )

    parser.add_argument(
        "--check",
        action="store_true",
        help="Test FreeCAD connection and exit (doesn't start MCP server)",
    )

    parser.add_argument(
        "--mode",
        choices=["xmlrpc", "socket", "embedded"],
        help="Connection mode (overrides FREECAD_MODE env var)",
    )

    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        help="Transport type (overrides FREECAD_TRANSPORT env var)",
    )

    parser.add_argument(
        "--host",
        help="Host for FreeCAD connection (overrides FREECAD_SOCKET_HOST)",
    )

    parser.add_argument(
        "--port",
        type=int,
        help="Port for FreeCAD connection (mode-dependent)",
    )

    parser.add_argument(
        "--http-port",
        type=int,
        help="Port for HTTP transport (overrides FREECAD_HTTP_PORT)",
    )

    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (overrides FREECAD_LOG_LEVEL)",
    )

    return parser.parse_args()


def main() -> None:
    """Run the FreeCAD Robust MCP Server."""
    # Parse arguments first - this handles --help without connecting to FreeCAD
    args = parse_args()

    if args.generate_http_api_key:
        print(secrets.token_urlsafe(32))
        return

    if args.pair_bridge:
        from freecad_mcp.bridge.credential_store import create_credential

        client_id = create_credential()
        print(f"Bridge pairing created for client {client_id}.")
        return

    # Handle --version
    if args.version:
        print(f"freecad-mcp {get_package_version()}")
        print(f"Instance ID: {INSTANCE_ID}")
        sys.exit(0)

    # Handle --check (test connection without starting MCP server)
    if args.check:
        import asyncio

        success = asyncio.run(
            check_freecad_connection(mode=args.mode, host=args.host, port=args.port)
        )
        sys.exit(0 if success else 1)

    # Apply CLI arguments as environment variables (they override existing ones)
    apply_cli_args_to_env(args)

    # Now get config (which reads from environment)
    config = get_config()

    # Set up logging
    logging.getLogger().setLevel(config.log_level)

    # Print instance ID to stderr only for test automation (when env var is set).
    # This avoids unwanted output during normal use.
    # Must use stderr because stdout is reserved for JSON-RPC in stdio mode.
    if os.environ.get("FREECAD_MCP_TESTING"):
        print(f"FREECAD_MCP_INSTANCE_ID={INSTANCE_ID}", file=sys.stderr, flush=True)

    logger.info("Starting FreeCAD Robust MCP Server")
    if config.allow_unreviewed_file_operations:
        logger.warning(
            "File operation review is disabled by local server configuration; "
            "authorized clients can access files without a FreeCAD review."
        )
    logger.info("Instance ID: %s", INSTANCE_ID)
    logger.info("Mode: %s", config.mode.value)
    logger.info("Transport: %s", config.transport.value)

    # Run the server
    if config.transport == TransportType.HTTP:
        import uvicorn

        from freecad_mcp.http_auth import ApiKeyMiddleware

        if config.http_api_key is None:
            raise RuntimeError("HTTP transport requires FREECAD_HTTP_API_KEY")
        app = mcp.streamable_http_app(
            host=config.http_host,
            transport_security=build_http_transport_security(config),
        )
        authenticated_app = ApiKeyMiddleware(
            app, config.http_api_key.get_secret_value()
        )
        logger.info(
            "Starting HTTP transport on %s:%d", config.http_host, config.http_port
        )
        uvicorn.run(
            authenticated_app,
            host=config.http_host,
            port=config.http_port,
            log_level=mcp.settings.log_level.lower(),
        )
    else:
        logger.info("Starting stdio transport")
        logger.info(
            "Waiting for MCP client connection (FreeCAD connection tested on first request)..."
        )
        logger.info(
            "Tip: Use 'freecad-mcp --check' to test FreeCAD connection directly"
        )
        mcp.run()


if __name__ == "__main__":
    main()
