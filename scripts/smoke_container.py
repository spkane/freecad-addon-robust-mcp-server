"""Exercise the MCP protocol in a container, optionally using a real bridge."""

from __future__ import annotations

import argparse
import asyncio
import os

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check_image(image: str, *, bridge: bool, desktop: bool = False) -> None:
    """Initialize and list tools; call FreeCAD when a bridge is available."""
    args = ["run", "--rm", "-i"]
    if bridge:
        if desktop:
            # Docker Desktop supplies this name. XML-RPC rejects the forwarded
            # Host header, so exercise the socket transport on desktop hosts.
            args.extend(
                [
                    "-e",
                    "FREECAD_MODE=socket",
                    "-e",
                    "FREECAD_SOCKET_HOST=host.docker.internal",
                ]
            )
        else:
            args.extend(
                [
                    "--network=host",
                    "-e",
                    "FREECAD_MODE=xmlrpc",
                    "-e",
                    "FREECAD_SOCKET_HOST=127.0.0.1",
                ]
            )
        args.extend(["-e", "FREECAD_BRIDGE_CLIENT_ID", "-e", "FREECAD_BRIDGE_SECRET"])
    else:
        args.extend(["-e", "FREECAD_MODE=xmlrpc"])
    args.append(image)
    parameters = StdioServerParameters(
        command="docker", args=args, env=dict(os.environ)
    )
    async with (
        asyncio.timeout(60),
        stdio_client(parameters) as streams,
        ClientSession(*streams) as session,
    ):
        result = await session.initialize()
        if result.server_info.name != "freecad-mcp":
            raise RuntimeError("Unexpected MCP server identity")
        tools = await session.list_tools()
        if not any(tool.name == "get_freecad_version" for tool in tools.tools):
            raise RuntimeError("FreeCAD version tool is missing")
        if bridge:
            response = await session.call_tool("get_freecad_version")
            if response.is_error:
                raise RuntimeError(f"FreeCAD tool call failed: {response}")
            if not response.structured_content or response.structured_content.get(
                "version"
            ) in (None, "", "unknown"):
                raise RuntimeError("FreeCAD tool did not return a version")


def main() -> None:
    """Run the container smoke test from CI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--bridge", action="store_true", help="Use host networking and XML-RPC"
    )
    mode.add_argument(
        "--desktop", action="store_true", help="Use Docker Desktop socket forwarding"
    )
    args = parser.parse_args()
    asyncio.run(
        check_image(
            args.image, bridge=args.bridge or args.desktop, desktop=args.desktop
        )
    )


if __name__ == "__main__":
    main()
