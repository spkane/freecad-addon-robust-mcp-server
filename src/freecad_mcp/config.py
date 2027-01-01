"""Configuration management for FreeCAD Robust MCP Server.

This module handles all configuration settings for the Robust MCP Server,
including FreeCAD connection settings, execution limits, and logging.
"""

import os
from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ToolProfile = Literal[
    "core",
    "modeling",
    "parametric",
    "manufacturing",
    "printing",
    "drawing",
    "development",
]


class FreecadMode(str, Enum):
    """FreeCAD connection mode."""

    EMBEDDED = "embedded"
    SOCKET = "socket"
    XMLRPC = "xmlrpc"


DEFAULT_FREECAD_MODE = FreecadMode.SOCKET

_RETIRED_SETTINGS = {
    "enable_sandbox",
    "allow_file_access",
    "allow_network_access",
    "max_output_size",
}


class TransportType(str, Enum):
    """MCP transport type."""

    STDIO = "stdio"
    HTTP = "http"


class ServerConfig(BaseSettings):
    """Configuration for the FreeCAD Robust MCP Server.

    Settings are loaded from environment variables with the FREECAD_ prefix.
    For example, FREECAD_MODE sets the mode field.

    Attributes:
        mode: Connection mode - 'socket' (default), 'xmlrpc', or 'embedded'.
        freecad_path: Path to FreeCAD's lib directory (for embedded mode).
        socket_host: Hostname for socket/xmlrpc connection.
        socket_port: Port for JSON-RPC socket connection (default 9876).
        xmlrpc_port: Port for XML-RPC connection (default 9875, neka-nat compatible).
        bridge_client_id: Identifier of an explicitly configured bridge client.
        bridge_secret: Shared bridge credential, redacted from configuration output.
        timeout_ms: Default execution timeout in milliseconds.
        transport: MCP transport type.
        http_host: Bind address for HTTP transport.
        http_port: Port for HTTP transport.
        http_allowed_hosts: Accepted HTTP Host header values.
        http_allowed_origins: Accepted browser Origin header values.
        log_level: Logging level.
        tool_profiles: Optional union of tool groups exposed at startup.
        allow_unsafe_code: Register Python and macro tools.
        allow_unreviewed_file_operations: Bypass local review of supported file tools.
    """

    model_config = SettingsConfigDict(
        env_prefix="FREECAD_",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    @model_validator(mode="before")
    @classmethod
    def _reject_retired_settings(cls, data: object) -> object:
        """Reject ineffective controls even when set to their former defaults."""
        # BaseSettings silently drops environment keys without a matching field.
        retired = {f"FREECAD_{name.upper()}" for name in _RETIRED_SETTINGS}
        found = retired.intersection(key.upper() for key in os.environ)
        if isinstance(data, Mapping):
            found.update(_RETIRED_SETTINGS.intersection(data))
        if found:
            names = ", ".join(sorted(found))
            raise ValueError(
                f"Remove retired settings: {names}. They never enforced isolation "
                "or changed FreeCAD bridge output limits."
            )
        return data

    # FreeCAD connection settings
    mode: FreecadMode = DEFAULT_FREECAD_MODE
    freecad_path: Annotated[
        Path | None,
        Field(
            description="Path to FreeCAD's lib directory",
            alias="FREECAD_PATH",
        ),
    ] = None

    # Socket settings (for socket mode)
    socket_host: Annotated[
        str,
        Field(description="Socket/XML-RPC server hostname"),
    ] = "localhost"
    socket_port: Annotated[
        int,
        Field(ge=1, le=65535, description="Socket server port (JSON-RPC)"),
    ] = 9876
    xmlrpc_port: Annotated[
        int,
        Field(ge=1, le=65535, description="XML-RPC server port (neka-nat compatible)"),
    ] = 9875
    bridge_client_id: str | None = None
    bridge_secret: SecretStr | None = None

    # Execution limits
    timeout_ms: Annotated[
        int,
        Field(ge=1000, le=600000, description="Execution timeout in ms"),
    ] = 30000

    # MCP transport settings
    transport: TransportType = TransportType.STDIO
    http_host: Annotated[
        str,
        Field(description="HTTP server bind address"),
    ] = "127.0.0.1"
    http_port: Annotated[
        int,
        Field(ge=1, le=65535, description="HTTP server port"),
    ] = 8000
    http_api_key: SecretStr | None = None
    http_allowed_hosts: list[str] = Field(
        default_factory=lambda: ["127.0.0.1:*", "localhost:*", "[::1]:*"],
        description="Allowed HTTP Host header values",
    )
    http_allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://127.0.0.1:*",
            "http://localhost:*",
            "http://[::1]:*",
        ],
        description="Allowed browser Origin header values",
    )

    # Logging
    log_level: str = "INFO"

    # Disable JSON decoding on the whole field so "null" cannot mean unset.
    tool_profiles: Annotated[
        frozenset[ToolProfile] | None, NoDecode, Field(min_length=1)
    ] = None

    @field_validator("tool_profiles", mode="before")
    @classmethod
    def _parse_tool_profiles(cls, value: object) -> object:
        """Leave empty entries for validation so typos never widen the catalog."""
        if isinstance(value, str):
            return [name.strip() for name in value.split(",")]
        return value

    # Security settings
    allow_unsafe_code: bool = False
    allow_unreviewed_file_operations: bool = False


def get_config() -> ServerConfig:
    """Get the server configuration.

    Returns:
        ServerConfig instance populated from environment variables.
    """
    return ServerConfig()
