"""Probe a disposable bridge through concurrent MCP calls in a real Qt host."""

import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, Any, cast
from uuid import uuid4

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from freecad_mcp.bridge.xmlrpc import XmlRpcBridge
from freecad_mcp.config import get_config
from freecad_mcp.tools.operations import OPERATION_META
from tests.integration.auth_support import integration_credentials
from tests.integration.conftest import requires_gui
from tests.integration.gui_probe import LOADED_BRIDGE

if TYPE_CHECKING:
    from mcp_types import RequestParamsMeta

pytestmark = [pytest.mark.integration, pytest.mark.gui, requires_gui]


async def _session(
    stack: AsyncExitStack, mode: str, port: int, *, timeout_ms: int = 30000
) -> ClientSession:
    """Start one real MCP process per transport, sharing the test pairing."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "freecad_mcp.server"],
        env={
            **os.environ,
            "FREECAD_TRANSPORT": "stdio",
            "FREECAD_MODE": mode,
            "FREECAD_TIMEOUT_MS": str(timeout_ms),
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


async def _operation(client: ClientSession, key: str, *, cancel: bool = False) -> str:
    """Check one operation through its originating MCP channel."""
    reply = await client.call_tool(
        "cancel_operation" if cancel else "get_operation_status", {"operation_id": key}
    )
    assert not reply.is_error and reply.structured_content
    return reply.structured_content["state"]


async def _reserve(client: ClientSession, tool: str, **budgets: int) -> str:
    """Request an ID before starting the tool under test."""
    reply = await client.call_tool("prepare_operation", {"tool_name": tool, **budgets})
    assert not reply.is_error and reply.structured_content["state"] == "reserved"
    return reply.structured_content["operation_id"]


async def _cancel_queued(
    control: XmlRpcBridge, name: str, busy: ClientSession, queued: ClientSession
) -> None:
    """Attempt a duplicate and withdraw a real mutation before Qt dispatch."""
    document = "NeverCreated" + uuid4().hex
    key = await _reserve(queued, "create_document")
    running = await _reserve(busy, "get_freecad_version")
    assert (
        await control.execute_python(
            f"p = getattr(FreeCAD, {name!r})\np._execute_code_sync = p.pause_once"
        )
    ).success
    async with asyncio.TaskGroup() as tasks:
        first = tasks.create_task(
            busy.call_tool(
                "get_freecad_version",
                meta=cast("RequestParamsMeta", {OPERATION_META: running}),
            )
        )
        async with asyncio.timeout(3):
            while True:
                if await _operation(busy, running) == "running":
                    break
                await asyncio.sleep(0.04)
            while True:
                if (await _status(busy))["work_elapsed_ms"] is not None:
                    break
                await asyncio.sleep(0.04)
            mutation = tasks.create_task(
                queued.call_tool(
                    "create_document",
                    {"name": document},
                    meta=cast("RequestParamsMeta", {OPERATION_META: key}),
                )
            )
            while True:
                if await _operation(queued, key) == "queued":
                    break
                await asyncio.sleep(0.04)
            assert await _operation(busy, running, cancel=True) == "running"
            assert await _operation(busy, key, cancel=True) == "unknown"
            duplicate = await queued.call_tool(
                "create_document",
                {"name": document},
                meta=cast("RequestParamsMeta", {OPERATION_META: key}),
            )
            assert duplicate.is_error
            assert await _operation(queued, key, cancel=True) == "cancelled"
    assert not first.result().is_error and mutation.result().is_error
    assert await _operation(queued, key) == "cancelled"
    assert await _operation(busy, running) == "succeeded"
    checked = await control.execute_python(
        f"_result_ = {document!r} not in FreeCAD.listDocuments()"
    )
    assert checked.success and checked.result


async def _pending_dialog(
    clients: list[ClientSession],
    control: XmlRpcBridge,
    name: str,
    *,
    approve: bool = False,
) -> None:
    """Exercise denial or a slow approved call on our disposable bridge."""
    key = await _reserve(
        clients[0], "execute_python", wait_timeout_ms=1000, retain_result=True
    )
    args = {"operation_id": key}

    code = "_result_ = 'private_probe'"
    if approve:
        code = (
            "import sys, time\nprint('first')\nprint('warning', file=sys.stderr)\n"
            f"time.sleep(4.5)\nprint('last')\np=getattr(FreeCAD, {name!r})\np.calls=getattr(p,'calls',0)+1\n"
            + code
        )
    dialog = f"dialog = getattr(FreeCAD, {name!r})._review_controller._dialog\n"
    async with asyncio.TaskGroup() as tasks:
        call = tasks.create_task(
            clients[0].call_tool(
                "execute_python",
                {"code": code},
                meta=cast("RequestParamsMeta", {OPERATION_META: key}),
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
        assert await _operation(clients[0], key, cancel=True) == "awaiting_approval"
        assert not call.done()
        decision = await control.execute_python(
            dialog + ("dialog.accept()" if approve else "dialog.reject()")
        )
        assert decision.success
    result = call.result().structured_content
    if approve:
        assert result and not result["success"]
        assert await _operation(clients[0], key) in ("running", "succeeded")
        out, err, foreign = await asyncio.gather(
            clients[0].call_tool("get_operation_result", {**args, "stream": "stdout"}),
            clients[0].call_tool("get_operation_result", {**args, "stream": "stderr"}),
            clients[1].call_tool("get_operation_result", {**args, "stream": "stdout"}),
        )
        assert out.structured_content["data"] == "first\n"
        assert not out.structured_content["complete"]
        assert err.structured_content["data"] == "warning\n"
        assert foreign.structured_content == {"available": False}
        check = await control.execute_python(
            f"_result_ = getattr(FreeCAD, {name!r}).calls"
        )
        assert check.success and check.result == 1
        assert await _operation(clients[0], key) == "succeeded"
        tail = await clients[0].call_tool(
            "get_operation_result",
            {
                **args,
                "stream": "stdout",
                "offset": out.structured_content["next_offset"],
            },
        )
        assert tail.structured_content["data"] == "last\n"
        assert tail.structured_content["complete"]
        page = await clients[0].call_tool("get_operation_result", args)
        assert json.loads(page.structured_content["data"]) == "private_probe"
        return
    assert result and not result["success"] and "denied" in result["stderr"].lower()
    assert (await _status(clients[0]))["pending_review"] is False
    assert await _operation(clients[0], key) == "denied"
    page = await clients[0].call_tool("get_operation_result", args)
    assert page.structured_content == {"available": False}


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
plugin.pause_once = pause_once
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
            await _pending_dialog(clients, control, name, approve=True)
            await _cancel_queued(control, name, clients[0], clients[1])
            await _cancel_queued(control, name, clients[1], clients[0])
            for mode in ("socket", "xmlrpc"):
                async with AsyncExitStack() as short_stack:
                    short = await _session(
                        short_stack, mode, started.result[mode], timeout_ms=1000
                    )
                    key = await _reserve(short, "get_freecad_version")
                    armed = await control.execute_python(
                        f"p = getattr(FreeCAD, {name!r})\np._execute_code_sync = p.pause_once"
                    )
                    assert armed.success
                    timed_out = await short.call_tool(
                        "get_freecad_version",
                        meta=cast("RequestParamsMeta", {OPERATION_META: key}),
                    )
                    assert timed_out.is_error
                    assert await _operation(short, key) in ("running", "succeeded")
                    # Wait for the GUI thread before arming the next delay.
                    assert (await control.execute_python("_result_ = True")).success
                    assert await _operation(short, key) == "succeeded"
            retained = await _reserve(
                clients[0], "get_freecad_version", retain_result=True
            )
            version = await clients[0].call_tool(
                "get_freecad_version",
                meta=cast("RequestParamsMeta", {OPERATION_META: retained}),
            )
            page = await clients[0].call_tool(
                "get_operation_result", {"operation_id": retained}
            )
            assert (
                json.loads(page.structured_content["data"])
                == version.structured_content
            )
            reservations = [
                await _reserve(client, "create_document") for client in clients
            ]
            restart = await control.execute_python(f"""
plugin = getattr(FreeCAD, {name!r})
plugin._port = plugin._socket_server.sockets[0].getsockname()[1]
plugin._xmlrpc_port = plugin._xmlrpc_server.server_address[1]
plugin.stop()
plugin.start()
_result_ = plugin.instance_id
""")
            assert restart.success and restart.result != started.result["instance"]
            for client, key in zip(clients, reservations, strict=True):
                # Neither ordinary call gets an explicit probe or reservation.
                document = "Rejected" + uuid4().hex
                rejected = await client.call_tool("create_document", {"name": document})
                assert rejected.is_error
                assert not (await client.call_tool("get_freecad_version")).is_error
                check = await control.execute_python(
                    f"_result_ = {document!r} not in FreeCAD.listDocuments()"
                )
                assert check.success and check.result
                assert (await _status(client))["instance_id"] == restart.result
                assert await _operation(client, key) == "unknown"
                stale = await client.call_tool(
                    "create_document",
                    {"name": "StaleReservation"},
                    meta=cast("RequestParamsMeta", {OPERATION_META: key}),
                )
                assert stale.is_error
                fresh = await _reserve(client, "create_document")
                assert await _operation(client, fresh) == "reserved"
            stale_page = await clients[0].call_tool(
                "get_operation_result", {"operation_id": retained}
            )
            assert stale_page.structured_content == {"available": False}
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
