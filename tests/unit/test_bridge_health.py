"""Test deadline, compatibility and disclosure limits for listener probes."""

import asyncio
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from freecad_mcp.bridge.health import probe_status
from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge


@pytest.mark.parametrize("bridge_class", [SocketBridge, XmlRpcBridge])
async def test_probe_has_independent_deadline(bridge_class: Any) -> None:
    """A stalled probe times out without disconnecting or exposing internal errors."""
    bridge = bridge_class(timeout=0.05)
    bridge._connected = True
    stalled = asyncio.Event()

    async def probe(_budget: float) -> None:
        await stalled.wait()

    bridge._probe_health = probe
    async with asyncio.timeout(1):
        status = await bridge.get_status()
    assert not status.connected and status.health is None
    assert "timed out" in status.error
    assert bridge._connected


async def test_health_allowlist_and_legacy_ping() -> None:
    """Discard extra fields and never forward provider exceptions or invalid values."""
    reply: dict[str, Any] = {"pong": True, "instance_id": str(uuid4())}
    probe = AsyncMock(return_value=reply)
    legacy = await probe_status("socket", probe, 30)
    probe.assert_awaited_once_with(2.0)
    assert legacy.connected and legacy.health is None and legacy.gui_available is None
    reply.update(
        listeners={"socket": "running", "xmlrpc": "disabled", "error": "private"},
        queue_depth=1,
        last_gui_tick_age_ms=23.0,
        work_elapsed_ms=None,
        pending_review=None,
        gui_available=True,
        freecad_version="1.0.2",
        dialog_title="private",
        code="private",
    )
    status = await probe_status("socket", probe, 30)
    assert (
        status.connected and status.health and status.health["pending_review"] is None
    )
    assert "private" not in repr(status)
    reply["freecad_version"] = "/private/file"
    probe.side_effect = [reply, RuntimeError("/private/key")]
    for _ in range(2):
        failed = await probe_status("socket", probe, 30)
        assert not failed.connected and failed.health is None
        assert "private" not in repr(failed)
