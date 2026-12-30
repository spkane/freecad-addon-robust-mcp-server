"""Probe a disposable bridge through concurrent MCP calls in a real Qt host."""

import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from typing import Any
from uuid import uuid4

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from tests.integration.auth_support import integration_credentials
from tests.integration.conftest import requires_gui
from tests.integration.gui_probe import LOADED_BRIDGE

pytestmark = [pytest.mark.integration, pytest.mark.gui, requires_gui]


async def _session(stack: AsyncExitStack, mode: str, port: int) -> ClientSession:
    """Start one real MCP process per transport, sharing the test pairing."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "freecad_mcp.server"],
        env={
            **os.environ,
            "FREECAD_TRANSPORT": "stdio",
            "FREECAD_MODE": mode,
            "FREECAD_SOCKET_HOST": "127.0.0.1",
            f"FREECAD_{mode.upper()}_PORT": str(port),
            "FREECAD_ALLOW_UNSAFE_CODE": "true",
        },
    )
    streams = await stack.enter_async_context(stdio_client(params))
    session = await stack.enter_async_context(ClientSession(*streams))
    await session.initialize()
    return session


async def _status(session: ClientSession) -> dict[str, Any]:
    """Require a bounded authenticated snapshot, including MCP overhead."""
    async with asyncio.timeout(2.5):
        while True:
            result = await session.call_tool("get_connection_status")
            assert not result.is_error
            status = result.structured_content
            assert status and status["connected"] and status["gui_available"], status
            assert "private_probe" not in json.dumps(status)
            # Only retry an indeterminate review sample, never a wrong decision.
            if status["health"]["pending_review"] is not None:
                return status["health"]
            await asyncio.sleep(0.05)


async def _blocked_gui(clients: list[ClientSession]) -> None:
    """One call blocks the GUI and the other queues. Both clients must respond."""
    async with asyncio.TaskGroup() as tasks:
        calls = [
            tasks.create_task(client.call_tool("get_freecad_version"))
            for client in clients
        ]
        async with asyncio.timeout(5):
            while True:
                snapshots = await asyncio.gather(*map(_status, clients))
                if all(
                    s["queue_depth"] == 1 and (s["work_elapsed_ms"] or 0) > 100
                    for s in snapshots
                ):
                    break
                await asyncio.sleep(0.05)
        assert all(not call.done() for call in calls)
        for snapshot in snapshots:
            assert snapshot["last_gui_tick_age_ms"] >= snapshot["work_elapsed_ms"]
            assert snapshot["pending_review"] is False
    assert all(not call.result().is_error for call in calls)


async def _pending_dialog(
    clients: list[ClientSession], control: XmlRpcBridge, name: str
) -> None:
    """Confirm a visible dialog through the control bridge, then deny only our probe."""
    dialog = f"dialog = getattr(FreeCAD, {name!r})._review_controller._dialog\n"
    async with asyncio.TaskGroup() as tasks:
        call = tasks.create_task(
            clients[0].call_tool(
                "execute_python", {"code": "_result_ = 'private_probe'"}
            )
        )
        async with asyncio.timeout(6):
            while True:
                shown = await control.execute_python(
                    dialog + "_result_ = dialog is not None and dialog.isVisible()"
                )
                assert shown.success
                if shown.result:
                    break
                await asyncio.sleep(0.05)
        for snapshot in await asyncio.gather(*map(_status, clients)):
            assert snapshot["pending_review"] is True
            assert snapshot["work_elapsed_ms"] is None
        assert not call.done()
        denied = await control.execute_python(dialog + "dialog.reject()")
        assert denied.success
    result = call.result().structured_content
    assert result and not result["success"] and "denied" in result["stderr"].lower()
    assert (await _status(clients[0]))["pending_review"] is False


@pytest.mark.asyncio
async def test_same_client_health_during_gui_work_and_review() -> None:
    """Keep the control bridge intact and delay only a disposable bridge's first task."""
    name = f"_mcp_health_{uuid4().hex}"
    control = XmlRpcBridge(port=get_config().xmlrpc_port, **integration_credentials())
    await control.connect()
    try:
        started = await control.execute_python(
            LOADED_BRIDGE
            + f"""
import time
plugin = bridge_server.FreecadMCPPlugin(host="127.0.0.1", port=0, xmlrpc_port=0)
setattr(FreeCAD, {name!r}, plugin)
plugin.start()
plugin._review_controller._policy.configure("execute_python", require_review=True)
original = plugin._execute_code_sync
def pause_once(*args, **kwargs):
    plugin._execute_code_sync = original
    time.sleep(3.5)
    return original(*args, **kwargs)
plugin._execute_code_sync = pause_once
_result_ = {{"socket":plugin._socket_server.sockets[0].getsockname()[1],
             "xmlrpc":plugin._xmlrpc_server.server_address[1], "instance":plugin.instance_id}}
"""
        )
        assert started.success, started.error_traceback
        async with AsyncExitStack() as stack:
            clients = [
                await _session(stack, mode, started.result[mode])
                for mode in ("socket", "xmlrpc")
            ]
            for client in clients:
                assert (await _status(client))["instance_id"] == started.result[
                    "instance"
                ]
            await _blocked_gui(clients)
            await _pending_dialog(clients, control, name)
    finally:
        stopped = await control.execute_python(
            LOADED_BRIDGE
            + f"""
plugin = getattr(FreeCAD, {name!r}, None)
if plugin is not None:
    plugin.stop()
    delattr(FreeCAD, {name!r})
running_bridge._update_status_widget()
"""
        )
        await control.disconnect()
        assert stopped.success, stopped.error_traceback
