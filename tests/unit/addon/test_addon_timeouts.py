"""Regression tests for workbench execution timeout handling."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import http.client
import importlib
import importlib.util
import json
import socket
import sys
import threading
import time
import types
import xmlrpc.client
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from freecad_mcp.bridge.socket import SocketBridge
from freecad_mcp.bridge.xmlrpc import XmlRpcBridge

if TYPE_CHECKING:
    from collections.abc import Iterator

ADDON_DIR = Path(__file__).parent.parent.parent.parent / "freecad" / "RobustMCPBridge"


@pytest.mark.asyncio
@pytest.mark.parametrize("blocked", ["socket", "xmlrpc", "both", "neither"])
async def test_listener_port_conflicts_preserve_authenticated_transport(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, blocked: str
) -> None:
    """An occupied port must not disable or bypass authentication on the other."""
    console = MagicMock()
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(
        server_mod, "FreeCAD", MagicMock(Console=console), raising=False
    )
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "test" else None)
    )
    blockers: dict[str, socket.socket] = {}
    ports: dict[str, int] = {}
    for name in ("socket", "xmlrpc"):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        ports[name] = listener.getsockname()[1]
        if blocked in (name, "both"):
            blockers[name] = listener
        else:
            listener.close()
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1",
        port=ports["socket"],
        xmlrpc_port=ports["xmlrpc"],
        authenticator=authenticator,
    )
    plugin._start_queue_processor = MagicMock()
    plugin._start_status_updates = MagicMock()
    plugin._stop_status_updates = MagicMock()
    plugin._execute_via_queue = MagicMock(
        return_value={"success": True, "result": "ok"}
    )
    try:
        if blocked == "both":
            with pytest.raises(RuntimeError, match="could not start") as error:
                await asyncio.to_thread(plugin.start)
            assert "XML-RPC" in str(error.value) and "JSON-RPC" in str(error.value)
            assert "preferences" in str(error.value)
            assert not plugin.is_running
        else:
            await asyncio.to_thread(plugin.start)
            status = plugin.get_status()
            assert plugin.is_running
            for name in ("socket", "xmlrpc"):
                assert status["listeners"][name] == (
                    "failed" if blocked == name else "running"
                )
                if blocked == name:
                    assert "in use" in status["listener_errors"][name]
                    assert "preferences" in status["listener_errors"][name]
                    assert status["listener_errors"][name] in "".join(
                        args.args[0] for args in console.PrintError.call_args_list
                    )
                    continue
                if sys.platform == "win32":
                    with socket.socket() as competing:
                        competing.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        with pytest.raises(OSError):
                            competing.bind(("127.0.0.1", ports[name]))
                bridge_class = SocketBridge if name == "socket" else XmlRpcBridge

                def signer(message: bytes) -> bytes:
                    return hmac.digest(secret, message, "sha256")

                bridge = bridge_class(
                    host="127.0.0.1", port=ports[name], client_id="test", signer=signer
                )
                impostor = bridge_class(
                    host="127.0.0.1",
                    port=ports[name],
                    client_id="test",
                    signer=lambda message: hmac.digest(b"b" * 32, message, "sha256"),
                )
                try:
                    with pytest.raises(ConnectionError):
                        await impostor.connect()
                    assert not (await impostor.get_status()).connected
                    await bridge.connect()
                    health = (await bridge.get_status()).health
                    assert health and health["listeners"] == status["listeners"]
                    assert health["instance_id"] == plugin.instance_id
                    assert "preferences" not in json.dumps(health)
                    result = await bridge.execute_python("pass")
                    assert result.success and result.result == "ok"
                finally:
                    await impostor.disconnect()
                    await bridge.disconnect()
    finally:
        await asyncio.to_thread(plugin.stop)
        for listener in blockers.values():
            listener.close()
    assert not plugin.is_running
    for name in ("socket", "xmlrpc"):
        with socket.socket() as probe:
            probe.settimeout(1)
            assert probe.connect_ex(("127.0.0.1", ports[name])) != 0


def test_partial_start_can_stop_and_restart_after_port_is_freed(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stopping a degraded bridge releases its listener and allows recovery."""
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", False)
    with socket.socket() as blocker:
        blocker.bind(("127.0.0.1", 0))
        blocker.listen()
        port = blocker.getsockname()[1]
        plugin = server_mod.FreecadMCPPlugin(
            host="127.0.0.1", port=port, xmlrpc_port=0, authenticator=MagicMock()
        )
        plugin._start_queue_processor = MagicMock()
        plugin._start_status_updates = MagicMock()
        plugin._stop_status_updates = MagicMock()
        try:
            plugin.start()
            assert plugin.get_status()["listeners"] == {
                "socket": "failed",
                "xmlrpc": "running",
            }
            plugin.stop()
        finally:
            plugin.stop()
    try:
        plugin.start()
        assert plugin.get_status()["listeners"] == {
            "socket": "running",
            "xmlrpc": "running",
        }
    finally:
        plugin.stop()


def test_listener_startup_timeout_names_transport_and_cleans_up(
    server_mod: Any,
) -> None:
    """A stalled listener produces actionable transport-specific guidance."""
    plugin = server_mod.FreecadMCPPlugin(port=9876, xmlrpc_port=9875)
    plugin._listener_ready["socket"] = MagicMock()
    plugin._listener_ready["socket"].wait.return_value = False
    plugin._listener_ready["xmlrpc"] = MagicMock()
    plugin._listener_ready["xmlrpc"].wait.return_value = True
    plugin.stop = MagicMock()
    with pytest.raises(RuntimeError, match=r"JSON-RPC.*9876.*preferences"):
        plugin._await_listeners()
    plugin.stop.assert_called_once_with()


@pytest.mark.asyncio
@pytest.mark.parametrize("transport", ["socket", "xmlrpc"])
@pytest.mark.parametrize("algorithm", ["ed25519", "p256"])
async def test_real_signatures_across_client_and_listener(
    server_mod: Any, transport: str, algorithm: str
) -> None:
    """Both real transports authorize a paired signature and enforce revocation."""
    auth_module = importlib.import_module("freecad_mcp_bridge.authentication")
    if algorithm == "ed25519":
        private_key = Ed25519PrivateKey.generate()
        public_key = private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        signer = private_key.sign
        wrong_signer = Ed25519PrivateKey.generate().sign
        make_verifier = auth_module.create_ed25519_verifier
    else:
        p256_key = ec.generate_private_key(ec.SECP256R1())
        public_key = p256_key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        signer = partial(p256_key.sign, signature_algorithm=ec.ECDSA(hashes.SHA256()))
        wrong_key = ec.generate_private_key(ec.SECP256R1())
        wrong_signer = partial(
            wrong_key.sign, signature_algorithm=ec.ECDSA(hashes.SHA256())
        )
        make_verifier = auth_module.create_p256_verifier
    client_id = hashlib.sha256(public_key).hexdigest()
    approved = {client_id: public_key}

    authenticator = auth_module.BridgeAuthenticator(make_verifier(approved.get))
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, xmlrpc_port=0, authenticator=authenticator
    )
    plugin._execute_via_queue = MagicMock(
        return_value={"success": True, "result": "done"}
    )
    plugin._running = True
    thread = None
    bridge: SocketBridge | XmlRpcBridge | None = None
    try:
        if transport == "socket":
            await plugin._start_socket_server()
            port = plugin._socket_server.sockets[0].getsockname()[1]
            bridge = SocketBridge(
                host="127.0.0.1",
                port=port,
                client_id=client_id,
                signer=signer,
            )
        else:
            thread = threading.Thread(target=plugin._run_xmlrpc_server)
            thread.start()
            deadline = time.monotonic() + 5
            while plugin._xmlrpc_server is None and time.monotonic() < deadline:  # noqa: ASYNC110
                await asyncio.sleep(0.01)
            assert plugin._xmlrpc_server is not None
            port = plugin._xmlrpc_server.server_address[1]
            bridge = XmlRpcBridge(
                host="127.0.0.1",
                port=port,
                client_id=client_id,
                signer=signer,
            )

        assert bridge is not None
        impostor = type(bridge)(
            host="127.0.0.1",
            port=port,
            client_id=client_id,
            signer=wrong_signer,
        )
        try:
            with pytest.raises(ConnectionError):
                await impostor.connect()
            plugin._execute_via_queue.assert_not_called()
        finally:
            await impostor.disconnect()

        await bridge.connect()
        result = await bridge.execute_python("pass")
        assert result.success and result.result == "done"
        prior_calls = plugin._execute_via_queue.call_count
        del approved[client_id]
        result = await bridge.execute_python("revoked()")
        assert not result.success
        assert plugin._execute_via_queue.call_count == prior_calls
    finally:
        if bridge is not None:
            await bridge.disconnect()
        plugin._running = False
        if plugin._socket_server is not None:
            plugin._socket_server.close()
            await plugin._socket_server.wait_closed()
        if thread is not None:
            await asyncio.to_thread(thread.join, 3)
            if plugin._xmlrpc_server is not None:
                plugin._xmlrpc_server.server_close()
            assert not thread.is_alive()


def test_socket_shutdown_releases_active_client_slots(server_mod: Any) -> None:
    """Stopping a listener with an idle client must release its client slot."""
    plugin = server_mod.FreecadMCPPlugin(port=0, enable_xmlrpc=False)
    plugin._running = True
    plugin._socket_thread = threading.Thread(target=plugin._run_socket_server)
    plugin._socket_thread.start()
    socket_thread = plugin._socket_thread
    client = None
    try:
        deadline = time.monotonic() + 5
        while plugin._socket_server is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._socket_server is not None
        port = plugin._socket_server.sockets[0].getsockname()[1]
        client = socket.create_connection(("127.0.0.1", port), timeout=2)
        while plugin._socket_client_count == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._socket_client_count == 1
    finally:
        plugin.stop()
        if client is not None:
            client.close()
    assert plugin._socket_client_count == 0
    assert not socket_thread.is_alive()


@pytest.mark.asyncio
@pytest.mark.parametrize("frame", [b"not JSON", b"\xff", b"", b"{", b"NaN", None])
async def test_malformed_socket_frame_disconnects_only_sender(
    server_mod: Any, frame: bytes | None
) -> None:
    """Reject invalid framing and signed invalid bodies, even with queued data."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    key = b"a" * 32
    verifier = auth.BridgeAuthenticator(auth.create_hmac_verifier(lambda _: key))
    plugin = server_mod.FreecadMCPPlugin(authenticator=verifier)
    plugin._running = True
    if frame is None:
        body = b"invalid body"
        nonce = verifier.issue_challenge()
        message = auth.request_proof_message("alice", nonce, "socket", body)
        frame = json.dumps(
            {
                "client": "alice",
                "body": base64.b64encode(body).decode(),
                "challenge": nonce,
                "proof": base64.b64encode(hmac.digest(key, message, "sha256")).decode(),
            }
        ).encode()
    challenge = b'{"type":"challenge"}\n'
    async with await asyncio.start_server(
        plugin._handle_socket_client, "127.0.0.1", 0
    ) as listener:
        port = listener.sockets[0].getsockname()[1]
        for packet, expected in [(frame + b"\n" + challenge, 0), (challenge * 2, 2)]:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            try:
                writer.write(packet)
                await writer.drain()
                for _ in range(expected):
                    assert "challenge" in json.loads(
                        await asyncio.wait_for(reader.readline(), 2)
                    )
                if not expected:
                    assert await asyncio.wait_for(reader.read(1), 2) == b""
                    assert plugin._socket_client_count == 0
            finally:
                writer.close()
                await writer.wait_closed()


@pytest.mark.asyncio
async def test_idle_socket_timeout_is_not_logged_as_error(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An idle connection closes normally without an error in FreeCAD."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    reader = MagicMock()
    reader.readline = AsyncMock(side_effect=TimeoutError())
    writer = MagicMock()
    writer.wait_closed = AsyncMock()
    console = MagicMock()
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(
        server_mod, "FreeCAD", MagicMock(Console=console), raising=False
    )
    await plugin._handle_socket_client(reader, writer)
    console.PrintError.assert_not_called()
    writer.close.assert_called_once()


def test_start_refuses_missing_authentication_before_opening_listeners(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing verifier must not start the queue or either bridge listener."""
    monkeypatch.delenv("FREECAD_BRIDGE_CLIENT_ID", raising=False)
    monkeypatch.delenv("FREECAD_BRIDGE_SECRET", raising=False)
    store = importlib.import_module("freecad_mcp_bridge.credential_store")
    monkeypatch.setattr(
        store, "read_credential", MagicMock(side_effect=FileNotFoundError)
    )
    plugin = server_mod.FreecadMCPPlugin()
    plugin._start_queue_processor = MagicMock()
    with pytest.raises(RuntimeError, match="freecad-mcp --pair-bridge"):
        plugin.start()
    plugin._start_queue_processor.assert_not_called()
    assert not plugin.is_running
    assert plugin._socket_thread is None
    assert plugin._xmlrpc_thread is None


def test_gui_status_warns_that_bridge_accepts_python(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The running status warns even when MCP code tools are not advertised."""
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(server_mod, "FreeCAD", MagicMock(GuiUp=True), raising=False)
    status_module = types.ModuleType("Qt.status_widget")
    status_module.update_status_running = MagicMock()  # type: ignore[attr-defined]
    monkeypatch.setitem(
        sys.modules, "freecad.RobustMCPBridge.Qt.status_widget", status_module
    )
    plugin = server_mod.FreecadMCPPlugin()
    plugin._listener_states = {"xmlrpc": "running", "socket": "running"}
    gui = MagicMock()
    monkeypatch.setattr(server_mod, "FreeCADGui", gui, raising=False)
    plugin._update_status_widget()
    status_module.update_status_running.assert_called_once_with(
        9875,
        9876,
        0,
        xmlrpc_running=True,
        socket_running=True,
        errors="",
        review_bypassed=False,
        macro_review_bypassed=False,
        file_review_bypassed=False,
    )
    status_module.update_status_running.reset_mock()
    plugin._review_controller = SimpleNamespace(
        _policy=SimpleNamespace(requires_review=lambda _action: False)
    )
    plugin._update_status_widget()
    assert (
        status_module.update_status_running.call_args.kwargs["review_bypassed"] is True
    )
    assert (
        status_module.update_status_running.call_args.kwargs["file_review_bypassed"]
        is True
    )
    plugin._listener_states["xmlrpc"] = "disabled"
    plugin._update_status_widget()
    status_module.update_status_running.assert_called_with(
        9875,
        9876,
        0,
        xmlrpc_running=False,
        socket_running=True,
        errors="",
        review_bypassed=True,
        macro_review_bypassed=True,
        file_review_bypassed=True,
    )

    plugin._stop_status_updates()
    gui.getMainWindow.assert_not_called()


def test_standalone_warning_is_permanent_and_removed_on_stop(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Standalone GUI startup needs a non-modal warning without the workbench."""
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(server_mod, "FreeCAD", MagicMock(GuiUp=True), raising=False)
    monkeypatch.setattr(server_mod, "__package__", "standalone_bridge")
    monkeypatch.delitem(
        sys.modules, "freecad.RobustMCPBridge.Qt.status_widget", raising=False
    )
    status_bar, label = MagicMock(), MagicMock()
    gui = SimpleNamespace(
        getMainWindow=lambda: SimpleNamespace(statusBar=lambda: status_bar)
    )
    monkeypatch.setattr(server_mod, "FreeCADGui", gui, raising=False)
    qt = SimpleNamespace(QLabel=MagicMock(return_value=label))
    monkeypatch.setattr(server_mod, "load_qt_core_widgets", lambda: (None, qt))
    plugin = server_mod.FreecadMCPPlugin()
    plugin._listener_states = {"xmlrpc": "running", "socket": "running"}

    plugin._update_status_widget()
    plugin._update_status_widget()
    status_bar.addPermanentWidget.assert_called_once_with(label)
    assert "full user permissions" in qt.QLabel.call_args.args[0]
    assert "files and network" in label.setToolTip.call_args.args[0]
    plugin._listener_update("xmlrpc", "failed", "Port already in use")
    plugin._update_status_widget()
    assert "listener error" in label.setText.call_args.args[0]
    tooltip = label.setToolTip.call_args.args[0]
    assert "Socket (9876): running" in tooltip
    assert "XML-RPC (9875): failed" in tooltip
    assert "Port already in use" in tooltip
    plugin._listener_update("xmlrpc", "running")
    plugin._update_status_widget()
    assert "listener error" not in label.setText.call_args.args[0]
    assert "Port already in use" not in label.setToolTip.call_args.args[0]
    status_bar.addPermanentWidget.assert_called_once_with(label)

    plugin._stop_status_updates()
    label.setParent.assert_called_once_with(None)
    label.deleteLater.assert_called_once_with()
    assert plugin._standalone_warning is None
    status_bar.showMessage.assert_not_called()
    status_bar.clearMessage.assert_not_called()


@pytest.mark.parametrize("freecad_available", [False, True])
def test_headless_start_does_not_create_gui_status_timer(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, freecad_available: bool
) -> None:
    """Headless startup must not create Qt timers or query GUI bindings."""
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", freecad_available)
    monkeypatch.setattr(server_mod, "FreeCAD", MagicMock(GuiUp=False), raising=False)
    qt_loader = MagicMock()
    monkeypatch.setattr(server_mod, "_get_qt_core", qt_loader)
    plugin = server_mod.FreecadMCPPlugin()
    plugin._start_status_updates()
    qt_loader.assert_not_called()
    assert plugin._status_timer is None


def test_status_timer_handles_freecad_before_guiup_exists(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Early console initialization must not read a missing GuiUp attribute."""
    freecad = types.ModuleType("FreeCAD")
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(server_mod, "FreeCAD", freecad, raising=False)
    qt_loader = MagicMock()
    monkeypatch.setattr(server_mod, "_get_qt_core", qt_loader)
    plugin = server_mod.FreecadMCPPlugin()
    plugin._start_status_updates()
    qt_loader.assert_not_called()
    assert plugin._status_timer is None


def test_permanent_status_widget_warns_that_bridge_accepts_python(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The permanent widget describes what an authorized client can do."""
    del server_mod
    namespace = types.ModuleType("freecad")
    namespace.__path__ = [str(ADDON_DIR.parent)]
    package = types.ModuleType("freecad.RobustMCPBridge")
    package.__path__ = [str(ADDON_DIR)]
    monkeypatch.setitem(sys.modules, "freecad", namespace)
    monkeypatch.setitem(sys.modules, "freecad.RobustMCPBridge", package)
    path = ADDON_DIR / "Qt" / "status_widget.py"
    spec = importlib.util.spec_from_file_location(
        "freecad.RobustMCPBridge.Qt.status_widget", path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "_check_main_thread", lambda _operation: True)
    widget = module.MCPStatusWidget()
    widget._widget = MagicMock()
    widget.set_running(9875, 9876, 1)
    assert "Python: full user permissions" in widget._widget.setText.call_args.args[0]
    assert "authorized clients" in widget._widget.setToolTip.call_args.args[0]
    assert "full permissions" in widget._widget.setToolTip.call_args.args[0]
    assert "files and network" in widget._widget.setToolTip.call_args.args[0]
    widget.set_running(
        9875,
        9876,
        1,
        xmlrpc_running=True,
        socket_running=False,
        errors="JSON-RPC port 9876 is in use; check preferences",
    )
    assert "partial" in widget._widget.setText.call_args.args[0]
    tooltip = widget._widget.setToolTip.call_args.args[0]
    assert "XML-RPC: listening" in tooltip and "JSON-RPC: unavailable" in tooltip
    assert "check preferences" in tooltip and "authorized clients" in tooltip
    assert module.__version__ in tooltip
    policy = MagicMock()
    policy.requires_review.return_value = False
    plugin = MagicMock(
        is_running=True, xmlrpc_port=9875, socket_port=9876, request_count=1
    )
    plugin._review_controller = types.SimpleNamespace(_policy=policy)
    plugin.get_status.return_value = {
        "listeners": {"xmlrpc": "running", "socket": "running"},
        "listener_errors": {},
    }
    monkeypatch.setitem(
        sys.modules,
        "freecad.RobustMCPBridge.commands",
        types.SimpleNamespace(_mcp_plugin=plugin),
    )
    monkeypatch.setitem(
        sys.modules,
        "freecad.RobustMCPBridge.preferences",
        types.SimpleNamespace(get_status_bar_enabled=lambda: True),
    )
    synced = MagicMock()
    synced.install.return_value = True
    monkeypatch.setattr(module, "get_status_widget", lambda: synced)
    module.sync_status_with_bridge()
    assert synced.set_running.call_args.kwargs["review_bypassed"] is True
    assert synced.set_running.call_args.kwargs["macro_review_bypassed"] is True
    for method, args in (
        (widget.set_stopped, ()),
        (widget.set_starting, ()),
        (widget.set_error, ("Example error",)),
    ):
        method(*args)
        assert module.__version__ in widget._widget.setToolTip.call_args.args[0]
    assert "Example error" in widget._widget.setToolTip.call_args.args[0]


@pytest.fixture
def server_mod(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Import the bundled bridge server without importing the FreeCAD addon."""
    monkeypatch.syspath_prepend(str(ADDON_DIR))
    for name in list(sys.modules):
        if name == "freecad_mcp_bridge" or name.startswith("freecad_mcp_bridge."):
            monkeypatch.delitem(sys.modules, name, raising=False)
    module = importlib.import_module("freecad_mcp_bridge.server")
    yield module
    for name in list(sys.modules):
        if name == "freecad_mcp_bridge" or name.startswith("freecad_mcp_bridge."):
            del sys.modules[name]


def test_xmlrpc_execute_accepts_timeout_and_preserves_one_argument_clients(
    server_mod: Any,
) -> None:
    """XML-RPC should forward overrides while retaining its legacy default."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_via_queue = MagicMock(return_value={"success": True})

    plugin._xmlrpc_execute("first")
    plugin._xmlrpc_execute("second", 60000)

    assert plugin._execute_via_queue.call_args_list == [
        call("first", 30000),
        call("second", 60000),
    ]


@pytest.mark.parametrize("fail", [False, True])
def test_xmlrpc_screenshot_uses_and_cleans_user_directory(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fail: bool
) -> None:
    """Legacy XML-RPC screenshots remove their private directory on all exits."""
    import os

    original_expanduser = os.path.expanduser
    monkeypatch.setattr(
        os.path,
        "expanduser",
        lambda path: str(tmp_path) if path == "~" else original_expanduser(path),
    )
    created = []

    class View3DInventor:
        def viewIsometric(self) -> None:
            pass

        def saveImage(self, path: str, *_args: object) -> None:
            image = Path(path)
            assert image.parent.parent == tmp_path
            created.append(image.parent)
            image.write_bytes(b"png")
            if fail:
                raise RuntimeError("capture failed")

    view = View3DInventor()
    environment = {
        "FreeCAD": SimpleNamespace(GuiUp=True, ActiveDocument=object()),
        "FreeCADGui": SimpleNamespace(ActiveDocument=SimpleNamespace(ActiveView=view)),
    }
    plugin = server_mod.FreecadMCPPlugin()
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", False)

    def execute(code: str, _timeout: int) -> dict[str, Any]:
        return plugin._execute_code_sync(code, initial_globals=environment)

    plugin._execute_via_queue = execute
    if fail:
        assert plugin._xmlrpc_get_view() == {
            "success": False,
            "error": "capture failed",
        }
    else:
        assert base64.b64decode(plugin._xmlrpc_get_view()["data"]) == b"png"
    assert created and not created[0].exists()


@pytest.mark.asyncio
async def test_socket_execute_forwards_timeout(server_mod: Any) -> None:
    """JSON-RPC execute requests should forward their timeout to the queue."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_via_queue = MagicMock(return_value={"success": True})

    response = await plugin._process_jsonrpc_request(
        {
            "jsonrpc": "2.0",
            "id": "request-1",
            "method": "execute",
            "params": {"code": "pass", "timeout_ms": 45000},
        }
    )

    assert response["result"] == {"success": True}
    plugin._execute_via_queue.assert_called_once_with("pass", 45000)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "error_code"),
    [
        ([], -32600),
        ({"id": "test", "method": "execute"}, -32600),
        ({"jsonrpc": "2.0", "id": [], "method": "execute"}, -32600),
        ({"jsonrpc": "2.0", "id": 1, "method": "execute", "params": []}, -32602),
    ],
)
async def test_socket_rejects_invalid_request_before_queueing(
    server_mod: Any, payload: Any, error_code: int
) -> None:
    """Malformed JSON-RPC envelopes must not reach the execution queue."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_via_queue = MagicMock()
    response = await plugin._process_jsonrpc_request(payload)
    assert response["error"]["code"] == error_code
    plugin._execute_via_queue.assert_not_called()


@pytest.mark.parametrize("timeout_ms", [999, 600001, 1.5, True])
def test_execute_via_queue_rejects_invalid_timeout(
    server_mod: Any,
    timeout_ms: object,
) -> None:
    """Protocol clients should not be able to submit invalid wait durations."""
    plugin = server_mod.FreecadMCPPlugin()

    result = plugin._execute_via_queue("pass", timeout_ms)  # type: ignore[arg-type]

    assert result["success"] is False
    assert result["error_type"] == "ValueError"
    assert plugin._request_queue.empty()


@pytest.mark.parametrize("host", ["0.0.0.0", "192.0.2.1", "example.com", "::"])  # noqa: S104
def test_bridge_rejects_non_loopback_listener(server_mod: Any, host: str) -> None:
    """A bridge listener cannot be configured on a network interface."""
    with pytest.raises(ValueError, match="loopback"):
        server_mod.FreecadMCPPlugin(host=host)


@pytest.mark.parametrize(
    ("host", "expected"),
    [("localhost", "127.0.0.1"), ("127.0.0.2", "127.0.0.2"), ("::1", "::1")],
)
def test_bridge_accepts_literal_loopback_addresses(
    server_mod: Any, host: str, expected: str
) -> None:
    """Localhost resolves to a fixed loopback address without DNS lookup."""
    assert server_mod.FreecadMCPPlugin(host=host)._host == expected


@pytest.mark.parametrize("code", [None, 123, "x" * (64 * 1024 + 1), "\ud800"])
def test_execute_rejects_invalid_or_oversized_code(
    server_mod: Any, code: object
) -> None:
    """Invalid code is rejected before a work request is queued."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_via_queue(code)  # type: ignore[arg-type]
    assert result["success"] is False
    assert result["error_type"] == "ValueError"
    assert plugin._request_queue.empty()


def test_full_queue_rejects_request_without_blocking(server_mod: Any) -> None:
    """A full execution queue rejects new work instead of growing unbounded."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    for _ in range(server_mod.MAX_PENDING_REQUESTS):
        plugin._request_queue.put_nowait(server_mod.ExecutionRequest("pass"))
    result = plugin._execute_via_queue("pass")
    assert result["error_type"] == "Overloaded"
    assert plugin._request_queue.qsize() == server_mod.MAX_PENDING_REQUESTS


def test_execution_bounds_stdout_and_stderr_without_losing_result(
    server_mod: Any,
) -> None:
    """Large multibyte output is bounded independently and visibly truncated."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_code_sync(
        "import sys\nprint('é' * 600000)\nprint('x' * 1100000, file=sys.stderr)\n_result_ = 7"
    )
    assert result["success"] is True
    assert result["result"] == 7
    for name in ("stdout", "stderr"):
        assert len(result[name].encode("utf-8")) <= server_mod.MAX_CAPTURED_OUTPUT_BYTES
        assert result[name].endswith(server_mod.OUTPUT_TRUNCATION_MARKER)


def test_bounded_capture_rejects_seeking(server_mod: Any) -> None:
    """Code cannot grow the capture by seeking beyond its bounded output."""
    capture = server_mod._BoundedCapture(limit=32)
    # Stay within a C int so all interpreters test seek support, not overflow.
    with pytest.raises(OSError):
        capture.seek(10**6)
    assert capture.write("a" * 1000) == 1000
    assert len(capture.getvalue().encode("utf-8")) <= 32


def test_bounded_capture_stops_after_partial_unicode_character(server_mod: Any) -> None:
    """Later writes cannot fill space left by a truncated multibyte character."""
    capture = server_mod._BoundedCapture(limit=32)
    capture.write("a" * 31)
    capture.write("é")
    assert capture.truncated
    capture.write("z")
    assert "z" not in capture.getvalue()
    assert capture.getvalue().endswith(server_mod.OUTPUT_TRUNCATION_MARKER)


def test_captured_output_escapes_xml_incompatible_characters(server_mod: Any) -> None:
    """Control and noncharacter output remains readable on both transports."""
    capture = server_mod._BoundedCapture(limit=100)
    original = "a\x00\x0b\uffff\t\nb"
    assert capture.write(original) == len(original)
    assert capture.getvalue() == r"a\x00\x0b\uffff" + "\t\nb"


def test_exception_diagnostics_are_bounded(server_mod: Any) -> None:
    """Large exception messages and tracebacks have bounded encoded output."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_code_sync("raise ValueError('é' * 600000)")
    assert result["success"] is False
    assert result["error_type"] == "ValueError"
    for name in ("error_message", "error_traceback"):
        assert len(result[name].encode("utf-8")) <= server_mod.MAX_CAPTURED_OUTPUT_BYTES
        assert result[name].endswith(server_mod.OUTPUT_TRUNCATION_MARKER)


def test_unrenderable_exception_still_returns_failure(server_mod: Any) -> None:
    """A broken exception string must not leave the request unanswered."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_code_sync(
        "class BadError(Exception):\n"
        "    def __str__(self):\n"
        "        raise RuntimeError('broken')\n"
        "raise BadError()"
    )
    assert result["success"] is False
    assert result["error_type"] == "BadError"
    assert result["error_message"] == "Exception message could not be rendered"
    assert "BadError" in result["error_traceback"]


@pytest.mark.parametrize(
    "exception", ["SystemExit", "KeyboardInterrupt", "GeneratorExit"]
)
def test_execution_contains_base_exceptions(server_mod: Any, exception: str) -> None:
    """Submitted code must not terminate the FreeCAD execution worker."""
    plugin = server_mod.FreecadMCPPlugin()
    failure = plugin._execute_code_sync(f"raise {exception}('test')")
    assert not failure["success"]
    assert failure["error_type"] == exception
    assert plugin._execute_code_sync("_result_ = 42")["result"] == 42


def test_exception_rendering_contains_base_exception(server_mod: Any) -> None:
    """An exception's broken string method cannot terminate the worker."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_code_sync(
        "class BadError(Exception):\n"
        "    def __str__(self):\n"
        "        raise SystemExit()\n"
        "raise BadError()"
    )
    assert not result["success"]
    assert result["error_type"] == "BadError"
    assert result["error_message"] == "Exception message could not be rendered"


@pytest.mark.parametrize(
    "code",
    [
        "_result_ = 'x' * 1000001",
        "_result_ = [None] * 100000",
        "_result_ = []; _result_.append(_result_)",
        "_result_ = {'bad': float('nan')}",
        "_result_ = {1: 'non-string key'}",
        "_result_ = 2 ** 50",
        "_result_ = object()",
    ],
)
def test_execution_rejects_unbounded_or_nonportable_result(
    server_mod: Any, code: str
) -> None:
    """Results are rejected before serialization, with execution ambiguity explicit."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_code_sync(code)
    assert result["success"] is False
    assert result["error_type"] == "ResultValidationError"
    assert "FreeCAD changes may have occurred" in result["error_message"]


def test_execution_accepts_portable_nested_result(server_mod: Any) -> None:
    """Normal nested CAD data is preserved without truncation."""
    plugin = server_mod.FreecadMCPPlugin()
    result = plugin._execute_code_sync(
        "_result_ = {'items': [1, 2.5, 'é', None, True]}"
    )
    assert result["success"] is True
    assert result["result"] == {"items": [1, 2.5, "é", None, True]}


def test_xmlrpc_rejects_unsafe_framing_and_xml(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real listener rejects oversized, compressed and DTD requests."""
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", False)
    plugin = server_mod.FreecadMCPPlugin(host="127.0.0.1", xmlrpc_port=0)
    plugin._authenticator = MagicMock()
    plugin._authenticator.verify_xmlrpc_headers.return_value = True
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while plugin._xmlrpc_server is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._xmlrpc_server is not None
        port = plugin._xmlrpc_server.server_address[1]

        def post(body: bytes, headers: dict[str, str] | None = None) -> int:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                connection.request("POST", "/RPC2", body=body, headers=headers or {})
                response = connection.getresponse()
                response.read()
                return response.status
            finally:
                connection.close()

        ping = xmlrpc.client.dumps((), methodname="ping").encode()
        assert post(ping) == 200
        assert post(b"x" * (server_mod.MAX_BRIDGE_REQUEST_BYTES + 1)) == 413
        assert post(ping, {"Content-Encoding": "gzip"}) == 400
        assert post(b'<!DOCTYPE x [<!ENTITY x "bad">]><methodCall/>') == 400
        assert post(b"\xff\xfe") == 400
    finally:
        plugin._running = False
        thread.join(timeout=3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


def test_xmlrpc_listener_authenticates_before_dispatch(server_mod: Any) -> None:
    """The actual listener rejects missing, altered, and replayed request proofs."""
    auth_module = importlib.import_module("freecad_mcp_bridge.authentication")
    key = b"unit-test-only-key"

    def verify(client: str, message: bytes, proof: bytes) -> bool:
        return client == "paired" and hmac.compare_digest(
            hmac.digest(key, message, "sha256"), proof
        )

    auth = auth_module.BridgeAuthenticator(verify)
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", xmlrpc_port=0, authenticator=auth
    )
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while plugin._xmlrpc_server is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._xmlrpc_server is not None
        port = plugin._xmlrpc_server.server_address[1]

        def request(
            method: str, path: str, body: bytes = b"", **headers: str
        ) -> tuple[int, bytes]:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                connection.request(method, path, body=body, headers=headers)
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()

        body = xmlrpc.client.dumps((), methodname="ping").encode()
        for method, path in (("GET", "/challenge"), ("POST", "/RPC2")):
            for host in ("example.com", "localhost.example.com", "localhost@evil.test"):
                assert request(method, path, body, Host=host)[0] == 403
            assert request(method, path, body, Origin="http://localhost:3000")[0] == 403
            assert request(method, path, body, Origin="null")[0] == 403
        assert request("GET", "/challenge", Host="localhost:54321")[0] == 200
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.putrequest("GET", "/challenge", skip_host=True)
            connection.putheader("Host", "localhost")
            connection.putheader("Host", "127.0.0.1")
            connection.endheaders()
            response = connection.getresponse()
            assert response.status == 403
            response.read()
        finally:
            connection.close()
        assert request("POST", "/RPC2", body)[0] == 401
        status, challenge_bytes = request("GET", "/challenge")
        assert status == 200
        challenge = challenge_bytes.decode("ascii")
        message = auth_module.request_proof_message("paired", challenge, "xmlrpc", body)
        proof = base64.b64encode(hmac.digest(key, message, "sha256")).decode()
        headers = {
            "X-FreeCAD-Client": "paired",
            "X-FreeCAD-Challenge": challenge,
            "X-FreeCAD-Proof": proof,
        }
        assert request("POST", "/RPC2", body, **headers)[0] == 200
        assert request("POST", "/RPC2", body, **headers)[0] == 401
        _, challenge_bytes = request("GET", "/challenge")
        challenge = challenge_bytes.decode("ascii")
        message = auth_module.request_proof_message("paired", challenge, "xmlrpc", body)
        headers["X-FreeCAD-Challenge"] = challenge
        headers["X-FreeCAD-Proof"] = base64.b64encode(
            hmac.digest(key, message, "sha256")
        ).decode()
        assert request("POST", "/RPC2", body + b" ", **headers)[0] == 401
    finally:
        plugin._running = False
        thread.join(timeout=3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


@pytest.mark.asyncio
@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
async def test_xmlrpc_client_signs_requests_for_listener(
    server_mod: Any, host: str
) -> None:
    """The XML-RPC client and real listener agree on request proofs."""
    if host == "::1":
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
                probe.bind((host, 0))
        except OSError:
            pytest.skip("IPv6 loopback is unavailable")
    auth_module = importlib.import_module("freecad_mcp_bridge.authentication")
    key = b"unit-test-only-key"

    def sign(message: bytes) -> bytes:
        return hmac.digest(key, message, "sha256")

    def verify(client: str, message: bytes, proof: bytes) -> bool:
        return client == "paired" and hmac.compare_digest(sign(message), proof)

    plugin = server_mod.FreecadMCPPlugin(
        host=host,
        xmlrpc_port=0,
        authenticator=auth_module.BridgeAuthenticator(verify),
    )
    plugin._execute_via_queue = MagicMock(
        return_value={"success": True, "result": "done"}
    )
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server)
    thread.start()
    bridge = None
    try:
        deadline = time.monotonic() + 5
        while plugin._xmlrpc_server is None and time.monotonic() < deadline:  # noqa: ASYNC110
            await asyncio.sleep(0.01)
        assert plugin._xmlrpc_server is not None
        port = plugin._xmlrpc_server.server_address[1]
        bridge = XmlRpcBridge(host=host, port=port, client_id="paired", signer=sign)
        await bridge.connect()
        result = await bridge.execute_python("pass")
        assert result.success is True
        assert result.result == "done"
        plugin._execute_via_queue.assert_called_with("pass", 30000)
    finally:
        if bridge is not None:
            await bridge.disconnect()
        plugin._running = False
        await asyncio.to_thread(thread.join, 3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


def test_xmlrpc_total_read_deadline_stops_a_slow_client(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Trickled headers cannot hold the XML-RPC listener indefinitely."""
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", False)
    monkeypatch.setattr(server_mod, "REQUEST_READ_TIMEOUT_SECONDS", 0.25)
    plugin = server_mod.FreecadMCPPlugin(host="127.0.0.1", xmlrpc_port=0)
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while plugin._xmlrpc_server is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._xmlrpc_server is not None
        port = plugin._xmlrpc_server.server_address[1]
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
            client.sendall(b"POST /RPC2 HTTP/1.1\r\nX-Slow: ")
            for _ in range(6):
                time.sleep(0.06)
                try:
                    client.sendall(b"x")
                except OSError:
                    break
            try:
                assert client.recv(1) == b""
            except (ConnectionResetError, ConnectionAbortedError):
                pass
        assert thread.is_alive()
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            assert response.status == 200
            response.read()
        finally:
            connection.close()
    finally:
        plugin._running = False
        thread.join(timeout=3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


def test_xmlrpc_can_bind_ipv6_loopback_when_available(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The validated IPv6 loopback host uses an IPv6 XML-RPC listener."""
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.bind(("::1", 0))
    except OSError:
        pytest.skip("IPv6 loopback is unavailable")

    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", False)
    plugin = server_mod.FreecadMCPPlugin(host="::1", xmlrpc_port=0)
    plugin._authenticator = MagicMock()
    plugin._authenticator.verify_xmlrpc_headers.return_value = True
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while plugin._xmlrpc_server is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert plugin._xmlrpc_server is not None
        port = plugin._xmlrpc_server.server_address[1]
        with xmlrpc.client.ServerProxy(f"http://[::1]:{port}") as proxy:
            response: Any = proxy.ping()
            assert response["pong"] is True
    finally:
        plugin._running = False
        thread.join(timeout=3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


@pytest.mark.asyncio
async def test_socket_reconnects_after_server_idle_deadline(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real client reconnects before its next request after an idle close."""
    monkeypatch.setattr(server_mod, "REQUEST_READ_TIMEOUT_SECONDS", 0.1)
    auth_module = importlib.import_module("freecad_mcp_bridge.authentication")
    key = b"unit-test-only-key"

    def sign(message: bytes) -> bytes:
        return hmac.digest(key, message, "sha256")

    def verify(client: str, message: bytes, proof: bytes) -> bool:
        return client == "paired" and hmac.compare_digest(sign(message), proof)

    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=auth_module.BridgeAuthenticator(verify)
    )
    plugin._running = True
    plugin._execute_via_queue = MagicMock(
        return_value={"success": True, "result": "done"}
    )
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    bridge = SocketBridge(host="127.0.0.1", port=port, client_id="paired", signer=sign)
    try:
        await bridge.connect()
        await asyncio.sleep(0.25)
        result = await bridge.execute_python("_result_ = 'done'")
        assert result.success is True
        assert result.result == "done"
        plugin._execute_via_queue.assert_called_once()
    finally:
        await bridge.disconnect()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_socket_rejects_oversized_frame_before_execution(
    server_mod: Any,
) -> None:
    """An oversized socket frame closes the connection without executing code."""
    plugin = server_mod.FreecadMCPPlugin(host="127.0.0.1", port=0)
    plugin._running = True
    plugin._execute_via_queue = MagicMock()
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        writer.write(b"x" * (server_mod.MAX_BRIDGE_REQUEST_BYTES + 1) + b"\n")
        await writer.drain()
        assert await asyncio.wait_for(reader.read(), timeout=3) == b""
        plugin._execute_via_queue.assert_not_called()
    finally:
        writer.close()
        await writer.wait_closed()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_socket_listener_requires_fresh_request_proof(server_mod: Any) -> None:
    """The live socket rejects legacy, modified, and replayed request frames."""
    auth_module = importlib.import_module("freecad_mcp_bridge.authentication")
    key = b"unit-test-only-key"

    def verify(client: str, message: bytes, proof: bytes) -> bool:
        return client == "paired" and hmac.compare_digest(
            hmac.digest(key, message, "sha256"), proof
        )

    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=auth_module.BridgeAuthenticator(verify)
    )
    plugin._running = True
    plugin._execute_via_queue = MagicMock(return_value={"success": True})
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    reader, writer = await asyncio.open_connection("127.0.0.1", port)

    async def exchange(frame: dict[str, Any]) -> Any:
        writer.write(json.dumps(frame).encode() + b"\n")
        await writer.drain()
        return json.loads(await asyncio.wait_for(reader.readline(), timeout=3))

    try:
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "execute",
            "params": {"code": "pass"},
        }
        assert "error" in await exchange(request)
        plugin._execute_via_queue.assert_not_called()
        challenge = (await exchange({"type": "challenge"}))["challenge"]
        body = json.dumps(request).encode()
        message = auth_module.request_proof_message("paired", challenge, "socket", body)
        envelope = {
            "client": "paired",
            "challenge": challenge,
            "body": base64.b64encode(body).decode(),
            "proof": base64.b64encode(hmac.digest(key, message, "sha256")).decode(),
        }
        assert (await exchange(envelope))["result"]["success"] is True
        assert "error" in await exchange(envelope)
        challenge = (await exchange({"type": "challenge"}))["challenge"]
        message = auth_module.request_proof_message("paired", challenge, "socket", body)
        envelope["challenge"] = challenge
        envelope["proof"] = base64.b64encode(
            hmac.digest(key, message, "sha256")
        ).decode()
        envelope["body"] = base64.b64encode(body + b" ").decode()
        assert "error" in await exchange(envelope)
        envelope["body"] = base64.b64encode(body).decode()
        assert "error" in await exchange(envelope)
        plugin._execute_via_queue.assert_called_once()
    finally:
        writer.close()
        await writer.wait_closed()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_socket_client_rejects_legacy_server() -> None:
    """An unauthenticated peer cannot cause the client to send code."""
    received: list[bytes] = []

    async def legacy(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        received.append(await reader.readline())
        writer.write(b'{"jsonrpc":"2.0","result":"pong"}\n')
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(legacy, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    bridge = SocketBridge(
        host="127.0.0.1", port=port, client_id="paired", signer=lambda _: b"proof"
    )
    try:
        with pytest.raises(ConnectionError, match="valid challenge"):
            await bridge.connect()
        assert received == [b'{"type":"challenge"}\n']
    finally:
        await bridge.disconnect()
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_socket_limits_simultaneous_clients(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Connections beyond the cap are closed while an existing client remains."""
    monkeypatch.setattr(server_mod, "MAX_SOCKET_CLIENTS", 1)
    plugin = server_mod.FreecadMCPPlugin(host="127.0.0.1", port=0)
    plugin._running = True
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    first_reader, first_writer = await asyncio.open_connection("127.0.0.1", port)
    second_writer = None
    try:
        first_writer.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
        await first_writer.drain()
        assert await asyncio.wait_for(first_reader.readline(), timeout=3)
        second_reader, second_writer = await asyncio.open_connection("127.0.0.1", port)
        assert await asyncio.wait_for(second_reader.read(), timeout=3) == b""
    finally:
        first_writer.close()
        await first_writer.wait_closed()
        if second_writer is not None:
            second_writer.close()
            await second_writer.wait_closed()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


def test_timed_out_queued_request_is_not_executed(server_mod: Any) -> None:
    """Work that has not started should be cancelled when its caller times out."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_code_sync = MagicMock(return_value={"success": True})
    request = server_mod.ExecutionRequest("mutate_document()")
    plugin._request_queue.put(request)

    assert request.mark_timed_out() == "cancelled"
    plugin._process_queue()

    plugin._execute_code_sync.assert_not_called()


def test_running_request_reports_that_execution_may_continue(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A timeout should state when already-running FreeCAD code cannot stop."""

    class RunningRequest:
        """Execution request stub that is already running at timeout."""

        def __init__(self, _code: str, _timeout_ms: int) -> None:
            self.completed = MagicMock()
            self.completed.wait.return_value = False
            self.result = None

        def mark_timed_out(self) -> str:
            """Report an execution that already entered FreeCAD."""
            return "running"

    monkeypatch.setattr(server_mod, "ExecutionRequest", RunningRequest)
    plugin = server_mod.FreecadMCPPlugin()

    plugin._running = True
    result = plugin._execute_via_queue("mutate_document()", 1000)

    assert result["error_type"] == "TimeoutError"
    assert "may continue" in result["error_message"]


@pytest.mark.asyncio
async def test_socket_disconnect_does_not_cancel_inflight_handler(
    server_mod: Any,
) -> None:
    """Document why a future approval path needs explicit disconnect handling.

    This probes the socket loop only: authentication and code execution are
    replaced by a blocked coroutine so no FreeCAD mutation can occur.
    """
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    entered = asyncio.Event()
    release = asyncio.Event()
    completed = asyncio.Event()
    handler_finished = asyncio.Event()
    readers: list[Any] = []

    async def blocked_handler(
        _envelope: Any, _session: Any, _owners: Any
    ) -> dict[str, Any]:
        entered.set()
        await release.wait()
        completed.set()
        return {"result": "probe"}

    plugin._process_socket_envelope = blocked_handler

    async def handle(reader: Any, writer: Any) -> None:
        readers.append(reader)
        try:
            await plugin._handle_socket_client(reader, writer)
        finally:
            handler_finished.set()

    listener = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = listener.sockets[0].getsockname()[1]
    writer = None
    try:
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"{}\n")
        await writer.drain()
        await asyncio.wait_for(entered.wait(), timeout=2)
        writer.close()
        await writer.wait_closed()
        async with asyncio.timeout(2):
            while not readers[0].at_eof():  # noqa: ASYNC110 - no EOF event API
                await asyncio.sleep(0.01)
        assert not completed.is_set()
        release.set()
        await asyncio.wait_for(completed.wait(), timeout=2)
    finally:
        release.set()
        plugin._running = False
        if writer is not None:
            writer.close()
            await writer.wait_closed()
        listener.close()
        await listener.wait_closed()
        if writer is not None:
            await asyncio.wait_for(handler_finished.wait(), timeout=2)


@pytest.mark.asyncio
async def test_socket_review_requires_authenticated_owner_and_explicit_commit(
    server_mod: Any,
) -> None:
    """A verified socket identity cannot commit another client's review."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    secrets = {"alice": b"a" * 32, "bob": b"b" * 32}
    authenticator = auth.BridgeAuthenticator(auth.create_hmac_verifier(secrets.get))
    plugin = server_mod.FreecadMCPPlugin(authenticator=authenticator)
    coordinator = approval.ReviewCoordinator(2)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 2)

    async def call(
        client: str, method: str, params: dict, *, wrong: bool = False
    ) -> dict:
        body = json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        ).encode()
        challenge = authenticator.issue_challenge()
        message = auth.request_proof_message(client, challenge, "socket", body)
        secret = b"z" * 32 if wrong else secrets[client]
        return await plugin._process_socket_envelope(
            {
                "client": client,
                "challenge": challenge,
                "body": base64.b64encode(body).decode(),
                "proof": base64.b64encode(
                    hmac.digest(secret, message, "sha256")
                ).decode(),
            },
            "test-session",
            set(),
        )

    begin = await call("alice", "review_begin", {"code": "print(1)"})
    review_id = begin["result"]["review_id"]
    request = coordinator.next_review()
    assert request is not None and request.decide(approved=True)
    assert coordinator.next_execution() is None
    assert (
        await call("alice", "review_commit", {"review_id": review_id}, wrong=True)
    ) == {"error": "Bridge authentication required"}
    assert not (await call("bob", "review_commit", {"review_id": review_id}))["result"][
        "scheduled"
    ]
    assert (await call("alice", "review_commit", {"review_id": review_id}))["result"][
        "scheduled"
    ]
    assert not (await call("alice", "review_commit", {"review_id": review_id}))[
        "result"
    ]["scheduled"]
    claimed = coordinator.next_execution()
    assert claimed == (review_id, request.payload)
    assert claimed[1].content == b"print(1)"
    assert coordinator.next_execution() is None
    coordinator.close()


@pytest.mark.asyncio
async def test_socket_review_disabled_without_local_broker(server_mod: Any) -> None:
    """An authenticated request cannot silently downgrade to raw execution."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_via_queue = MagicMock()
    response = await plugin._process_jsonrpc_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "review_begin",
            "params": {"code": "pass"},
        },
        "alice",
    )
    assert response["error"]["message"] == "Local review is unavailable"
    plugin._execute_via_queue.assert_not_called()


@pytest.mark.asyncio
async def test_undisplayable_review_code_reports_reason_without_echoing_content(
    server_mod: Any,
) -> None:
    """Reject misleading review text without returning its contents."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_via_queue = MagicMock()
    coordinator = approval.ReviewCoordinator(1)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 1)
    code = "sensitive_example\r\npass"
    response = await plugin._process_jsonrpc_request(
        {"jsonrpc": "2.0", "id": 1, "method": "review_begin", "params": {"code": code}},
        "alice",
    )
    assert response["error"]["code"] == -32602
    assert "cannot be displayed" in response["error"]["message"]
    assert "sensitive_example" not in str(response)
    assert coordinator.next_review() is None
    plugin._execute_via_queue.assert_not_called()


@pytest.mark.asyncio
async def test_socket_review_disconnect_cancels_session_approvals(
    server_mod: Any,
) -> None:
    """Disconnect cancels pending and committed tickets for that connection."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "alice" else None)
    )
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=authenticator
    )
    coordinator = approval.ReviewCoordinator(1)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._running = True
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    bridge = SocketBridge(
        host="127.0.0.1",
        port=port,
        client_id="alice",
        signer=lambda message: hmac.digest(secret, message, "sha256"),
    )
    other = SocketBridge(
        host="127.0.0.1",
        port=port,
        client_id="alice",
        signer=lambda message: hmac.digest(secret, message, "sha256"),
    )
    try:
        await bridge.connect()
        response = await bridge._send_request("review_begin", {"code": "print(1)"})
        review_id = response["review_id"]
        request = coordinator.next_review()
        assert request is not None
        await bridge.disconnect()
        assert (
            await asyncio.wait_for(asyncio.to_thread(request.wait_for_decision), 2)
            == approval.ApprovalState.DENIED
        )
        assert not request.decide(approved=True)
        assert coordinator.next_execution() is None
        await bridge.connect()
        result = await bridge._send_request("review_commit", {"review_id": review_id})
        assert result == {"scheduled": False}

        response2 = await bridge._send_request("review_begin", {"code": "print(2)"})
        request2 = coordinator.next_review()
        assert request2 is not None and request2.decide(approved=True)
        await other.connect()
        assert not (
            await other._send_request(
                "review_commit", {"review_id": response2["review_id"]}
            )
        )["scheduled"]
        assert (
            await bridge._send_request(
                "review_commit", {"review_id": response2["review_id"]}
            )
        )["scheduled"]
        await bridge.disconnect()
        async with asyncio.timeout(2):
            while request2.state == approval.ApprovalState.APPROVED:  # noqa: ASYNC110
                await asyncio.sleep(0.01)
        assert coordinator.next_execution() is None
    finally:
        await bridge.disconnect()
        await other.disconnect()
        coordinator.close()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_xmlrpc_does_not_expose_unbound_review_methods(server_mod: Any) -> None:
    """XML-RPC cannot bypass session ownership with experimental review calls."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "alice" else None)
    )
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", xmlrpc_port=0, authenticator=authenticator
    )
    plugin._execute_via_queue = MagicMock(
        return_value={"success": True, "result": True}
    )
    plugin._running = True
    thread = threading.Thread(target=plugin._run_xmlrpc_server)
    thread.start()
    bridge = None
    try:
        assert await asyncio.to_thread(plugin._listener_ready["xmlrpc"].wait, 3)
        port = plugin._xmlrpc_server.server_address[1]
        bridge = XmlRpcBridge(
            host="127.0.0.1",
            port=port,
            timeout=2,
            client_id="alice",
            signer=lambda message: hmac.digest(secret, message, "sha256"),
        )
        await bridge.connect()
        with pytest.raises(xmlrpc.client.Fault, match="not supported"):
            await bridge._run_proxy_call(lambda proxy: proxy.review_begin("pass"), 2)
    finally:
        if bridge is not None:
            await bridge.disconnect()
        plugin._running = False
        await asyncio.to_thread(thread.join, 3)
        if plugin._xmlrpc_server is not None:
            plugin._xmlrpc_server.server_close()
        assert not thread.is_alive()


def test_reviewed_queue_executes_only_claimed_content_and_returns_owner_result(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The GUI queue executes a committed, approved ticket exactly once."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    coordinator = approval.ReviewCoordinator(2)
    broker = approval.LeasedReviewBroker(coordinator, 2)
    plugin._review_broker = broker
    plugin._execute_code_sync = MagicMock(return_value={"success": True, "result": 5})
    payload = approval.ApprovalPayload("execute_python", b"_result_ = 5")
    review_id = broker.begin("alice", payload, 30)
    request = coordinator.next_review()
    assert request is not None
    assert plugin._health_ping()["pending_review"] is True
    with broker._lock:
        assert plugin._health_ping()["pending_review"] is None
    plugin._process_queue()
    plugin._execute_code_sync.assert_not_called()
    assert request.decide(approved=True)
    plugin._process_queue()
    plugin._execute_code_sync.assert_not_called()
    assert broker.commit("alice", review_id)
    assert plugin._health_ping()["pending_review"] is False
    observed = []

    def execute(_code: str) -> dict[str, Any]:
        observed.append(plugin._health_ping())
        return {"success": True, "result": 5}

    plugin._execute_code_sync.side_effect = execute
    plugin._process_queue()
    assert observed[0]["work_elapsed_ms"] >= 0
    assert "_result_" not in json.dumps(observed)
    assert plugin._health_ping()["work_elapsed_ms"] is None
    plugin._process_queue()
    plugin._execute_code_sync.assert_called_once_with("_result_ = 5")
    assert broker.result("alice", review_id) == {"success": True, "result": 5}
    assert broker.result("bob", review_id) is None
    broker.close()


def test_reviewed_queue_fails_closed_without_gui(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A headless queue cannot run an approved GUI review ticket."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: False)
    console = SimpleNamespace(PrintWarning=MagicMock())
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(
        server_mod, "FreeCAD", SimpleNamespace(Console=console), raising=False
    )
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._review_broker = broker
    plugin._execute_code_sync = MagicMock()
    review_id = broker.begin(
        "alice", approval.ApprovalPayload("execute_python", b"pass"), 30
    )
    assert coordinator.next_review().decide(approved=True)
    assert broker.commit("alice", review_id)
    plugin._process_queue()
    plugin._execute_code_sync.assert_not_called()
    assert broker.result("alice", review_id) is None
    assert plugin._review_broker is None
    response = plugin._review_request(1, "review_begin", {"code": "pass"}, "alice")
    assert response["error"]["message"] == "Local review is unavailable"
    plugin._process_queue()
    console.PrintWarning.assert_called_once_with(
        "MCP Bridge: reviewed execution disabled; GUI thread unavailable.\n"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("change_target", [False, True])
async def test_file_review_binds_target_and_code_before_execution(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    change_target: bool,
) -> None:
    """Only the reviewed code may run, and changed file targets are rejected."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_code_sync = MagicMock(return_value={"success": True, "result": 42})
    coordinator = approval.ReviewCoordinator(2)
    broker = approval.LeasedReviewBroker(coordinator, 2)
    plugin._review_broker = broker
    path = tmp_path / "model.FCStd"
    path.write_text("original")
    response = await plugin._process_jsonrpc_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "review_begin_file",
            "params": {
                "code": "_result_ = 42",
                "path": str(path),
                "action": "read",
                "kind": "path",
            },
        },
        "alice",
    )
    review_id = response["result"]["review_id"]
    request = coordinator.next_review()
    assert request is not None
    assert request.payload.file_snapshot.resolved_path == str(path.resolve())
    assert request.decide(approved=True)
    assert not broker.commit("other-client", review_id)
    assert broker.commit("alice", review_id)
    if change_target:
        path.write_text("modified after approval")
    plugin._process_queue()
    result = broker.result("alice", review_id)
    assert result is not None
    if change_target:
        plugin._execute_code_sync.assert_not_called()
        assert result["error_type"] == "FileTargetChanged"
    else:
        plugin._execute_code_sync.assert_called_once_with("_result_ = 42")
        assert result["result"] == 42
    broker.close()


@pytest.mark.asyncio
async def test_missing_file_review_releases_document_reservation(
    server_mod: Any, tmp_path: Path
) -> None:
    """Repeated setup failures do not block a subsequent valid reservation."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    reservations_module = importlib.import_module(
        "freecad_mcp_bridge.document_reservations"
    )
    plugin = server_mod.FreecadMCPPlugin()
    reservations = reservations_module.DocumentReservations(1)
    plugin._document_reservations = reservations
    plugin._review_broker = approval.LeasedReviewBroker(
        approval.ReviewCoordinator(1), 1
    )
    document = object()
    for _ in range(33):
        token = reservations.reserve("Model", document)
        response = await plugin._review_begin_file(
            1,
            {
                "code": "pass",
                "path": str(tmp_path / "missing"),
                "action": "read",
                "kind": "path",
                "document_name": "Model",
                "document_token": token,
            },
            "alice",
        )
        assert response.get("error")
    token = reservations.reserve("Model", document)
    response = await plugin._review_begin_file(
        2, {"code": "pass", "document_token": token}, "alice"
    )
    assert response.get("error")
    response = await plugin._review_begin_file(
        3, {"code": "pass", "document_token": []}, "alice"
    )
    assert response.get("error")
    assert reservations.reserve("Model", document)
    plugin._review_broker.close()


@pytest.mark.asyncio
async def test_macro_review_uses_current_roots_once(
    server_mod: Any, tmp_path: Path
) -> None:
    """A review uses the current directory and keeps its selected target."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    old, current, system = (tmp_path / name for name in ("old", "current", "system"))
    for directory in (old, current, system):
        directory.mkdir()
    (old / "Demo.FCMacro").write_text("old")
    (current / "Demo.FCMacro").write_text("current")
    plugin._current_macro_review_roots = AsyncMock(
        return_value=(str(current), str(system))
    )
    coordinator = approval.ReviewCoordinator(2)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 2)
    response = await plugin._review_begin_file(
        1, {"code": "pass", "path": "Demo", "action": "read", "kind": "macro"}, "alice"
    )
    assert response.get("result")
    request = coordinator.next_review()
    assert request.payload.file_snapshot.resolved_path == str(
        (current / "Demo.FCMacro").resolve()
    )
    plugin._current_macro_review_roots.return_value = (str(old), str(system))
    assert request.payload.file_snapshot.resolved_path == str(
        (current / "Demo.FCMacro").resolve()
    )
    plugin._current_macro_review_roots.assert_awaited_once()
    request.cancel()
    plugin._review_broker.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_review", [False, True])
async def test_queued_review_owns_capture_after_capture_session_closes(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    cancel_review: bool,
) -> None:
    """A queued review keeps its capture until its own claim or cancellation."""
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(review_dialog, "create_close_relay", lambda _: MagicMock())
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    reservations = plugin._document_reservations
    document = object()
    capture = reservations.begin_capture("capture-session")
    token = reservations.reserve("Model", document, capture)
    path = tmp_path / "model.step"
    path.write_text("data")
    params = {
        "code": "pass",
        "path": str(path),
        "action": "read",
        "kind": "path",
        "document_name": "Model",
        "document_token": token,
    }
    response = await plugin._review_begin_file(1, params, "review-session")
    assert response.get("result")
    plugin._release_session_reservations({"capture-session"})
    plugin._release_review_document(token)
    duplicate = await plugin._review_begin_file(2, params, "other-review-session")
    assert duplicate.get("error")
    if cancel_review:
        plugin._review_broker.cancel_owner("review-session")
        with pytest.raises(ValueError, match="unavailable"):
            reservations.take(token, "Model", lambda _: document)
    else:
        assert reservations.take(token, "Model", lambda _: document)()
    plugin._shutdown_review()


@pytest.mark.asyncio
async def test_cancelled_capture_releases_late_session_reservation(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A capture queued before disconnect is reclaimed after it runs."""
    from freecad_mcp.bridge.socket import SocketBridge

    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(review_dialog, "create_close_relay", lambda _: MagicMock())
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    document = SimpleNamespace(Name="Model", FileName=str(tmp_path / "model.FCStd"))
    monkeypatch.setattr(
        server_mod, "FreeCAD", SimpleNamespace(ActiveDocument=document), raising=False
    )
    secret = b"a" * 32
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1",
        port=0,
        authenticator=auth.BridgeAuthenticator(
            auth.create_hmac_verifier(lambda _: secret)
        ),
    )
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    reservations = plugin._document_reservations
    reserve = MagicMock(wraps=reservations.reserve)
    monkeypatch.setattr(reservations, "reserve", reserve)
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    bridge = SocketBridge(
        host="127.0.0.1",
        port=port,
        client_id="alice",
        signer=lambda message: hmac.digest(secret, message, "sha256"),
    )
    task = asyncio.create_task(bridge.capture_review_document(None))
    try:
        async with asyncio.timeout(5):
            while plugin._request_queue.empty():  # noqa: ASYNC110
                await asyncio.sleep(0.005)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        plugin._process_queue()
        reserve.assert_called_once()
        async with asyncio.timeout(5):
            while plugin._socket_client_count:  # noqa: ASYNC110
                await asyncio.sleep(0.005)
        assert not reservations._entries
    finally:
        await bridge.disconnect()
        plugin._shutdown_review()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
@pytest.mark.parametrize("reserved_before_cancel", [True, False])
async def test_cancelled_capture_handler_reclaims_worker_reservation(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, reserved_before_cancel: bool
) -> None:
    """Handler cancellation cannot leave an executor's later reservation behind."""
    reservations_module = importlib.import_module(
        "freecad_mcp_bridge.document_reservations"
    )
    plugin = server_mod.FreecadMCPPlugin()
    reservations = reservations_module.DocumentReservations(1)
    plugin._document_reservations = reservations
    started, resume, finished = threading.Event(), threading.Event(), threading.Event()
    rejected: list[RuntimeError] = []

    def capture(_code: str, _timeout_ms: int) -> dict[str, Any]:
        token = next(iter(reservations._captures))
        if reserved_before_cancel:
            reservations.reserve("Model", object(), token)
        started.set()
        assert resume.wait(5)
        try:
            if not reserved_before_cancel:
                reservations.reserve("Model", object(), token)
        except RuntimeError as error:
            rejected.append(error)
        finally:
            finished.set()
        return {"success": True}

    monkeypatch.setattr(plugin, "_execute_via_queue", capture)
    task = asyncio.create_task(
        plugin._process_jsonrpc_request(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "capture_review_document",
                "params": {},
            },
            "owner",
        )
    )
    try:
        assert await asyncio.to_thread(started.wait, 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        resume.set()
        assert await asyncio.to_thread(finished.wait, 5)
        assert bool(rejected) is not reserved_before_cancel
        assert not reservations._entries
    finally:
        resume.set()


@pytest.mark.asyncio
async def test_timed_out_capture_does_not_discard_other_captures(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A timed-out capture invalidates its own attempt before a late reserve."""
    reservations_module = importlib.import_module(
        "freecad_mcp_bridge.document_reservations"
    )
    plugin = server_mod.FreecadMCPPlugin()
    reservations = reservations_module.DocumentReservations(2)
    plugin._document_reservations = reservations
    document = object()
    existing = reservations.begin_capture("owner")
    reservations.reserve("Model", document, existing)
    failed_attempts: list[str] = []

    def timeout(_code: str, _timeout_ms: int) -> dict[str, Any]:
        failed_attempts.append(next(iter(reservations._captures)))
        return {"success": False}

    monkeypatch.setattr(plugin, "_execute_via_queue", timeout)
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "capture_review_document",
        "params": {},
    }
    response = await plugin._process_jsonrpc_request(request, "owner")
    assert response["result"]["success"] is False
    with pytest.raises(RuntimeError, match="cancelled"):
        reservations.reserve("Other", object(), failed_attempts[0])
    assert reservations.take(existing, "Model", lambda _: document)()


@pytest.mark.asyncio
async def test_macro_roots_capture_uses_registered_gui_helper(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The actual execution globals capture live roots and reject non-GUI use."""
    plugin = server_mod.FreecadMCPPlugin()
    freecad = SimpleNamespace(
        getUserMacroDir=MagicMock(return_value=str(tmp_path / "first")),
        getResourceDir=MagicMock(return_value=str(tmp_path / "resources")),
    )
    monkeypatch.setattr(server_mod, "FreeCAD", freecad, raising=False)
    monkeypatch.setattr(server_mod, "FreeCADGui", object(), raising=False)
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_via_queue = plugin._execute_code_sync
    assert await plugin._current_macro_review_roots() == (
        str(tmp_path / "first"),
        str(tmp_path / "resources" / "Macro"),
    )
    freecad.getUserMacroDir.return_value = str(tmp_path / "second")
    assert (await plugin._current_macro_review_roots())[0] == str(tmp_path / "second")
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: False)
    with pytest.raises(ValueError, match="Macro directories unavailable"):
        await plugin._current_macro_review_roots()


@pytest.mark.asyncio
async def test_macro_roots_captured_through_gui_queue(server_mod: Any) -> None:
    """A failed queue capture fails closed and never uses stale roots."""
    plugin = server_mod.FreecadMCPPlugin()
    plugin._execute_via_queue = MagicMock(
        return_value={"success": True, "result": ["/user", "/system"]}
    )
    assert await plugin._current_macro_review_roots() == ("/user", "/system")
    plugin._execute_via_queue.assert_called_once_with(
        "_result_ = _robust_mcp_macro_review_roots()"
    )
    plugin._execute_via_queue.return_value = {"success": False}
    with pytest.raises(ValueError):
        await plugin._current_macro_review_roots()


@pytest.mark.asyncio
async def test_macro_file_review_resolves_local_search_order_and_rejects_paths(
    server_mod: Any, tmp_path: Path
) -> None:
    """A macro name is resolved by FreeCAD's user/system search order."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    user, system = tmp_path / "user", tmp_path / "system"
    user.mkdir()
    system.mkdir()
    (system / "Demo.FCMacro").write_text("system")
    plugin._current_macro_review_roots = AsyncMock(
        return_value=(str(user), str(system))
    )
    coordinator = approval.ReviewCoordinator(2)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 2)
    params = {"code": "pass", "path": "Demo", "action": "read", "kind": "macro"}
    response = await plugin._review_begin_file(1, params, "alice")
    assert response.get("result")
    request = coordinator.next_review()
    assert request.payload.file_snapshot.resolved_path == str(
        (system / "Demo.FCMacro").resolve()
    )
    request.cancel()
    params["path"] = "../other"
    response = await plugin._review_begin_file(2, params, "alice")
    assert response["error"]["message"] == "File review unavailable or invalid"
    plugin._review_broker.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("create_shadow", [False, True])
async def test_macro_file_review_rejects_new_higher_priority_target(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    create_shadow: bool,
) -> None:
    """A newly created user macro cannot replace a reviewed system macro."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_code_sync = MagicMock(return_value={"success": True})
    user, system = tmp_path / "user", tmp_path / "system"
    user.mkdir()
    system.mkdir()
    (system / "Demo.FCMacro").write_text("system")
    plugin._current_macro_review_roots = AsyncMock(
        return_value=(str(user), str(system))
    )
    coordinator = approval.ReviewCoordinator(2)
    broker = approval.LeasedReviewBroker(coordinator, 2)
    plugin._review_broker = broker
    response = await plugin._review_begin_file(
        1, {"code": "pass", "path": "Demo", "action": "read", "kind": "macro"}, "alice"
    )
    review_id = response["result"]["review_id"]
    request = coordinator.next_review()
    assert request.decide(approved=True)
    assert broker.commit("alice", review_id)
    if create_shadow:
        (user / "Demo.FCMacro").write_text("new user macro")
    plugin._process_queue()
    result = broker.result("alice", review_id)
    if create_shadow:
        assert result["error_type"] == "FileTargetChanged"
        plugin._execute_code_sync.assert_not_called()
    else:
        plugin._execute_code_sync.assert_called_once_with(
            "pass",
            initial_globals={
                "_robust_mcp_reviewed_file_path": str(
                    (system / "Demo.FCMacro").resolve()
                )
            },
        )
    broker.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["write", "delete"])
async def test_macro_file_review_rejects_external_symlink(
    server_mod: Any, tmp_path: Path, action: str
) -> None:
    """A macro mutation cannot follow a symlink outside the user macro root."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    user = tmp_path / "user"
    user.mkdir()
    external = tmp_path / "external.FCMacro"
    external.write_text("preserve")
    try:
        (user / "Demo.FCMacro").symlink_to(external)
    except OSError:
        pytest.skip("Symlink creation is unavailable")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(user),))
    plugin._review_broker = approval.LeasedReviewBroker(
        approval.ReviewCoordinator(2), 2
    )
    response = await plugin._review_begin_file(
        1, {"code": "pass", "path": "Demo", "action": action, "kind": "macro"}, "alice"
    )
    assert response["error"]["message"] == "File review unavailable or invalid"
    assert external.read_text() == "preserve"
    plugin._review_broker.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["write", "delete"])
async def test_macro_file_review_binds_mutation_path(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, action: str
) -> None:
    """Macro writes and deletes receive the destination that was reviewed."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_code_sync = MagicMock(return_value={"success": True})
    if action == "delete":
        (tmp_path / "Demo.FCMacro").write_text("original")
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    coordinator = approval.ReviewCoordinator(2)
    broker = approval.LeasedReviewBroker(coordinator, 2)
    plugin._review_broker = broker
    response = await plugin._review_begin_file(
        1, {"code": "pass", "path": "Demo", "action": action, "kind": "macro"}, "alice"
    )
    review_id = response["result"]["review_id"]
    assert coordinator.next_review().decide(approved=True)
    assert broker.commit("alice", review_id)
    plugin._process_queue()
    plugin._execute_code_sync.assert_called_once_with(
        "pass",
        initial_globals={
            "_robust_mcp_reviewed_file_path": str((tmp_path / "Demo.FCMacro").resolve())
        },
    )
    broker.close()


@pytest.mark.asyncio
async def test_reviewed_macro_delete_removes_link_not_target(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Reviewing a macro symlink deletes its entry, preserving its target."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    target = tmp_path / "Original.FCMacro"
    target.write_text("original")
    link = tmp_path / "Demo.FCMacro"
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    other_macro = other_dir / "Demo.FCMacro"
    other_macro.write_text("other")
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation is unavailable")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)

    from freecad_mcp.bridge.base import ExecutionResult
    from freecad_mcp.tools.macros import register_macro_tools

    registered: dict[str, Any] = {}
    mcp = MagicMock()
    mcp.tool = lambda **_kwargs: lambda func: registered.setdefault(func.__name__, func)
    generated = []

    async def capture(code: str) -> ExecutionResult:
        generated.append(code)
        return ExecutionResult(
            success=True,
            result={"success": True},
            stdout="",
            stderr="",
            execution_time_ms=1,
        )

    async def get_bridge() -> Any:
        return SimpleNamespace(execute_python=capture)

    register_macro_tools(mcp, get_bridge, allow_unsafe_code=False)
    await registered["delete_macro"]("Demo")

    def execute(code: str, *, initial_globals: dict[str, str]) -> dict[str, Any]:
        env: dict[str, Any] = dict(initial_globals)
        env["FreeCAD"] = SimpleNamespace(getUserMacroDir=lambda _create: str(other_dir))
        exec(code, env)  # noqa: S102 - execute the generated macro deletion
        return {"success": True, "result": env["_result_"]}

    plugin._execute_code_sync = execute
    coordinator = approval.ReviewCoordinator(2)
    broker = approval.LeasedReviewBroker(coordinator, 2)
    plugin._review_broker = broker
    response = await plugin._review_begin_file(
        1,
        {"code": generated[0], "path": "Demo", "action": "delete", "kind": "macro"},
        "alice",
    )
    review_id = response["result"]["review_id"]
    assert coordinator.next_review().decide(approved=True)
    assert broker.commit("alice", review_id)
    plugin._process_queue()
    assert broker.result("alice", review_id)["success"]
    assert not link.is_symlink()
    assert target.read_text() == "original"
    assert other_macro.read_text() == "other"
    broker.close()


@pytest.mark.asyncio
async def test_review_preference_bypass_runs_only_on_review_protocol(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A local bypass still uses authenticated review and single-use commit."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    policy_module = importlib.import_module("freecad_mcp_bridge.review_policy")
    dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "alice" else None)
    )
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=authenticator
    )
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_code_sync = MagicMock(return_value={"success": True, "result": 42})
    coordinator = approval.ReviewCoordinator(1)
    policy = policy_module.ReviewPolicy()
    policy.configure("execute_python", require_review=False)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._review_controller = dialog.ReviewDialogController(
        coordinator, policy=policy
    )
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    bridge = SocketBridge(
        host="127.0.0.1",
        port=port,
        client_id="alice",
        signer=lambda message: hmac.digest(secret, message, "sha256"),
    )

    async def process_queue() -> None:
        while True:
            plugin._process_queue()
            await asyncio.sleep(0.005)

    worker = asyncio.create_task(process_queue())
    requests = []
    original_send = bridge._send_request_once

    async def record_request(request, *args, **kwargs):
        response = await original_send(request, *args, **kwargs)
        requests.append((request["method"], request["params"], response))
        return response

    monkeypatch.setattr(bridge, "_send_request_once", record_request)
    try:
        result = await bridge.execute_reviewed_python("_result_ = 42")
        assert result.success and result.result == 42
        begin = next(item for item in requests if item[0] == "review_begin")
        commit = next(item for item in requests if item[0] == "review_commit")
        assert commit[1]["review_id"] == begin[2]["review_id"]
        assert not any(item[0] == "execute" for item in requests)
        plugin._execute_code_sync.assert_called_once_with("_result_ = 42")
    finally:
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker
        plugin._review_controller.close()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_client_rejects_oversized_review_before_dispatch(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The client frame limit prevents an oversized review reaching the broker."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "alice" else None)
    )
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=authenticator
    )
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_code_sync = MagicMock()
    coordinator = approval.ReviewCoordinator(1)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 1)
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    bridge = SocketBridge(
        host="127.0.0.1",
        port=port,
        client_id="alice",
        signer=lambda message: hmac.digest(secret, message, "sha256"),
    )
    try:
        await bridge.connect()
        result = await bridge.execute_reviewed_python("x" * 50_000)
        assert not result.success
        assert result.error_type == "ReviewUnavailable"
        assert "socket frame limit" in result.stderr
        assert coordinator.next_review() is None
        plugin._execute_code_sync.assert_not_called()
        assert await bridge.ping() >= 0
    finally:
        await bridge.disconnect()
        coordinator.close()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_socket_reviewed_execution_returns_result_only_to_same_session(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An authenticated review result remains bound to its socket session."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "alice" else None)
    )
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=authenticator
    )
    plugin._running = True
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    plugin._execute_code_sync = MagicMock(return_value={"success": True, "result": 5})
    coordinator = approval.ReviewCoordinator(1)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 1)
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]

    def signer(message: bytes) -> bytes:
        return hmac.digest(secret, message, "sha256")

    first = SocketBridge(host="127.0.0.1", port=port, client_id="alice", signer=signer)
    second = SocketBridge(host="127.0.0.1", port=port, client_id="alice", signer=signer)
    try:
        await first.connect()
        await second.connect()
        review_id = (
            await first._send_request("review_begin", {"code": "_result_ = 5"})
        )["review_id"]
        request = coordinator.next_review()
        assert request.decide(approved=True)
        assert (await first._send_request("review_commit", {"review_id": review_id}))[
            "scheduled"
        ]
        plugin._process_queue()
        plugin._execute_code_sync.assert_called_once_with("_result_ = 5")
        assert (await second._send_request("review_result", {"review_id": review_id}))[
            "result"
        ] is None
        assert (await first._send_request("review_result", {"review_id": review_id}))[
            "result"
        ] == {"success": True, "result": 5}
    finally:
        await first.disconnect()
        await second.disconnect()
        coordinator.close()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


def test_experimental_review_refuses_unavailable_gui(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A headless or stopped bridge cannot enable local GUI approval."""
    plugin = server_mod.FreecadMCPPlugin()
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: False)
    with pytest.raises(RuntimeError, match="running GUI queue"):
        plugin._enable_experimental_review()
    plugin._running = True
    plugin._timer = MagicMock()
    with pytest.raises(RuntimeError, match="running GUI queue"):
        plugin._enable_experimental_review()
    assert plugin._review_broker is None
    plugin._timer = None
    plugin._running = False


@pytest.mark.parametrize("gui", [True, False])
def test_test_instance_marker_uses_informational_gui_output(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    gui: bool,
) -> None:
    """The test marker is informational in GUI and remains on stderr headlessly."""
    console = MagicMock()
    monkeypatch.setenv("FREECAD_MCP_TESTING", "1")
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    monkeypatch.setattr(
        server_mod,
        "FreeCAD",
        SimpleNamespace(GuiUp=gui, Console=console),
        raising=False,
    )
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: False)
    plugin = server_mod.FreecadMCPPlugin(authenticator=MagicMock())
    plugin._start_queue_processor = MagicMock()
    plugin._start_status_updates = MagicMock()
    plugin._launch_listeners = MagicMock()
    plugin._await_listeners = MagicMock(return_value={})
    plugin._report_started = MagicMock()
    try:
        plugin.start()
        marker = f"FREECAD_MCP_BRIDGE_INSTANCE_ID={plugin.instance_id}"
        if gui:
            console.PrintMessage.assert_any_call(marker + "\n")
            assert marker not in capsys.readouterr().err
        else:
            assert marker in capsys.readouterr().err
    finally:
        plugin.stop()


def test_review_setup_failure_leaves_regular_bridge_available(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A review setup error disables review without disabling modeling."""
    plugin = server_mod.FreecadMCPPlugin(authenticator=MagicMock())
    plugin._timer = MagicMock()
    plugin._start_queue_processor = MagicMock()
    plugin._start_status_updates = MagicMock()
    plugin._stop_status_updates = MagicMock()
    plugin._launch_listeners = MagicMock()
    plugin._await_listeners = MagicMock(return_value={})
    plugin._report_started = MagicMock()
    plugin._enable_experimental_review = MagicMock(side_effect=RuntimeError("Qt"))
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    try:
        plugin.start()
        assert plugin.is_running
        assert plugin._review_broker is None
        plugin._launch_listeners.assert_called_once()
        response = plugin._review_request(1, "review_begin", {"code": "pass"}, "alice")
        assert response["error"]["message"] == "Local review is unavailable"
    finally:
        plugin.stop()


def test_experimental_review_stop_cancels_pending_requests(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stopping on the GUI thread closes the broker and denies pending review."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(
        review_dialog, "create_close_relay", lambda _controller: MagicMock()
    )
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._stop_status_updates = MagicMock()
    plugin._enable_experimental_review()
    broker = plugin._review_broker
    review_id = broker.begin(
        "alice", approval.ApprovalPayload("execute_python", b"pass"), 30
    )
    plugin.stop()
    assert broker.status("alice", review_id) is None
    assert not broker.commit("alice", review_id)
    assert plugin._review_controller is None
    assert plugin._review_broker is None
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    assert plugin._review_broker is not broker
    plugin.stop()


def test_gui_restart_closes_pending_review_controller(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A queued worker-thread shutdown cannot disable review on GUI restart."""
    plugin = server_mod.FreecadMCPPlugin()
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(
        review_dialog, "create_close_relay", lambda _controller: MagicMock()
    )
    old = MagicMock()
    old._closed = False
    plugin._review_controller = old
    plugin._review_broker = None
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    old.close.assert_called_once_with()
    assert plugin._review_controller is not old
    assert plugin._review_broker is not None
    plugin._shutdown_review()


@pytest.mark.asyncio
async def test_reviewed_macro_executes_captured_bytes(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A file replacement after approval cannot change the executed macro."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._review_broker = broker
    macro = tmp_path / "example.FCMacro"
    macro.write_bytes(b"_result_ = value + 1\n")
    response = await plugin._review_begin_macro(
        1, {"macro_name": "example", "args": {"value": 41}}, "alice"
    )
    review_id = response["result"]["review_id"]
    request = coordinator.next_review()
    assert request.payload.content == b"_result_ = value + 1\n"
    assert request.decide(approved=True)
    macro.write_bytes(b"_result_ = 999\n")
    assert broker.commit("alice", review_id)
    plugin._process_reviewed_queue()
    assert broker.result("alice", review_id)["result"] == 42
    broker.close()


@pytest.mark.asyncio
async def test_reviewed_macro_rejects_reserved_argument(
    server_mod: Any, tmp_path: Path
) -> None:
    """An argument cannot replace the execution environment or built-ins."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    coordinator = approval.ReviewCoordinator(1)
    plugin._review_broker = approval.LeasedReviewBroker(coordinator, 1)
    (tmp_path / "example.FCMacro").write_text("_result_ = 42\n")
    response = await plugin._review_begin_macro(
        1, {"macro_name": "example", "args": {"__builtins__": {}}}, "alice"
    )
    assert "error" in response
    assert coordinator.next_review() is None
    valid = await plugin._review_begin_macro(
        2, {"macro_name": "example", "args": {}}, "alice"
    )
    assert "review_id" in valid["result"]
    plugin._review_broker.close()


@pytest.mark.asyncio
async def test_socket_reviewed_macro_uses_authenticated_session(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Only the requesting session can commit its reviewed macro snapshot."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    secret = b"a" * 32
    authenticator = auth.BridgeAuthenticator(
        auth.create_hmac_verifier(lambda client: secret if client == "alice" else None)
    )
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1", port=0, authenticator=authenticator
    )
    plugin._running = True
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    (tmp_path / "example.FCMacro").write_bytes(b"_result_ = value\n")
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._review_broker = broker
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]

    def signer(message: bytes) -> bytes:
        return hmac.digest(secret, message, "sha256")

    first = SocketBridge(host="127.0.0.1", port=port, client_id="alice", signer=signer)
    second = SocketBridge(host="127.0.0.1", port=port, client_id="alice", signer=signer)
    try:
        await first.connect()
        await second.connect()
        review_id = (
            await first._send_request(
                "review_begin_macro", {"macro_name": "example", "args": {"value": 42}}
            )
        )["review_id"]
        request = coordinator.next_review()
        assert request.decide(approved=True)
        assert not (
            await second._send_request("review_commit", {"review_id": review_id})
        )["scheduled"]
        assert (await first._send_request("review_commit", {"review_id": review_id}))[
            "scheduled"
        ]
        plugin._process_queue()
        assert (await first._send_request("review_result", {"review_id": review_id}))[
            "result"
        ]["result"] == 42
    finally:
        await first.disconnect()
        await second.disconnect()
        broker.close()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_reviewed_macro_executes_displayed_utf8_text(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An encoding cookie cannot turn displayed comments into hidden code."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._review_broker = broker
    (tmp_path / "example.FCMacro").write_bytes(
        b"# coding: unicode_escape\r\n# harmless\\u000a_result_ = 999\r\n"
        b'if __name__ == "__main__" and "_result_" not in globals():\r\n'
        b"    _result_ = 42\r\n"
    )
    response = await plugin._review_begin_macro(
        1, {"macro_name": "example", "args": {}}, "alice"
    )
    review_id = response["result"]["review_id"]
    assert coordinator.next_review().decide(approved=True)
    assert broker.commit("alice", review_id)
    plugin._process_reviewed_queue()
    result = broker.result("alice", review_id)
    assert result["success"] and result["result"] == 42
    broker.close()


@pytest.mark.asyncio
async def test_reviewed_macro_normalizes_and_rejects_colliding_arguments(
    server_mod: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review and execution use the same Python-normalized argument names."""
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    coordinator = approval.ReviewCoordinator(2)
    broker = approval.LeasedReviewBroker(coordinator, 2)
    plugin._review_broker = broker
    (tmp_path / "example.FCMacro").write_text("_result_ = K\n")
    response = await plugin._review_begin_macro(
        1, {"macro_name": "example", "args": {"\u212a": 42}}, "alice"
    )
    request_id = response["result"]["review_id"]
    request = coordinator.next_review()
    assert json.loads(request.payload.macro_args_json) == {"K": 42}
    assert request.decide(approved=True)
    assert broker.commit("alice", request_id)
    plugin._process_reviewed_queue()
    assert broker.result("alice", request_id)["result"] == 42
    collision = await plugin._review_begin_macro(
        2, {"macro_name": "example", "args": {"\u212a": 42, "K": 43}}, "alice"
    )
    assert "error" in collision
    assert coordinator.next_review() is None
    broker.close()


@pytest.mark.asyncio
async def test_reviewed_macro_traceback_uses_captured_source(
    server_mod: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A replaced macro cannot supply the traceback line for approved code."""
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._current_macro_review_roots = AsyncMock(return_value=(str(tmp_path),))
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin._review_broker = broker
    macro = tmp_path / "example.FCMacro"
    macro.write_text('raise ValueError("approved line")\n')
    response = await plugin._review_begin_macro(
        1, {"macro_name": "example", "args": {}}, "alice"
    )
    request_id = response["result"]["review_id"]
    assert coordinator.next_review().decide(approved=True)
    macro.write_text('raise ValueError("replacement line")\n')
    assert broker.commit("alice", request_id)
    plugin._process_reviewed_queue()
    result = broker.result("alice", request_id)
    assert result["success"] is False
    assert 'raise ValueError("approved line")' in result["error_traceback"]
    assert "replacement line" not in result["error_traceback"]
    broker.close()


def test_document_selection_reservation_survives_name_reuse(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GUI selection holds the original wrapper until the review claims it."""
    import importlib

    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(
        review_dialog, "create_close_relay", lambda _controller: MagicMock()
    )
    original = SimpleNamespace(Name="Model", FileName="/tmp/model.FCStd")
    current = [original]
    freecad = MagicMock()
    freecad.ActiveDocument = original
    freecad.getDocument.side_effect = lambda name: (
        current[0] if name == "Model" else None
    )
    monkeypatch.setattr(server_mod, "FreeCAD", freecad, raising=False)
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    selected = plugin._capture_review_document(None)
    assert selected and selected["name"] == "Model"
    current[0] = SimpleNamespace(Name="Model", FileName="/tmp/model.FCStd")
    guard = plugin._document_reservations.take(
        selected["token"], "Model", freecad.getDocument
    )
    assert not guard()
    with pytest.raises(ValueError, match="unavailable"):
        plugin._document_reservations.take(
            selected["token"], "Model", freecad.getDocument
        )
    plugin._shutdown_review()


def test_unsaved_document_selection_does_not_consume_reservations(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Repeated invalid saves leave capacity for a corrected save."""
    import importlib

    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(review_dialog, "create_close_relay", lambda _: MagicMock())
    document = SimpleNamespace(Name="Model", FileName="")
    freecad = MagicMock()
    freecad.ActiveDocument = document
    monkeypatch.setattr(server_mod, "FreeCAD", freecad, raising=False)
    plugin = server_mod.FreecadMCPPlugin()
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    for _ in range(server_mod.MAX_PENDING_REQUESTS + 1):
        assert plugin._capture_review_document(None, True) == {
            "name": "Model",
            "path": "",
            "token": "",
        }
    selected = plugin._capture_review_document(None)
    assert selected and selected["token"]
    plugin._shutdown_review()


@pytest.mark.asyncio
@pytest.mark.parametrize("replace_document", [False, True])
async def test_reserved_file_review_rejects_document_replaced_before_dialog(
    server_mod: Any,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    replace_document: bool,
) -> None:
    """The original GUI selection, not a later same-named document, is bound."""
    from freecad_mcp.bridge.file_review import (
        file_review_document,
        file_review_document_token,
    )

    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    review_dialog = importlib.import_module("freecad_mcp_bridge.review_dialog")
    monkeypatch.setattr(
        review_dialog, "create_close_relay", lambda _controller: MagicMock()
    )
    monkeypatch.setattr(server_mod, "_review_gui_thread_ready", lambda: True)
    monkeypatch.setattr(server_mod, "FREECAD_AVAILABLE", True)
    original = SimpleNamespace(Name="Model", FileName=str(tmp_path / "model.FCStd"))
    current = [original]
    freecad = MagicMock()
    freecad.ActiveDocument = original
    freecad.getDocument.side_effect = lambda name: (
        current[0] if name == "Model" else None
    )
    monkeypatch.setattr(server_mod, "FreeCAD", freecad, raising=False)
    secret = b"a" * 32
    plugin = server_mod.FreecadMCPPlugin(
        host="127.0.0.1",
        port=0,
        authenticator=auth.BridgeAuthenticator(
            auth.create_hmac_verifier(lambda _: secret)
        ),
    )
    plugin._running = True
    plugin._timer = MagicMock()
    plugin._enable_experimental_review()
    plugin._review_controller._policy.configure("file_operation", require_review=False)
    original_execute = plugin._execute_code_sync
    executed = []

    def execute(code, **kwargs):
        if "_robust_mcp_capture_document" in code:
            return original_execute(code, **kwargs)
        executed.append(code)
        return {"success": True, "result": True}

    monkeypatch.setattr(plugin, "_execute_code_sync", execute)
    await plugin._start_socket_server()
    port = plugin._socket_server.sockets[0].getsockname()[1]
    bridge = SocketBridge(
        host="127.0.0.1",
        port=port,
        client_id="alice",
        signer=lambda message: hmac.digest(secret, message, "sha256"),
    )

    async def process_queue():
        while True:
            plugin._process_queue()
            await asyncio.sleep(0.005)

    worker = asyncio.create_task(process_queue())
    target = tmp_path / "target.FCStd"
    target.write_text("original")
    try:
        selected = await bridge.capture_review_document(None)
        assert selected and selected["name"] == "Model"
        if replace_document:
            current[0] = SimpleNamespace(Name="Model", FileName=str(target))
        name_token = file_review_document.set(selected["name"])
        reservation_token = file_review_document_token.set(selected["token"])
        try:
            result = await bridge.execute_reviewed_file(
                "_result_ = 42", str(target), "write", "path"
            )
        finally:
            file_review_document_token.reset(reservation_token)
            file_review_document.reset(name_token)
        assert result.success is not replace_document
        assert executed == ([] if replace_document else ["_result_ = 42"])
    finally:
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker
        plugin._shutdown_review()
        plugin._running = False
        plugin._socket_server.close()
        await plugin._socket_server.wait_closed()


@pytest.mark.asyncio
async def test_authenticated_health_across_restart(server_mod: Any) -> None:
    """A stopped bridge cannot carry pending code or stale telemetry into a new run."""
    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    secret = b"a" * 32
    plugin = server_mod.FreecadMCPPlugin(
        port=0,
        xmlrpc_port=0,
        authenticator=auth.BridgeAuthenticator(
            auth.create_hmac_verifier({"alice": secret}.get)
        ),
    )
    plugin._start_queue_processor = MagicMock()
    plugin._start_status_updates = MagicMock()
    plugin._stop_status_updates = MagicMock()

    def signer(message: bytes) -> bytes:
        return hmac.digest(secret, message, "sha256")

    def clients() -> list[SocketBridge | XmlRpcBridge]:
        return [
            SocketBridge(
                port=plugin._socket_server.sockets[0].getsockname()[1],
                client_id="alice",
                signer=signer,
            ),
            XmlRpcBridge(
                port=plugin._xmlrpc_server.server_address[1],
                client_id="alice",
                signer=signer,
            ),
        ]

    await asyncio.to_thread(plugin.start)
    first = clients()
    try:
        initial = plugin.instance_id
        for client in first:
            await client.connect()
        async with asyncio.TaskGroup() as tasks:
            calls = [
                tasks.create_task(client.execute_python("private_code()"))
                for client in first
            ]
            async with asyncio.timeout(3):
                while plugin._request_queue.qsize() != 2:  # noqa: ASYNC110
                    await asyncio.sleep(0.01)
            for client in first:
                status = await client.get_status()
                assert status.health and status.health["instance_id"] == initial
                assert status.health["queue_depth"] == 2
                assert "private_code" not in repr(status)
            plugin._last_gui_tick = time.monotonic()
            await asyncio.to_thread(plugin.stop)
        assert all(not call.result().success for call in calls)
        for client in first:
            assert not (await client.get_status()).connected
        await asyncio.to_thread(plugin.start)
        assert plugin.instance_id != initial
        for client in clients():
            status = await client.get_status()
            assert status.health and status.health["instance_id"] == plugin.instance_id
            assert status.health["queue_depth"] == 0
            assert status.health["last_gui_tick_age_ms"] is None
            assert status.health["work_elapsed_ms"] is None
            assert status.health["pending_review"] is False
    finally:
        for client in first:
            await client.disconnect()
        await asyncio.to_thread(plugin.stop)


@pytest.mark.parametrize("running", [True, False])
def test_review_dispatch_cancellation(server_mod: Any, running: bool) -> None:
    """A private key can cancel only an approved, unclaimed dispatch."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    plugin = server_mod.FreecadMCPPlugin()
    plugin._review_broker = broker
    ticket = broker.begin(
        "alice", approval.ApprovalPayload("execute_python", b"pass"), 30
    )
    request = coordinator.next_review()
    assert request.decide(approved=True)
    key = "a" * 64
    progress = server_mod.Dispatch(30000)
    plugin._dispatches[key] = progress
    assert broker.commit("alice", ticket, dispatch=progress)
    dispatch = {"instance_id": plugin.instance_id, "key": key}
    with pytest.raises(ValueError):
        plugin._inspect_dispatch({**dispatch, "instance_id": "old"}, True)
    with pytest.raises(ValueError):
        plugin._inspect_dispatch({**dispatch, "key": ticket}, True)
    assert plugin._inspect_dispatch(dispatch, False) == "queued"
    if running:
        assert broker.claim_next()
        assert plugin._inspect_dispatch(dispatch, True) == "running"
    else:
        assert plugin._inspect_dispatch(dispatch, True) == "cancelled"
        assert broker.result("alice", ticket)["error_type"] == "OperationCancelled"
        assert broker.result("bob", ticket) is None
    assert broker.claim_next() is None
    broker.close()


@pytest.mark.parametrize("mode", ["socket", "xmlrpc"])
@pytest.mark.parametrize("failure", ["reply_lost", "caller_gone", "queue_expired"])
async def test_reconcile_tracked_mutation(
    server_mod: Any, mode: str, failure: str
) -> None:
    """Lose the reply on a real authenticated listener and recover without replay."""
    from freecad_mcp.tools.operations import Operations, _owner

    auth = importlib.import_module("freecad_mcp_bridge.authentication")
    secret = b"a" * 32
    plugin = server_mod.FreecadMCPPlugin(
        port=0,
        xmlrpc_port=0,
        authenticator=auth.BridgeAuthenticator(
            auth.create_hmac_verifier({"alice": secret}.get)
        ),
    )
    plugin._start_queue_processor = MagicMock()
    plugin._start_status_updates = MagicMock()
    plugin._stop_status_updates = MagicMock()
    release = threading.Event()
    paused = threading.Event()
    mutations: list[str] = []
    original = plugin._execute_via_queue

    def mutate(code: str) -> dict[str, Any]:
        if failure == "caller_gone":
            paused.set()
            assert release.wait(10)
        mutations.append(code)
        return {"success": True, "result": {"committed": True, "private": "payload"}}

    def hold_reply(*args: Any) -> dict[str, Any]:
        reply = original(*args)
        if failure == "reply_lost":
            paused.set()
            assert release.wait(10)
        return reply

    plugin._execute_code_sync = mutate
    plugin._execute_via_queue = hold_reply
    await asyncio.to_thread(plugin.start)
    cls = SocketBridge if mode == "socket" else XmlRpcBridge
    port = (
        plugin._socket_server.sockets[0].getsockname()[1]
        if mode == "socket"
        else plugin._xmlrpc_server.server_address[1]
    )
    client = cls(
        port=port,
        client_id="alice",
        signer=lambda data: hmac.digest(secret, data, "sha256"),
    )
    ledger = Operations(AsyncMock(return_value=client))
    owner = _owner.set(b"alice")
    try:
        await client.connect()
        op = ledger.reserve(b"alice", plugin.instance_id, "create_document")
        op.wait_timeout_ms = 1000 if failure == "reply_lost" else 5000
        op.queue_timeout_ms = 1000 if failure == "queue_expired" else 5000
        op.state = "running"

        async def submit(_ctx: Any) -> dict[str, Any]:
            result = await client.execute_python("mutate_once()")
            assert result.error_type == (
                "OperationCancelled" if failure == "queue_expired" else "TimeoutError"
            )
            return {"isError": True}

        async with asyncio.timeout(10), asyncio.TaskGroup() as tasks:
            call = tasks.create_task(ledger._invoke(MagicMock(), submit, op))
            while plugin._request_queue.empty():  # noqa: ASYNC110
                await asyncio.sleep(0.01)
            if failure == "queue_expired":
                await call
                plugin._process_queue()
                assert not mutations
                assert (await ledger.lookup(op.operation_id))["state"] == "cancelled"
                return
            tasks.create_task(asyncio.to_thread(plugin._process_queue))
            assert await asyncio.to_thread(paused.wait, 5)
            if failure == "caller_gone":
                call.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await call
                await client.disconnect()
                await client.connect()
                assert (await ledger.lookup(op.operation_id, cancel=True))[
                    "state"
                ] == "running"
            else:
                await call
                assert mutations == ["mutate_once()"]
                # The protocol handler still holds the original reply.
                assert (await ledger.lookup(op.operation_id))["state"] == "succeeded"
            release.set()
        status = await ledger.lookup(op.operation_id)
        assert status["state"] == status["dispatch_state"] == "succeeded"
        assert "payload" not in repr(status)
        assert mutations == ["mutate_once()"]
        assert op.recovery is None
    finally:
        release.set()
        _owner.reset(owner)
        await client.disconnect()
        await asyncio.to_thread(plugin.stop)


def test_dispatch_claim_deadline_and_history(server_mod: Any) -> None:
    """A late GUI tick cannot win even if the protocol thread has not woken."""
    plugin = server_mod.FreecadMCPPlugin()
    record = server_mod.Dispatch(1000)
    record.deadline = time.monotonic() - 1
    assert not record.start()
    assert record.inspect() == "cancelled"
    dispatch = {"instance_id": plugin.instance_id, "key": "b" * 64}
    plugin._dispatches[dispatch["key"]] = record
    with pytest.raises(ValueError, match="Duplicate"):
        plugin._admission_key(dispatch)
    record.finished_at = time.monotonic() - 301
    assert plugin._inspect_dispatch(dispatch, False) == "unknown"
    assert not plugin._dispatches


@pytest.mark.parametrize(
    "result,expected",
    [
        ({"success": False}, "failed"),
        ({"success": True, "result": {"committed": False}}, "failed"),
        ({"success": True, "result": {"success": False}}, "failed"),
        ({"success": True, "result": "private"}, "succeeded"),
    ],
)
def test_review_completion_after_disconnect(
    server_mod: Any, result: dict[str, Any], expected: str
) -> None:
    """Disconnect revokes ticket access but a running worker can still finish."""
    approval = importlib.import_module("freecad_mcp_bridge.approval")
    coordinator = approval.ReviewCoordinator(1)
    broker = approval.LeasedReviewBroker(coordinator, 1)
    ticket = broker.begin(
        "owner", approval.ApprovalPayload("execute_python", b"pass"), 30
    )
    assert coordinator.next_review().decide(approved=True)
    record = server_mod.Dispatch(30000)
    assert broker.commit("owner", ticket, dispatch=record)
    assert not broker.finish(ticket, result)
    assert record.inspect() == "queued"
    assert broker.claim_next()
    broker.cancel_owner("owner")
    assert record.inspect(True) == "running"
    assert not broker.finish(ticket, result)
    assert record.inspect() == expected
    assert not broker._tracked
    assert broker.result("owner", ticket) is None
    assert "private" not in repr(vars(record))
    broker.close()


def test_history_pressure_protects_running_work(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Evict terminal records before active ones and refuse excess work."""
    monkeypatch.setattr(server_mod, "_DISPATCH_LIMIT", 2)
    plugin = server_mod.FreecadMCPPlugin()
    first = server_mod.Dispatch(10000)
    assert first.start()
    second = server_mod.Dispatch(10000)
    plugin._dispatches = {"a" * 64: first, "b" * 64: second}
    dispatch = {"instance_id": plugin.instance_id, "key": "c" * 64}
    with pytest.raises(server_mod.queue.Full):
        plugin._admission_key(dispatch)
    assert second.inspect(True) == "cancelled"
    assert plugin._admission_key(dispatch) == dispatch["key"]
    assert plugin._dispatches == {"a" * 64: first}


def test_output_retention(server_mod: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only opted-in dispatches keep bounded, expiring output outside status."""
    plugin = server_mod.FreecadMCPPlugin()
    dispatch = {"instance_id": plugin.instance_id, "key": "c" * 64}
    assert plugin._allocate_output(dispatch) is None
    dispatch["retain_result"] = True
    monkeypatch.setattr(server_mod, "_OUTPUT_SLOTS", 1)
    monkeypatch.setattr(server_mod, "_RESULT_LIMIT", 10)
    progress = server_mod.Dispatch(1000)
    progress.output = plugin._allocate_output(dispatch)
    plugin._dispatches[dispatch["key"]] = progress
    assert progress.start()
    with pytest.raises(server_mod.queue.Full):
        plugin._allocate_output(dispatch)
    progress.output.append("stderr", "private")
    assert plugin._read_dispatch(dispatch, "stderr", 0, 2)["data"] == "pr"
    assert "private" not in repr(plugin._health_ping())
    for stream, offset, limit in [
        ("other", 0, 1),
        ("stdout", -1, 1),
        ("result", 0, 8193),
    ]:
        with pytest.raises(ValueError):
            plugin._read_dispatch(dispatch, stream, offset, limit)
    progress.finish({"success": True, "result": "x" * 20})
    page = plugin._read_dispatch(dispatch, "result", 0, 20)
    assert page["truncated"] and page["complete"] and len(page["data"]) == 10
    progress.finished_at -= 301
    assert plugin._read_dispatch(dispatch, "stderr", 0, 1) == {}
    assert not plugin._dispatches


def test_output_idle_cleanup(server_mod: Any) -> None:
    """Release expired payloads on the worker tick and remaining ones on stop."""
    plugin = server_mod.FreecadMCPPlugin()
    for key in ("old", "new"):
        progress = server_mod.Dispatch(1000)
        progress.output = server_mod.DispatchOutput()
        assert progress.start()
        progress.finish({"success": True, "result": 1})
        plugin._dispatches[key] = progress
    plugin._dispatches["old"].finished_at -= 301
    plugin._next_prune = 0
    plugin._process_queue()
    assert list(plugin._dispatches) == ["new"]
    plugin._stop_dispatch()
    assert not plugin._dispatches


def test_output_thread_and_eviction(
    server_mod: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A process-wide redirect must not page writes from another worker."""
    plugin = server_mod.FreecadMCPPlugin()
    monkeypatch.setattr(server_mod, "_OUTPUT_SLOTS", 1)
    progress = server_mod.Dispatch(1000)
    progress.output = server_mod.DispatchOutput()
    plugin._dispatches["old"] = progress
    assert progress.start()
    capture = server_mod._BoundedCapture(limit=5)
    capture.output = progress.output
    background = threading.Thread(target=capture.write, args=("foreign",))
    background.start()
    background.join()
    assert capture.truncated
    capture.write("mine")
    progress.finish({"success": False, "error_traceback": "private"})
    capture.write("late")
    assert progress.output.page("stdout", 0, 20)["data"] == "mine"
    assert progress.output.page("result", 0, 20)["data"] == ""
    assert plugin._allocate_output({"retain_result": True}) is not None
    assert progress.output is None
    assert progress.inspect() == "failed"
