"""Verify the private result channel against both real FreeCAD listeners."""

import asyncio
import json

import pytest

from freecad_mcp.bridge.operations import Operation, current_operation
from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from tests.integration.auth_support import integration_credentials

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("adapter", [SocketBridge, XmlRpcBridge])
async def test_result_pages(adapter: type[SocketBridge | XmlRpcBridge]) -> None:
    """Read independent pages, retaining the original synchronous payload."""
    config = get_config()
    port = config.socket_port if adapter is SocketBridge else config.xmlrpc_port
    bridge = adapter(host=config.socket_host, port=port, **integration_credentials())
    await bridge.connect()
    try:
        status = await bridge.get_status()
        assert status.health and status.health["operation_results"]
        op = Operation(
            b"test", status.health["instance_id"], "execute_python", retain_result=True
        )
        token = current_operation.set(op)
        try:
            reply = await bridge.execute_python(
                "import sys\nprint('Ω'*70000)\nsys.stderr.write('a\\r\\nb\\rc')\n_result_ = 'box'*4000"
            )
        finally:
            current_operation.reset(token)
        assert reply.success and reply.result == "box" * 4000
        assert reply.stdout == "Ω" * 70000 + "\n"
        assert op.page_dispatch is not None
        first, second, end, err = await asyncio.gather(
            bridge.read_dispatch(op.page_dispatch, "result", 0, 8192),
            bridge.read_dispatch(op.page_dispatch, "result", 8192, 8192),
            bridge.read_dispatch(op.page_dispatch, "stdout", 65535, 1),
            bridge.read_dispatch(op.page_dispatch, "stderr", 0, 10),
        )
        assert json.loads(first["data"] + second["data"]) == reply.result
        assert first["complete"] and not first["truncated"]
        assert (
            end["data"] == "Ω" and end["truncated"] and end["retained_chars"] == 65536
        )
        assert err["data"] == "a\r\nb\rc" and not err["truncated"]
    finally:
        await bridge.disconnect()
