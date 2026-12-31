"""FreeCAD Robust MCP Bridge Plugin - Socket Server with Queue-based Thread Safety.

This module provides a socket server that runs inside FreeCAD to handle
MCP bridge requests. It must be executed within FreeCAD's Python environment.

Design inspired by neka-nat/freecad-mcp (MIT License):
- Queue-based GUI communication for thread safety
- XML-RPC compatibility mode (port 9875)
- Screenshot capture with view type detection

Attribution:
    The queue-based thread safety pattern and XML-RPC protocol design were
    inspired by neka-nat/freecad-mcp (https://github.com/neka-nat/freecad-mcp),
    which is licensed under the MIT License. This implementation is a complete
    rewrite with additional features (JSON-RPC 2.0, async socket server).
"""

from __future__ import annotations

import asyncio
import atexit
import base64
import binascii
import contextlib
import errno
import hashlib
import inspect
import io
import ipaddress
import json
import linecache
import math
import os
import queue
import socket
import socketserver
import sys
import threading
import time
import traceback
import uuid
import weakref
import xmlrpc.server
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from .authentication import BridgeAuthenticator

if __package__:
    from .qt_compat import get_host_qt_binding, load_qt_core, load_qt_core_widgets
    from .startup_policy import is_console_invocation
else:
    from qt_compat import (  # type: ignore[import-not-found, no-redef]
        get_host_qt_binding,
        load_qt_core,
        load_qt_core_widgets,
    )
    from startup_policy import is_console_invocation  # type: ignore[import-not-found, no-redef]

# Global registry of active servers for cleanup on Python exit
# Uses weak references to avoid preventing garbage collection
_activeServers: weakref.WeakSet[FreecadMCPPlugin] = weakref.WeakSet()
_atexitRegistered = False


def _get_shiboken_delete() -> Any:
    """Get the shiboken delete function for explicit Qt object destruction.

    Returns:
        The shiboken delete function, or None if not available.
    """
    host_binding = get_host_qt_binding()
    candidates = (
        ("shiboken6",)
        if host_binding == "PySide6"
        else ("shiboken2",)
        if host_binding == "PySide2"
        else ("shiboken6", "shiboken2")
    )
    for module_name in candidates:
        with contextlib.suppress(ImportError):
            shiboken = __import__(module_name)
            return shiboken.delete

    return None


def _cleanup_all_servers() -> None:
    """Clean up all active MCP servers before Python exits.

    This is registered with atexit to ensure QTimer objects are properly
    destroyed BEFORE Python's garbage collector runs during Py_FinalizeEx.

    QTimer objects are only created when ``FreeCAD.GuiUp`` is True (GUI mode).
    In headless mode no Qt timers exist, so this function is effectively a
    no-op—each server's ``_cleanup_for_exit`` will find no timers to destroy.

    This atexit handler **must** run before ``Py_FinalizeEx`` to avoid Qt
    signal-disconnect crashes.  During startup there is a race window where
    timers may not yet exist if the GUI has not finished initialising; the
    cleanup is safe regardless because ``_cleanup_for_exit`` guards every
    timer operation with ``if self._timer`` / ``if self._status_timer``.

    The key insight is that ``deleteLater()`` doesn't work during shutdown
    because:

    1. ``deleteLater()`` schedules deletion for the next event loop iteration
    2. The event loop isn't running during atexit
    3. So Python's GC tries to finalize the PySide wrapper objects
    4. The PySide destructor triggers Qt's ``disconnectNotify`` callback
    5. ``disconnectNotify`` tries to do Python operations → crash

    The fix is to use ``shiboken.delete()`` to explicitly destroy the Qt/C++
    object immediately, which marks the PySide wrapper as invalid so Python's
    GC won't try to destroy it again.

    IMPORTANT: This runs during Python finalization when Qt GUI elements
    (like QMainWindow) may already be destroyed. We must NOT access any
    GUI elements here - only stop timers and threads.
    """
    for server in list(_activeServers):
        # Always call _cleanup_for_exit, even if server._running is False.
        # A server may have timers allocated from a failed startup that
        # still need explicit shiboken.delete() to avoid GC crashes.
        # _cleanup_for_exit is safe to call multiple times.
        # Ignore errors during cleanup - we're shutting down anyway.
        with contextlib.suppress(Exception):
            server._cleanup_for_exit()


# These imports only work inside FreeCAD
try:
    import FreeCAD

    FREECAD_AVAILABLE = True
except ImportError:
    FREECAD_AVAILABLE = False

try:
    import FreeCADGui
except ImportError:
    FreeCADGui = None  # type: ignore[assignment]


def _freecad_gui_up() -> bool:
    """Return True when FreeCAD is present and its GUI is up.

    ``FreeCAD.GuiUp`` does not exist until FreeCAD's application object has
    finished initializing.  The bridge can legitimately be auto-started from a
    workbench ``Init.py``, which runs *before* that point in the console
    (headless) binary, so the attribute has to be read defensively -- reading
    it directly raised ``AttributeError: module 'FreeCAD' has no attribute
    'GuiUp'`` and aborted the headless auto-start.
    """
    return bool(getattr(FreeCAD, "GuiUp", False)) if FREECAD_AVAILABLE else False


def _review_gui_thread_ready() -> bool:
    """Confirm reviewed execution is running on the live Qt GUI thread."""
    if not _freecad_gui_up():
        return False
    try:
        qtcore, qtwidgets = load_qt_core_widgets()
        app = qtwidgets.QApplication.instance()
        return app is not None and qtcore.QThread.currentThread() == app.thread()
    except Exception:
        return False


# Default configuration
DEFAULT_SOCKET_PORT = 9876
DEFAULT_XMLRPC_PORT = 9875
QUEUE_POLL_INTERVAL_MS = 50
STATUS_UPDATE_INTERVAL_MS = 5000  # Refresh the bridge widget every 5 seconds
HEADLESS_POLL_INTERVAL_S = 0.1  # Headless mode poll interval in seconds
DEFAULT_EXECUTION_TIMEOUT_MS = 30000
REVIEW_LEASE_SECONDS = 300
MIN_EXECUTION_TIMEOUT_MS = 1000
MAX_EXECUTION_TIMEOUT_MS = 600000
MAX_BRIDGE_REQUEST_BYTES = 64 * 1024
MAX_PENDING_REQUESTS = 32
MAX_SOCKET_CLIENTS = 32
MAX_XMLRPC_CLIENTS = 16
REQUEST_READ_TIMEOUT_SECONDS = 10
MAX_CAPTURED_OUTPUT_BYTES = 1_000_000
OUTPUT_TRUNCATION_MARKER = "\n[output truncated]\n"
MAX_RESULT_BUDGET = 1_000_000
MAX_RESULT_DEPTH = 64
_XML_TEXT_ESCAPES = {
    **{value: f"\\x{value:02x}" for value in range(32) if value not in (9, 10, 13)},
    0xFFFE: "\\ufffe",
    0xFFFF: "\\uffff",
}


def _validate_result(value: Any) -> None:  # noqa: PLR0912
    """Validate a bounded result that both bridge serializers can represent.

    Raises:
        ValueError: If the value is too large, too deep, or not portable.
    """
    budget = MAX_RESULT_BUDGET
    pending: list[tuple[Any, int]] = [(value, 0)]
    while pending:
        current, depth = pending.pop()
        budget -= 16
        if budget < 0 or depth > MAX_RESULT_DEPTH:
            raise ValueError("result exceeds the size or nesting limit")
        kind = type(current)
        if current is None or kind is bool:
            continue
        if kind is str:
            if len(current) > budget:
                raise ValueError("result exceeds the size limit")
            if any(
                (ord(character) < 32 and character not in "\t\n\r")
                or character in "\ufffe\uffff"
                for character in current
            ):
                raise ValueError("result contains characters invalid in XML")
            try:
                budget -= len(current.encode("utf-8"))
            except UnicodeEncodeError as e:
                raise ValueError("result contains invalid Unicode") from e
            if budget < 0:
                raise ValueError("result exceeds the size limit")
        elif kind is int:
            if not -(2**31) <= current < 2**31:
                raise ValueError("result contains an integer outside XML-RPC range")
        elif kind is float:
            if not math.isfinite(current):
                raise ValueError("result contains a non-finite number")
        elif kind in (list, tuple):
            if len(pending) + len(current) > budget // 16:
                raise ValueError("result exceeds the item limit")
            pending.extend((item, depth + 1) for item in current)
        elif kind is dict:
            if len(pending) + 2 * len(current) > budget // 16:
                raise ValueError("result exceeds the item limit")
            for key, item in current.items():
                if type(key) is not str:
                    raise ValueError("result contains a non-string mapping key")
                pending.append((key, depth + 1))
                pending.append((item, depth + 1))
        else:
            raise ValueError("result contains an unsupported value")


class _BoundedCapture(io.TextIOBase):
    """Capture a bounded amount of UTF-8 output without seekable buffers."""

    def __init__(self, limit: int = MAX_CAPTURED_OUTPUT_BYTES) -> None:
        """Initialize the maximum byte count for one output stream."""
        super().__init__()
        self._limit = limit
        self._size = 0
        self._buffer = io.StringIO()
        self.output: DispatchOutput | None = None
        self.stream = "stdout"
        self._writer = threading.get_ident()
        self.truncated = False

    def writable(self) -> bool:
        """Return whether this output stream accepts writes."""
        return True

    def write(self, text: str) -> int:
        """Capture as much output as fits and report the original write length."""
        if not isinstance(text, str):
            raise TypeError("output must be text")
        # Other threads can exhaust the process-wide synchronous redirect.
        if self.output is not None and threading.get_ident() == self._writer:
            self.output.append(self.stream, text)
        if self.truncated:
            return len(text)
        remaining = max(0, self._limit - self._size)
        sample = text[:remaining]
        data = sample.translate(_XML_TEXT_ESCAPES).encode("utf-8", errors="replace")
        accepted = data[:remaining].decode("utf-8", errors="ignore")
        if accepted:
            self._buffer.write(accepted)
            self._size += len(accepted.encode("utf-8"))
        if len(sample) != len(text) or len(data) > remaining:
            self.truncated = True
        return len(text)

    def getvalue(self) -> str:
        """Return captured output, marking truncation within the byte limit."""
        text = self._buffer.getvalue()
        if not self.truncated:
            return text
        marker = OUTPUT_TRUNCATION_MARKER.encode("utf-8")
        if self._limit <= len(marker):
            return marker[: self._limit].decode("utf-8", errors="ignore")
        content = text.encode("utf-8")[: self._limit - len(marker)]
        return content.decode("utf-8", errors="ignore") + OUTPUT_TRUNCATION_MARKER


def _bounded_text(text: str) -> str:
    """Limit UTF-8 text using the same policy as captured execution output."""
    capture = _BoundedCapture()
    capture.write(text)
    return capture.getvalue()


def _exception_diagnostics(error: BaseException) -> tuple[str, str]:
    """Return bounded diagnostics even when an exception cannot be rendered."""
    try:
        message = _bounded_text(str(error))
    except BaseException:
        message = "Exception message could not be rendered"
    capture = _BoundedCapture()
    try:
        traceback.print_exception(type(error), error, error.__traceback__, file=capture)
        formatted = capture.getvalue()
    except BaseException:
        formatted = "Exception traceback could not be rendered"
    return message, formatted


def _decode_socket_json(data: bytes) -> Any:
    """Decode UTF-8 frames and authenticated bodies using strict JSON numbers."""

    def reject_constant(token: str) -> None:
        raise ValueError(f"Invalid JSON constant: {token}")

    return json.loads(data.decode("utf-8"), parse_constant=reject_constant)


def _loopback_host(host: str) -> str:
    """Resolve the supported local host names without trusting DNS.

    Args:
        host: A loopback IP address or the special name ``localhost``.

    Returns:
        The canonical loopback IP address.

    Raises:
        ValueError: If the host is not a literal loopback address.
    """
    if host == "localhost":
        return "127.0.0.1"
    try:
        address = ipaddress.ip_address(host)
    except ValueError as e:
        raise ValueError("Bridge host must be a loopback IP address") from e
    if not address.is_loopback:
        raise ValueError("Bridge host must be a loopback IP address")
    return str(address)


def _validate_execution_timeout_ms(timeout_ms: Any) -> int:
    """Validate a timeout received through either bridge protocol.

    Args:
        timeout_ms: Candidate timeout value from an XML-RPC or JSON-RPC client.

    Returns:
        The validated timeout in milliseconds.

    Raises:
        ValueError: If the value is not an integer in the supported range.
    """
    if (
        type(timeout_ms) is not int
        or not MIN_EXECUTION_TIMEOUT_MS <= timeout_ms <= MAX_EXECUTION_TIMEOUT_MS
    ):
        msg = (
            "Execution timeout must be an integer between "
            f"{MIN_EXECUTION_TIMEOUT_MS} and {MAX_EXECUTION_TIMEOUT_MS} milliseconds"
        )
        raise ValueError(msg)
    return timeout_ms


def _validate_execution_code(code: Any) -> None:
    """Reject non-text and oversized code before it reaches the work queue.

    Args:
        code: Code submitted by a bridge client.

    Raises:
        ValueError: If the code is not valid UTF-8 text within the size limit.
    """
    if not isinstance(code, str):
        raise ValueError("Code must be a string")
    try:
        code_size = len(code.encode("utf-8"))
    except UnicodeEncodeError as e:
        raise ValueError("Code must be valid UTF-8 text") from e
    if code_size > MAX_BRIDGE_REQUEST_BYTES:
        raise ValueError("Code exceeds the bridge request size limit")


def _get_qt_core() -> Any:
    """Get the QtCore module if GUI mode is available.

    This helper checks if FreeCAD is available with GUI enabled and loads
    QtCore from the PySide binding compatible with FreeCAD's Qt runtime.

    Returns:
        The QtCore module if available in GUI mode, None otherwise.
    """
    if not _freecad_gui_up():
        return None

    with contextlib.suppress(RuntimeError):
        return load_qt_core()
    return None


_DISPATCH_LIMIT = 512
_DISPATCH_RETENTION = 300


_OUTPUT_SLOTS = 16
_STREAM_LIMIT = 65536
_RESULT_LIMIT = 262144


class DispatchOutput:
    """Append-only prefixes for one explicitly retained execution."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._streams = {"stdout": io.StringIO(), "stderr": io.StringIO()}
        self._truncated: set[str] = set()
        self._result = ""
        self._complete = False

    def append(self, stream: str, text: str) -> None:
        """Keep a stable prefix, without inserting a moving truncation marker."""
        with self._lock:
            if self._complete:
                return
            buf = self._streams[stream]
            remaining = _STREAM_LIMIT - buf.tell()
            sample = text[:remaining].translate(_XML_TEXT_ESCAPES)
            accepted = sample.encode("utf-8", errors="replace").decode("utf-8")
            buf.write(accepted[:remaining])
            if len(text) > remaining or len(accepted) > remaining:
                self._truncated.add(stream)

    def finish(self, reply: dict[str, Any]) -> None:
        """Freeze validated user output, never the code, ticket or traceback."""
        with self._lock:
            if reply.get("success") is True:
                try:
                    text = json.dumps(
                        reply.get("result"), separators=(",", ":"), allow_nan=False
                    )
                    self._result = text[:_RESULT_LIMIT]
                    if len(text) > _RESULT_LIMIT:
                        self._truncated.add("result")
                except (ValueError, TypeError, RecursionError):
                    self._truncated.add("result")
            self._complete = True

    def page(self, stream: str, offset: int, limit: int) -> dict[str, Any]:
        """Read a consistent snapshot without consuming another reader's data."""
        with self._lock:
            text = (
                self._result if stream == "result" else self._streams[stream].getvalue()
            )
            return {
                "data": text[offset : offset + limit],
                "retained_chars": len(text),
                "truncated": stream in self._truncated,
                "complete": self._complete,
            }


class Dispatch:
    """Outcome evidence and optional bounded user output for a tracked dispatch."""

    def __init__(self, queue_ms: int) -> None:
        self.output: DispatchOutput | None = None
        self.deadline = time.monotonic() + queue_ms / 1000
        self.started = threading.Event()
        self.completed = threading.Event()
        self.started_at: float | None = None
        self.finished_at: float | None = None
        self._state = "queued"
        self._lock = threading.Lock()

    def _end(self, state: str) -> None:
        self._state = state
        self.finished_at = time.monotonic()
        self.started.set()
        self.completed.set()

    def start(self) -> bool:
        """Race the worker claim against cancellation and the queue deadline."""
        with self._lock:
            if self._state != "queued":
                return False
            now = time.monotonic()
            if now >= self.deadline:
                self._end("cancelled")
                return False
            self.started_at = now
            self._state = "running"
            self.started.set()
            return True

    def finish(self, result: dict[str, Any]) -> None:
        """Finalize optional pages and record model-level rejections."""
        with self._lock:
            if self._state == "queued":
                self._end("cancelled")
            elif self._state == "running":
                if self.output is not None:
                    self.output.finish(result)
                value = result.get("result")
                rejected = isinstance(value, dict) and (
                    value.get("committed") is False or value.get("success") is False
                )
                self._end(
                    "succeeded"
                    if result.get("success") is True and not rejected
                    else "failed"
                )

    def inspect(self, cancel: bool = False) -> str:
        """Never interrupt a claimed dispatch or infer failure from a lost reply."""
        with self._lock:
            if self._state == "queued" and (
                cancel or time.monotonic() >= self.deadline
            ):
                self._end("cancelled")
            return self._state


class ExecutionRequest:
    """Represents a code execution request."""

    def __init__(
        self,
        code: str,
        timeout_ms: int = DEFAULT_EXECUTION_TIMEOUT_MS,
        request_id: str | None = None,
    ) -> None:
        """Initialize execution request.

        Args:
            code: Python code to execute.
            timeout_ms: Execution timeout in milliseconds.
            request_id: Optional request ID for tracking.
        """
        self.code = code
        self.timeout_ms = timeout_ms
        self.request_id = request_id
        self.result: dict[str, Any] | None = None
        self.progress = Dispatch(timeout_ms)

    @property
    def completed(self) -> threading.Event:
        """Wake the caller on completion or cancellation."""
        return self.progress.completed

    def start(self) -> bool:
        """Claim work before its queue deadline."""
        return self.progress.start()

    def finish(self, result: dict[str, Any]) -> None:
        """Publish the response before waking the caller."""
        self.result = result
        self.progress.finish(result)

    def mark_timed_out(self) -> str:
        """Cancel queued work, preserving any concurrent completion."""
        state = self.progress.inspect(cancel=True)
        return "completed" if state in ("succeeded", "failed") else state


class FreecadMCPPlugin:
    """Plugin that runs inside FreeCAD to handle MCP bridge requests.

    This class creates servers that accept connections from the MCP server
    and executes commands in FreeCAD's context using a thread-safe queue
    system for GUI operations.

    Attributes:
        socket_host: Hostname for socket server.
        socket_port: Port for JSON-RPC socket server.
        xmlrpc_port: Port for XML-RPC server.
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = DEFAULT_SOCKET_PORT,
        xmlrpc_port: int = DEFAULT_XMLRPC_PORT,
        enable_xmlrpc: bool = True,
        authenticator: BridgeAuthenticator | None = None,
    ) -> None:
        """Initialize the plugin.

        Args:
            host: Hostname to bind to.
            port: Port for JSON-RPC socket server.
            xmlrpc_port: Port for XML-RPC server.
            enable_xmlrpc: Whether to enable XML-RPC server.
            authenticator: Request verifier supplied by the trusted key provider.
        """
        # Generate unique instance ID for this server
        self._instance_id = str(uuid.uuid4())

        self._host = _loopback_host(host)
        self._port = port
        self._xmlrpc_port = xmlrpc_port
        self._enable_xmlrpc = enable_xmlrpc
        self._authenticator = authenticator

        # Server instances
        self._socket_server: asyncio.Server | None = None
        self._xmlrpc_server: xmlrpc.server.SimpleXMLRPCServer | None = None
        self._socket_loop: asyncio.AbstractEventLoop | None = None

        # Threading
        self._socket_thread: threading.Thread | None = None
        self._xmlrpc_thread: threading.Thread | None = None
        self._running = False
        self._listener_lock = threading.Lock()
        self._dispatches: dict[str, Dispatch] = {}
        self._next_prune = time.monotonic() + 5
        self._listener_ready = {
            name: threading.Event() for name in ("socket", "xmlrpc")
        }
        self._listener_states = {"socket": "stopped", "xmlrpc": "stopped"}
        self._listener_errors: dict[str, str] = {}
        self._startup_complete = False

        # Queue-based execution for thread safety (learned from neka-nat)
        self._request_queue: queue.Queue[ExecutionRequest] = queue.Queue(
            maxsize=MAX_PENDING_REQUESTS
        )
        # Review routing stays disabled until a trusted GUI coordinator is installed.
        self._review_broker: Any | None = None
        self._review_controller: Any | None = None
        self._review_close_relay: Any | None = None
        self._document_reservations: Any | None = None
        self._socket_client_count = 0
        self._timer = None
        self._queue_thread: threading.Thread | None = None
        self._headless = False
        self._version = "unknown"
        self._gui_available = False
        self._last_gui_tick: float | None = None
        self._work_started: float | None = None

        # Status bar tracking
        self._status_timer = None
        self._standalone_warning: Any | None = None
        self._request_count = 0
        self._last_request_time: float | None = None

        # Register this server for cleanup on Python exit
        # This prevents crashes when Python's GC tries to clean up QTimer
        # objects during Py_FinalizeEx
        global _atexitRegistered
        _activeServers.add(self)
        if not _atexitRegistered:
            atexit.register(_cleanup_all_servers)
            _atexitRegistered = True

    # =========================================================================
    # Public API (for external access without using private attributes)
    # =========================================================================

    @property
    def is_running(self) -> bool:
        """Check if the MCP bridge server is currently running.

        Returns:
            True if the server is running, False otherwise.
        """
        return self._running

    @property
    def instance_id(self) -> str:
        """Get the unique instance ID for this server.

        Returns:
            UUID string identifying this server instance.
        """
        return self._instance_id

    @property
    def socket_port(self) -> int:
        """Get the JSON-RPC socket server port.

        Returns:
            Port number for the socket server.
        """
        return self._port

    @property
    def xmlrpc_port(self) -> int:
        """Get the XML-RPC server port.

        Returns:
            Port number for the XML-RPC server.
        """
        return self._xmlrpc_port

    @property
    def request_count(self) -> int:
        """Get the total number of requests processed.

        Returns:
            Number of requests processed since server start.
        """
        return self._request_count

    def get_status(self) -> dict[str, Any]:
        """Get the current status of the MCP bridge server.

        Returns:
            Dictionary containing:
                - running: Whether the server is running
                - instance_id: Unique server instance ID
                - socket_port: JSON-RPC socket port
                - xmlrpc_port: XML-RPC port
                - xmlrpc_enabled: Whether XML-RPC is enabled
                - request_count: Total requests processed
                - last_request_time: Timestamp of last request (or None)
                - headless: Whether running in headless mode
        """
        with self._listener_lock:
            listeners = dict(self._listener_states)
            errors = dict(self._listener_errors)
        return {
            "running": self._running,
            "instance_id": self._instance_id,
            "socket_port": self._port,
            "xmlrpc_port": self._xmlrpc_port,
            "xmlrpc_enabled": self._enable_xmlrpc,
            "request_count": self._request_count,
            "last_request_time": self._last_request_time,
            "headless": self._headless,
            "listeners": listeners,
            "listener_errors": errors,
        }

    def _listener_update(self, name: str, state: str, error: str = "") -> None:
        """Record a listener state and notify the startup coordinator."""
        with self._listener_lock:
            self._listener_states[name] = state
            if error:
                self._listener_errors[name] = error
            elif state == "running":
                self._listener_errors.pop(name, None)
            self._listener_ready[name].set()
            report = bool(error and self._startup_complete)
        if report and FREECAD_AVAILABLE:
            FreeCAD.Console.PrintError(f"MCP Bridge: {error}\n")

    def _listener_failure(self, name: str, port: int, error: BaseException) -> str:
        """Describe a listener error with steps that do not change security."""
        transport = "JSON-RPC" if name == "socket" else "XML-RPC"
        if isinstance(error, OSError) and error.errno == errno.EADDRINUSE:
            reason = f"port {port} is already in use"
        elif isinstance(error, OSError) and (
            error.errno == errno.EACCES or getattr(error, "winerror", None) == 10013
        ):
            reason = f"port {port} was denied; it may be in use or blocked by system permissions"
        else:
            reason = f"could not listen on port {port}: {error}"
        setting = "FREECAD_SOCKET_PORT" if name == "socket" else "FREECAD_XMLRPC_PORT"
        return (
            f"{transport} {reason}. If the port is in use, stop the other "
            "application or choose a different port in Robust MCP Bridge "
            f"preferences (or set {setting} for standalone startup). Restart "
            "the bridge and update the MCP client configuration."
        )

    def _await_listeners(self) -> dict[str, Any]:
        """Wait for listener outcomes and reject a wholly unavailable bridge."""
        deadline = time.monotonic() + 3.0
        expected = ["socket"] + (["xmlrpc"] if self._enable_xmlrpc else [])
        timed_out = [
            name
            for name in expected
            if not self._listener_ready[name].wait(
                max(0.0, deadline - time.monotonic())
            )
        ]
        if timed_out:
            pending = [
                f"{'JSON-RPC' if name == 'socket' else 'XML-RPC'} "
                f"(port {self._port if name == 'socket' else self._xmlrpc_port})"
                for name in timed_out
            ]
            self.stop()
            raise RuntimeError(
                "MCP Bridge listener startup timed out: "
                + ", ".join(pending)
                + ". Check the FreeCAD Report view, free the configured ports or "
                "change them in bridge preferences, then restart the bridge and "
                "update the MCP client configuration."
            )
        status = self.get_status()
        errors = status["listener_errors"]
        if not any(status["listeners"][name] == "running" for name in expected):
            self.stop()
            raise RuntimeError(
                "MCP Bridge could not start: " + " ".join(errors.values())
            )
        with self._listener_lock:
            self._startup_complete = True
        if errors and FREECAD_AVAILABLE:
            for error in errors.values():
                FreeCAD.Console.PrintError(f"MCP Bridge: {error}\n")
        return status

    def _report_started(self, status: dict[str, Any]) -> None:
        """Report only the transports that successfully started."""
        if not FREECAD_AVAILABLE:
            return
        FreeCAD.Console.PrintMessage(
            f"MCP Bridge started (Instance ID: {self._instance_id}):\n"
        )
        if status["listeners"]["socket"] == "running":
            FreeCAD.Console.PrintMessage(f"  - JSON-RPC: {self._host}:{self._port}\n")
        if status["listeners"]["xmlrpc"] == "running":
            FreeCAD.Console.PrintMessage(
                f"  - XML-RPC: {self._host}:{self._xmlrpc_port}\n"
            )

    def _launch_listeners(self) -> None:
        """Start workers and clean up if a thread cannot be launched."""
        name, port = "socket", self._port
        try:
            self._socket_thread = threading.Thread(
                target=self._run_socket_server, daemon=True, name="MCP-Socket"
            )
            self._socket_thread.start()
            if self._enable_xmlrpc:
                name, port = "xmlrpc", self._xmlrpc_port
                self._xmlrpc_thread = threading.Thread(
                    target=self._run_xmlrpc_server, daemon=True, name="MCP-XMLRPC"
                )
                self._xmlrpc_thread.start()
        except Exception as exc:
            self.stop()
            raise RuntimeError(self._listener_failure(name, port, exc)) from exc

    def _report_test_instance_id(self) -> None:
        """Emit the test marker without treating GUI output as an error."""
        if not os.environ.get("FREECAD_MCP_TESTING"):
            return
        marker = f"FREECAD_MCP_BRIDGE_INSTANCE_ID={self._instance_id}"
        if FREECAD_AVAILABLE and getattr(FreeCAD, "GuiUp", False):
            FreeCAD.Console.PrintMessage(f"{marker}\n")
        else:
            print(marker, file=sys.stderr, flush=True)

    def _reset_health(self) -> None:
        """Start a fresh generation and read host metadata on the startup thread."""
        self._instance_id = str(uuid.uuid4())
        self._dispatches.clear()
        self._last_gui_tick = self._work_started = None
        self._headless = False
        self._gui_available = _freecad_gui_up()
        self._version = "unknown"
        if FREECAD_AVAILABLE and hasattr(FreeCAD, "Version"):
            version = ".".join(map(str, FreeCAD.Version()[:3]))
            if (
                version
                and len(version) <= 64
                and all(x.isdecimal() for x in version.split("."))
            ):
                self._version = version

    def start(self) -> None:
        """Start all servers.

        Raises:
            RuntimeError: If GUI mode is active but no supported Qt binding can
                provide the main-thread queue timer, or if no authentication
                provider is configured.
        """
        if self._running:
            return
        if any(
            thread and thread.is_alive()
            for thread in (self._socket_thread, self._xmlrpc_thread, self._queue_thread)
        ):
            raise RuntimeError(
                "Previous MCP Bridge listeners are still stopping. Wait a moment "
                "and try again; restart FreeCAD if they do not stop."
            )

        with self._listener_lock:
            self._listener_errors.clear()
            self._startup_complete = False
            self._listener_states = {
                "socket": "starting",
                "xmlrpc": "starting" if self._enable_xmlrpc else "disabled",
            }
            for event in self._listener_ready.values():
                event.clear()

        if self._authenticator is None:
            if __package__:
                from .authentication import authenticator_from_environment
            else:
                from authentication import authenticator_from_environment  # type: ignore[import-not-found,no-redef]

            self._authenticator = authenticator_from_environment()

        self._reset_health()
        self._running = True

        self._report_test_instance_id()

        # Start queue processing before opening either listener. If GUI queue
        # setup fails, leave the plugin stopped and refuse incoming requests.
        try:
            self._start_queue_processor()
        except Exception:
            self.stop()
            raise
        if self._timer is not None and _review_gui_thread_ready():
            try:
                self._enable_experimental_review()
            except Exception:
                self._shutdown_review()
                if FREECAD_AVAILABLE:
                    FreeCAD.Console.PrintWarning(
                        "MCP Bridge: local code review is unavailable; "
                        "reviewed execution is disabled.\n"
                    )

        # Finish GUI setup before exposing either listener. If setup fails,
        # stop the queue processor and discard any partially created timers.
        try:
            self._start_status_updates()
        except Exception:
            self.stop()
            raise

        self._launch_listeners()
        status = self._await_listeners()

        self._report_started(status)

    def stop(self) -> None:
        """Stop all servers.

        This method properly cleans up QTimer objects by stopping them,
        disconnecting their signals, and scheduling them for deletion with
        deleteLater(). This prevents crashes during Python finalization when
        Qt tries to disconnect signals from partially-destroyed Python objects.
        """
        self._stop_dispatch()

        self._shutdown_review()

        # Stop status bar updates
        self._stop_status_updates()

        # Stop queue processor timer (GUI mode)
        # Must disconnect signal before deleteLater to avoid crash during cleanup
        if self._timer:
            with contextlib.suppress(Exception):
                self._timer.stop()
                self._timer.timeout.disconnect()
                self._timer.deleteLater()
            self._timer = None

        # Stop XML-RPC server by closing its socket directly
        # This will cause handle_request() to raise an exception and exit
        # Keep server reference until thread exits to avoid race condition
        if self._xmlrpc_server:
            with contextlib.suppress(Exception):
                self._xmlrpc_server.socket.close()

        # Stop socket server - close the server and stop the event loop
        if self._socket_loop and not self._socket_loop.is_closed():
            with contextlib.suppress(RuntimeError):
                if self._socket_server:
                    self._socket_loop.call_soon_threadsafe(self._socket_server.close)
                self._socket_loop.call_soon_threadsafe(self._socket_loop.stop)

        # Wait briefly for threads - they're daemon threads so they'll
        # be killed when the main thread exits anyway
        if self._queue_thread and self._queue_thread.is_alive():
            self._queue_thread.join(timeout=0.5)
        if self._queue_thread and not self._queue_thread.is_alive():
            self._queue_thread = None

        if self._socket_thread and self._socket_thread.is_alive():
            self._socket_thread.join(timeout=2.0)
        if self._socket_thread and not self._socket_thread.is_alive():
            self._socket_thread = None

        # Wait for XML-RPC thread to exit before clearing server reference
        if self._xmlrpc_thread and self._xmlrpc_thread.is_alive():
            self._xmlrpc_thread.join(timeout=2.0)
        if self._xmlrpc_thread and not self._xmlrpc_thread.is_alive():
            self._xmlrpc_thread = None
            self._xmlrpc_server = None

        if FREECAD_AVAILABLE:
            FreeCAD.Console.PrintMessage("MCP Bridge stopped\n")

    def _stop_dispatch(self) -> None:
        """Refuse late submissions and wake queued handlers before restart."""
        with self._listener_lock:
            self._running = False
            self._dispatches.clear()
            while True:
                try:
                    request = self._request_queue.get_nowait()
                except queue.Empty:
                    break
                request.finish(self._stopped_result())

    @staticmethod
    def _stopped_result() -> dict[str, Any]:
        """Report cancellation only for work that has not started."""
        return {
            "success": False,
            "error_type": "BridgeStopped",
            "error_message": "Bridge stopped before execution",
            "execution_time_ms": 0,
        }

    def _shutdown_review(self) -> None:
        """Deny pending reviews and dispose of their dialog on the Qt thread."""
        if self._document_reservations is not None:
            self._document_reservations.clear()
            self._document_reservations = None
        if self._review_broker is not None:
            self._review_broker.close()
            self._review_broker = None
        if self._review_controller is not None:
            if _review_gui_thread_ready():
                self._review_controller.close()
                self._review_controller = None
                self._review_close_relay = None
            elif self._review_close_relay is not None:
                self._review_close_relay.requested.emit()

    def _cleanup_for_exit(self) -> None:
        """Clean up server resources during Python exit (atexit handler).

        This is a minimal cleanup that ONLY stops timers and threads without
        accessing any GUI elements.  During Python finalization, Qt GUI objects
        like ``QMainWindow`` may already be destroyed, so accessing them would
        crash.

        QTimer objects (``self._timer`` and ``self._status_timer``) are only
        created when ``FreeCAD.GuiUp`` is True (GUI mode).  In headless mode
        these attributes remain ``None``, making this method a safe no-op for
        timer-related cleanup.  During startup there is a race window where
        timers may not yet be allocated if the GUI has not finished
        initialising; the guards (``if self._timer``) handle that gracefully.

        CRITICAL: We must use ``shiboken.delete()`` to explicitly destroy
        QTimer objects, NOT ``deleteLater()``.  ``deleteLater()`` schedules
        deletion for the next event loop iteration, but the event loop isn't
        running during atexit.  This causes Python's GC to try to finalize
        the PySide wrapper, which triggers Qt's ``disconnectNotify`` callback
        into partially-finalized Python, causing a crash.

        This atexit handler **must** run before ``Py_FinalizeEx``.  It is
        called unconditionally by ``_cleanup_all_servers``—even when
        ``_running`` is False—to handle timers left over from failed startups.
        It is safe to call multiple times.

        This method is called by the atexit handler.  For normal shutdown, use
        ``stop()`` instead which also resets the bridge widget.
        """
        self._running = False
        if self._review_broker is not None:
            self._review_broker.close()

        # Get shiboken delete function for explicit Qt object destruction
        shiboken_delete = _get_shiboken_delete()

        relay = self._review_close_relay
        self._review_close_relay = None
        if relay is not None and shiboken_delete is not None:
            with contextlib.suppress(Exception):
                shiboken_delete(relay)

        # Stop queue processor timer - use shiboken.delete() for immediate destruction
        if self._timer:
            timer = self._timer
            self._timer = None  # Clear reference first
            with contextlib.suppress(Exception):
                timer.stop()
            with contextlib.suppress(Exception):
                timer.timeout.disconnect()
            # Explicitly delete the C++ object to prevent GC crash
            if shiboken_delete is not None:
                with contextlib.suppress(Exception):
                    shiboken_delete(timer)

        # Stop status timer - use shiboken.delete() for immediate destruction
        if self._status_timer:
            timer = self._status_timer
            self._status_timer = None  # Clear reference first
            with contextlib.suppress(Exception):
                timer.stop()
            with contextlib.suppress(Exception):
                timer.timeout.disconnect()
            # Explicitly delete the C++ object to prevent GC crash
            if shiboken_delete is not None:
                with contextlib.suppress(Exception):
                    shiboken_delete(timer)

        # Stop XML-RPC server
        if self._xmlrpc_server:
            with contextlib.suppress(Exception):
                self._xmlrpc_server.socket.close()

        # Stop socket server
        if self._socket_loop and self._socket_server:
            with contextlib.suppress(Exception):
                self._socket_loop.call_soon_threadsafe(self._socket_server.close)
                self._socket_loop.call_soon_threadsafe(self._socket_loop.stop)

        # Don't wait for threads during exit - they're daemon threads
        # and will be killed anyway. Waiting can cause hangs.
        self._queue_thread = None
        self._socket_thread = None
        self._xmlrpc_thread = None
        self._xmlrpc_server = None

    def run_forever(self) -> None:
        """Run the server indefinitely.

        This method blocks until interrupted (Ctrl+C) or stop() is called.
        Works in both GUI and headless modes:
        - GUI mode: Uses Qt event loop to allow timers to fire
        - Headless mode: Uses short sleep intervals for responsive shutdown
        """
        self.start()
        if FREECAD_AVAILABLE:
            FreeCAD.Console.PrintMessage("Server running. Press Ctrl+C to stop.\n")

        # Check if we're in GUI mode and have Qt available
        QtCore = _get_qt_core()

        try:
            if QtCore is not None:
                # GUI mode: use Qt's processEvents to keep the event loop running
                # This allows QTimers to fire for queue processing
                app = QtCore.QCoreApplication.instance()
                if app is not None:
                    while self._running:
                        # Process Qt events (including our QTimer callbacks)
                        app.processEvents()
                        # Small sleep to prevent busy-waiting
                        time.sleep(0.01)
                else:
                    # No QApplication - fall back to headless behavior
                    self._run_forever_headless()
            else:
                # Headless mode
                self._run_forever_headless()
        except KeyboardInterrupt:
            pass  # Normal exit via Ctrl+C
        finally:
            if FREECAD_AVAILABLE:
                FreeCAD.Console.PrintMessage("\nShutting down...\n")
            self.stop()

    def _run_forever_headless(self) -> None:
        """Run forever in headless mode using short sleep intervals.

        Uses a short sleep interval to allow responsive shutdown when
        stop() sets _running to False.
        """
        while self._running:
            # Use short sleep to allow responsive shutdown
            # This is more portable than signal.pause() and responds
            # quickly when stop() sets _running = False
            time.sleep(HEADLESS_POLL_INTERVAL_S)

    # =========================================================================
    # Status Bar Updates (GUI mode only)
    # =========================================================================

    def _start_status_updates(self) -> None:
        """Start periodic status bar updates in GUI mode.

        Creates a ``QTimer`` that fires every ``STATUS_UPDATE_INTERVAL_MS``
        to refresh only the bridge warning widget.  Only runs when
        ``FreeCAD.GuiUp`` is True; returns immediately in headless mode.

        The timer created here is destroyed during shutdown by
        ``_cleanup_for_exit`` (via ``shiboken.delete()``) or by
        ``_stop_status_updates`` (via ``deleteLater()``).
        """
        if not _freecad_gui_up():
            return

        QtCore = _get_qt_core()
        if QtCore is None:
            return

        # Create timer for status updates
        timer = QtCore.QTimer()
        timer.timeout.connect(self._update_status_widget)
        timer.start(STATUS_UPDATE_INTERVAL_MS)
        self._status_timer = timer

        # Show initial status
        self._update_status_widget()

    def _stop_status_updates(self) -> None:
        """Stop updates and remove or reset only the bridge indicator.

        Properly disconnects signals and schedules timer for deletion to
        prevent crashes during Python finalization.
        """
        if self._status_timer:
            with contextlib.suppress(Exception):
                self._status_timer.stop()
                self._status_timer.timeout.disconnect()
                self._status_timer.deleteLater()
            self._status_timer = None

        if _freecad_gui_up():
            self._remove_standalone_warning()
            try:
                status_module: Any = None
                if __package__ and "." in __package__:
                    from ..Qt import status_widget as loaded_status_module

                    status_module = loaded_status_module
                else:
                    status_module = sys.modules.get(
                        "freecad.RobustMCPBridge.Qt.status_widget"
                    )
                if status_module is not None:
                    status_module.update_status_stopped()
            except Exception:
                pass

    def _update_status_widget(self) -> None:
        """Display listener-specific state on the main-thread status widget."""
        if not _freecad_gui_up():
            return

        # The bridge itself accepts Python from any paired client. Show this
        # warning regardless of the optional general status-bar preference.
        try:
            status_module: Any = None
            if __package__ and "." in __package__:
                from ..Qt import status_widget as loaded_status_module

                status_module = loaded_status_module
            else:
                status_module = sys.modules.get(
                    "freecad.RobustMCPBridge.Qt.status_widget"
                )
            if status_module is not None:
                self._remove_standalone_warning()
                listener_status = self.get_status()
                errors = listener_status["listener_errors"]
                controller = self._review_controller
                policy = controller._policy if controller is not None else None
                bypassed = policy is not None and not policy.requires_review(
                    "execute_python"
                )
                status_module.update_status_running(
                    self._xmlrpc_port,
                    self._port,
                    self._request_count,
                    xmlrpc_running=listener_status["listeners"]["xmlrpc"] == "running",
                    socket_running=listener_status["listeners"]["socket"] == "running",
                    errors="\n".join(errors.values()),
                    review_bypassed=bypassed,
                    macro_review_bypassed=policy is not None
                    and not policy.requires_review("run_macro"),
                    file_review_bypassed=policy is not None
                    and not policy.requires_review("file_operation"),
                )
            else:
                self._show_standalone_warning()
        except Exception:
            pass

    def _show_standalone_warning(self) -> None:
        """Show a non-modal permanent warning when no workbench widget is loaded."""
        controller = self._review_controller
        policy = controller._policy if controller is not None else None
        bypassed = policy is not None and not policy.requires_review("execute_python")
        macro_bypassed = policy is not None and not policy.requires_review("run_macro")
        bypasses = []
        if bypassed:
            bypasses.append("Python")
        if macro_bypassed:
            bypasses.append("macro")
        if policy is not None and not policy.requires_review("file_operation"):
            bypasses.append("file")
        message = (
            f"MCP: {' and '.join(bypasses)} review bypassed; client has full permissions"
            if bypasses
            else "MCP: Client Python has full user permissions"
        )
        status = self.get_status()
        listeners = status["listeners"]
        errors = status["listener_errors"]
        if errors:
            message += " (listener error)"
        tooltip = "\n".join(
            [
                "Authorized clients can run Python with your full permissions, "
                "including access to your files and network.",
                f"Socket ({self._port}): {listeners['socket']}",
                f"XML-RPC ({self._xmlrpc_port}): {listeners['xmlrpc']}",
                *errors.values(),
            ]
        )
        if self._standalone_warning is not None:
            self._standalone_warning.setText(message)
            self._standalone_warning.setToolTip(tooltip)
            return
        main_window = FreeCADGui.getMainWindow()
        status_bar = main_window.statusBar() if main_window else None
        if status_bar is None:
            return
        _, QtWidgets = load_qt_core_widgets()
        label = QtWidgets.QLabel(message)
        label.setObjectName("mcp_bridge_standalone_warning")
        label.setToolTip(tooltip)
        label.setStyleSheet(
            "QLabel { background-color: #9a5700; color: white; "
            "padding: 2px 6px; border-radius: 3px; font-size: 11px; }"
        )
        status_bar.addPermanentWidget(label)
        self._standalone_warning = label

    def _remove_standalone_warning(self) -> None:
        """Remove the standalone label when stopping or switching to the workbench."""
        label = self._standalone_warning
        self._standalone_warning = None
        if label is not None:
            with contextlib.suppress(RuntimeError):
                label.setParent(None)
                label.deleteLater()

    def _record_request(self) -> None:
        """Record that a request was processed (for status tracking)."""
        self._request_count += 1
        self._last_request_time = time.time()

    # =========================================================================
    # Queue-based Thread Safety (from neka-nat)
    # =========================================================================

    def _start_queue_processor(self) -> None:
        """Start the queue processor on the main GUI thread or as background thread.

        In GUI mode (``FreeCAD.GuiUp`` is True) this creates a ``QTimer``
        that fires every ``QUEUE_POLL_INTERVAL_MS`` to process the request
        queue on the main thread—required because Qt widgets must only be
        touched from the thread that owns them.

        In confirmed headless mode a daemon background thread polls the queue.
        A missing or false ``GuiUp`` alone does not establish headless mode.
        No QTimer is created, so no timer
        cleanup is needed at shutdown. If GUI mode is active but neither Qt
        binding is usable, startup fails rather than processing GUI-sensitive
        work from a background thread.

        Note: The timer created here is destroyed during shutdown by
        ``_cleanup_for_exit`` (via ``shiboken.delete()``) or by ``stop()``
        (via ``deleteLater()``).
        """
        # A ready GUI must always use its owning Qt thread.
        gui_available = _freecad_gui_up()

        if gui_available:
            # GUI mode: use Qt timer for thread-safe GUI operations
            QtCore = _get_qt_core()
            if QtCore is None:
                message = (
                    "MCP Bridge cannot start in GUI mode because a PySide binding "
                    "matching FreeCAD's Qt version could not provide QtCore. Refusing "
                    "unsafe background queue processing."
                )
                FreeCAD.Console.PrintError(f"{message}\n")
                raise RuntimeError(message)

            timer = QtCore.QTimer()
            timer.timeout.connect(self._process_queue)
            timer.start(QUEUE_POLL_INTERVAL_MS)
            self._timer = timer
            return

        # A false or missing GuiUp alone is ambiguous during GUI startup.
        # Only a console executable or a positively identified non-GUI Qt
        # application permits background execution.
        confirmed_headless = False
        try:
            qtcore, qtwidgets = load_qt_core_widgets()
            app = qtcore.QCoreApplication.instance()
            if app is not None:
                confirmed_headless = not isinstance(app, qtwidgets.QApplication)
            else:
                confirmed_headless = is_console_invocation(sys.executable, sys.argv[1:])
        except RuntimeError:
            confirmed_headless = is_console_invocation(sys.executable, sys.argv[1:])
        if not confirmed_headless:
            raise RuntimeError(
                "Cannot confirm headless FreeCAD; refusing unsafe background "
                "queue processing."
            )
        self._headless = True
        self._queue_thread = threading.Thread(
            target=self._run_queue_processor_loop,
            daemon=True,
            name="MCP-QueueProcessor",
        )
        self._queue_thread.start()
        if FREECAD_AVAILABLE:
            FreeCAD.Console.PrintMessage(
                "Running in headless mode (queue processor thread started)\n"
            )

    def _capture_review_document(
        self,
        name: str | None,
        require_saved_path: bool = False,
        capture: str | None = None,
    ) -> dict[str, str] | None:
        """Select and reserve a document on the FreeCAD GUI thread."""
        reservations = self._document_reservations
        if not _review_gui_thread_ready() or reservations is None:
            raise RuntimeError("Document review is unavailable")
        if name is not None and (type(name) is not str or not name):
            raise ValueError("Invalid document name")
        document = FreeCAD.ActiveDocument if name is None else FreeCAD.getDocument(name)
        if document is None:
            return None
        if require_saved_path and not document.FileName:
            return {"name": document.Name, "path": "", "token": ""}  # nosec B105
        return {
            "name": document.Name,
            "path": document.FileName or "",
            "token": reservations.reserve(document.Name, document, capture),
        }

    def _release_review_document(self, token: str) -> None:
        """Discard a capture that the client did not hand off to review."""
        reservations = self._document_reservations
        if reservations is not None and type(token) is str:
            reservations.discard_capture(token)

    def _release_session_reservations(self, owners: set[str]) -> None:
        """Discard unclaimed captures when their socket session closes."""
        reservations = self._document_reservations
        if reservations is not None:
            for owner in owners:
                reservations.forget_owner(owner)

    @staticmethod
    def _capture_macro_review_roots() -> list[str]:
        """Read FreeCAD's current macro directories on the GUI thread."""
        if not _review_gui_thread_ready():
            raise RuntimeError("Macro review is unavailable")
        return [
            FreeCAD.getUserMacroDir(True),
            str(Path(FreeCAD.getResourceDir()) / "Macro"),
        ]

    async def _current_macro_review_roots(self) -> tuple[str, ...]:
        """Capture one immutable set of roots for the current review."""
        result = await asyncio.to_thread(
            self._execute_via_queue, "_result_ = _robust_mcp_macro_review_roots()"
        )
        roots = result.get("result")
        if not result.get("success") or not isinstance(roots, list) or len(roots) != 2:
            raise ValueError("Macro directories unavailable")
        if any(type(root) is not str or not root for root in roots):
            raise ValueError("Invalid macro directories")
        return tuple(roots)

    def _run_queue_processor_loop(self) -> None:
        """Run queue processor in a loop for headless mode."""
        while self._running:
            self._process_queue()
            time.sleep(QUEUE_POLL_INTERVAL_MS / 1000.0)

    def _enable_experimental_review(self) -> None:
        """Install local review on the running GUI queue's owning thread.

        This does not guard legacy raw execution. Non-GUI and non-running
        instances must fail closed for reviewed execution.
        """
        if not self._running or self._timer is None or not _review_gui_thread_ready():
            raise RuntimeError("Experimental review requires a running GUI queue")
        if self._review_broker is not None:
            raise RuntimeError("Experimental review is already enabled")
        if self._review_controller is not None:
            if not self._review_controller._closed:
                self._review_controller.close()
            self._review_controller = None
            self._review_close_relay = None
        if __package__:
            from .approval import LeasedReviewBroker, ReviewCoordinator
            from .document_reservations import DocumentReservations
            from .macro_approvals import freecad_approval_store
            from .review_dialog import ReviewDialogController, create_close_relay
            from .review_policy import ReviewPolicy
        else:
            from approval import LeasedReviewBroker, ReviewCoordinator  # type: ignore[import-not-found,no-redef]
            from document_reservations import DocumentReservations  # type: ignore[import-not-found,no-redef]
            from macro_approvals import freecad_approval_store  # type: ignore[import-not-found,no-redef]
            from review_dialog import (  # type: ignore[import-not-found,no-redef]
                ReviewDialogController,
                create_close_relay,
            )
            from review_policy import ReviewPolicy  # type: ignore[import-not-found,no-redef]
        coordinator = ReviewCoordinator(MAX_PENDING_REQUESTS)
        policy = ReviewPolicy()
        try:
            params = FreeCAD.ParamGet(
                "User parameter:BaseApp/Preferences/Mod/RobustMCPBridge"
            )
            if params.GetBool("ReviewPython", True) is False:
                policy.configure("execute_python", require_review=False)
            if params.GetBool("ReviewFiles", True) is False:
                policy.configure("file_operation", require_review=False)
            if params.GetBool("AllowReviewBypass", False) is True:
                policy.set_timed_bypass_enabled(True)
        except Exception:
            # Unreadable preferences must retain review-required defaults.
            pass
        parent = None
        with contextlib.suppress(Exception):
            parent = FreeCADGui.getMainWindow()
        approval_store = None
        with contextlib.suppress(Exception):
            approval_store = freecad_approval_store()

        self._document_reservations = DocumentReservations(MAX_PENDING_REQUESTS)

        def capture_document_guard(name: str, token: str) -> Any:
            reservations = self._document_reservations
            if reservations is None:
                raise ValueError("Document review is unavailable")
            return reservations.take(token, name, FreeCAD.getDocument)

        controller = ReviewDialogController(
            coordinator, parent, policy, approval_store, capture_document_guard
        )
        self._review_close_relay = create_close_relay(controller)
        self._review_controller = controller
        reservations = self._document_reservations

        def release_review_document(payload: Any) -> None:
            if payload.document_token is not None:
                reservations.discard(payload.document_token)

        self._review_broker = LeasedReviewBroker(
            coordinator, MAX_PENDING_REQUESTS, release_review_document
        )

    def _process_queue(self) -> None:
        """Process pending execution requests on the main thread.

        This method is called periodically by a Qt timer to ensure
        GUI operations happen on the main thread.
        """
        now = time.monotonic()
        if self._gui_available:
            self._last_gui_tick = now
        if now >= self._next_prune:
            with self._listener_lock:
                self._prune_dispatches(now)
            self._next_prune = now + 5
        if self._review_controller is not None:
            self._review_controller.poll()
        self._process_reviewed_queue()
        while not self._request_queue.empty():
            try:
                request = self._request_queue.get_nowait()
                if not request.start():
                    continue
                self._work_started = time.monotonic()
                try:
                    if request.progress.output is None:
                        result = self._execute_code_sync(request.code)
                    else:
                        result = self._execute_code_sync(
                            request.code, output=request.progress.output
                        )
                finally:
                    self._work_started = None
                request.finish(result)
                # Track request for status bar
                self._record_request()
            except queue.Empty:
                break
            except Exception as e:
                if FREECAD_AVAILABLE:
                    FreeCAD.Console.PrintError(f"Queue processing error: {e}\n")

    def _process_reviewed_queue(self) -> None:  # noqa: PLR0912
        """Execute at most one claimed review on the FreeCAD thread.

        Only the exact content returned by a
        successfully claimed ticket reaches execution; stale tickets are denied.
        """
        broker = self._review_broker
        if broker is None:
            return
        if not self._running or not _review_gui_thread_ready():
            broker.close()
            self._review_broker = None
            if FREECAD_AVAILABLE and self._running:
                FreeCAD.Console.PrintWarning(
                    "MCP Bridge: reviewed execution disabled; GUI thread unavailable.\n"
                )
            return
        item = broker.claim_next()
        if item is None:
            return
        request_id, payload = item
        self._work_started = time.monotonic()
        try:
            if payload.action == "execute_python":
                code = payload.content.decode("utf-8", errors="strict")
                output = broker.output(request_id)
                if output is None:
                    result = self._execute_code_sync(code)
                else:
                    result = self._execute_code_sync(code, output=output)
            elif payload.action == "file_operation":
                if (
                    payload.file_snapshot is None
                    or not payload.file_snapshot.unchanged()
                ):
                    result = {
                        "success": False,
                        "error_type": "FileTargetChanged",
                        "error_message": "The reviewed file target changed before execution.",
                    }
                else:
                    code = payload.content.decode("utf-8", errors="strict")
                    if payload.file_target_kind == "macro":
                        result = self._execute_code_sync(
                            code,
                            initial_globals={
                                "_robust_mcp_reviewed_file_path": (
                                    payload.file_snapshot.absolute_path
                                    if payload.file_snapshot.action == "delete"
                                    else payload.file_snapshot.resolved_path
                                )
                            },
                        )
                    else:
                        result = self._execute_code_sync(code)
            elif payload.action == "run_macro":
                if (
                    payload.macro_path is None
                    or payload.macro_args_json is None
                    or hashlib.sha256(payload.content).hexdigest()
                    != payload.macro_sha256
                ):
                    raise ValueError("Invalid reviewed macro")
                args = json.loads(payload.macro_args_json)
                if type(args) is not dict:
                    raise ValueError("Invalid reviewed macro arguments")
                if __package__:
                    from .review_dialog import review_text
                else:
                    from review_dialog import review_text  # type: ignore[import-not-found,no-redef]
                reviewed_code = review_text(payload.content, allow_crlf=True)
                result = self._execute_code_sync(
                    reviewed_code,
                    filename=payload.macro_path,
                    initial_globals=args,
                    captured_source=True,
                    **(
                        {"output": output}
                        if (output := broker.output(request_id))
                        else {}
                    ),
                )
            else:
                raise ValueError("Unsupported reviewed action")
            self._record_request()
        except Exception:
            result = {
                "success": False,
                "error_type": "ReviewExecutionError",
                "error_message": "Reviewed execution failed",
            }
        finally:
            self._work_started = None
        broker.finish(request_id, result)

    def _execute_via_queue(
        self,
        code: str,
        timeout_ms: int = DEFAULT_EXECUTION_TIMEOUT_MS,
        dispatch: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute code via the queue system for thread safety.

        Args:
            code: Python code to execute.
            dispatch: Optional generation and private per-dispatch capability.
            timeout_ms: Execution timeout in milliseconds.

        Returns:
            Execution result dictionary.
        """
        try:
            timeout_ms = _validate_execution_timeout_ms(timeout_ms)
            _validate_execution_code(code)
        except ValueError as e:
            return {
                "success": False,
                "error_type": "ValueError",
                "error_message": str(e),
                "execution_time_ms": 0,
            }

        queue_ms = (
            timeout_ms
            if dispatch is None
            else _validate_execution_timeout_ms(
                dispatch.get("queue_timeout_ms", timeout_ms)
            )
        )
        request = ExecutionRequest(code, queue_ms)
        try:
            with self._listener_lock:
                if not self._running:
                    return self._stopped_result()
                if dispatch is not None:
                    key = self._admission_key(dispatch)
                    request.progress.output = self._allocate_output(dispatch)
                self._request_queue.put_nowait(request)
                if dispatch is not None:
                    self._dispatches[key] = request.progress
        except queue.Full:
            return {
                "success": False,
                "error_type": "Overloaded",
                "error_message": "Bridge execution queue is full",
                "execution_time_ms": 0,
            }

        if dispatch is None or "queue_timeout_ms" not in dispatch:
            return self._wait_for_dispatch(request, timeout_ms)
        # The execution clock starts at the worker claim. Client-side waits
        # may already have ended and never authorize another submission.
        progress = request.progress
        claimed = progress.started.wait(max(0.0, progress.deadline - time.monotonic()))
        if not claimed:
            progress.inspect(cancel=True)
        if progress.started_at is None:
            return self._cancelled_result()
        elapsed = time.monotonic() - progress.started_at
        return self._wait_for_dispatch(request, timeout_ms, elapsed)

    @staticmethod
    def _cancelled_result() -> dict[str, Any]:
        """Return proof that the GUI worker never claimed the operation."""
        return {
            "success": False,
            "error_type": "OperationCancelled",
            "error_message": "Cancelled before dispatch",
        }

    def _prune_dispatches(self, now: float) -> None:
        """Release expired pages even when no further calls arrive."""
        for old, record in list(self._dispatches.items()):
            if (
                record.finished_at is not None
                and now - record.finished_at >= _DISPATCH_RETENTION
            ):
                del self._dispatches[old]

    def _admission_key(self, dispatch: dict[str, Any]) -> str:
        """Prune bounded evidence under the listener lock, preserving live work."""
        key = self._dispatch_key(dispatch)
        self._prune_dispatches(time.monotonic())
        if key in self._dispatches:
            raise ValueError("Duplicate dispatch")
        if len(self._dispatches) >= _DISPATCH_LIMIT:
            for old, record in self._dispatches.items():
                if record.completed.is_set():
                    del self._dispatches[old]
                    break
            else:
                raise queue.Full
        return key

    def _allocate_output(self, dispatch: dict[str, Any]) -> DispatchOutput | None:
        """Bound retained output independently of the status ledger under listener lock."""
        if dispatch.get("retain_result") is not True:
            return None
        retained = [r for r in self._dispatches.values() if r.output is not None]
        if len(retained) >= _OUTPUT_SLOTS:
            for record in retained:
                if record.completed.is_set():
                    record.output = None
                    break
            else:
                raise queue.Full
        return DispatchOutput()

    def _read_dispatch(
        self, dispatch: dict[str, Any], stream: str, offset: int, limit: int
    ) -> dict[str, Any]:
        """Read by private dispatch capability, without executing or cancelling work."""
        if (
            stream not in ("stdout", "stderr", "result")
            or type(offset) is not int
            or not 0 <= offset <= _RESULT_LIMIT
            or type(limit) is not int
            or not 1 <= limit <= 8192
        ):
            raise ValueError("Invalid operation page")
        with self._listener_lock:
            key = self._dispatch_key(dispatch)
            record = self._dispatches.get(key)
            if record is None or record.output is None:
                return {}
            if (
                record.finished_at is not None
                and time.monotonic() - record.finished_at >= _DISPATCH_RETENTION
            ):
                del self._dispatches[key]
                return {}
            if record.inspect() == "cancelled":
                return {}
            return record.output.page(stream, offset, limit)

    def _dispatch_key(self, dispatch: Any) -> str:
        """Require this generation and a private key distinct from the public ID."""
        if (
            not isinstance(dispatch, dict)
            or dispatch.get("instance_id") != self._instance_id
            or type(dispatch.get("key")) is not str
            or len(dispatch["key"]) != 64
            or any(ch not in "0123456789abcdef" for ch in dispatch["key"])
        ):
            raise ValueError("Invalid or stale dispatch")
        return dispatch["key"]

    def _inspect_dispatch(self, dispatch: dict[str, Any], cancel: bool) -> str:
        """Inspect or withdraw only an unclaimed dispatch on this bridge."""
        with self._listener_lock:
            key = self._dispatch_key(dispatch)
            record = self._dispatches.get(key)
            if record is None:
                return "unknown"
            if (
                record.finished_at is not None
                and time.monotonic() - record.finished_at >= _DISPATCH_RETENTION
            ):
                del self._dispatches[key]
                return "unknown"
            return record.inspect(cancel is True)

    @staticmethod
    def _wait_for_dispatch(
        request: ExecutionRequest, timeout_ms: int, elapsed: float = 0.0
    ) -> dict[str, Any]:
        """Wait for an ordinary reply without holding the listener lock."""
        if request.completed.wait(timeout=max(0.0, timeout_ms / 1000 - elapsed)):
            if request.result is None and request.progress.inspect() == "cancelled":
                return FreecadMCPPlugin._cancelled_result()
            return request.result or {
                "success": False,
                "error_type": "InternalError",
                "error_message": "No result returned",
            }
        state = request.mark_timed_out()
        if state == "completed" and request.result is not None:
            return request.result

        detail = (
            "code already running in FreeCAD may continue"
            if state == "running"
            else "queued code was cancelled before execution"
        )
        return {
            "success": False,
            "error_type": "TimeoutError",
            "error_message": f"Execution timed out after {timeout_ms}ms; {detail}",
            "execution_time_ms": timeout_ms,
        }

    @staticmethod
    def _cam_dispatch(version: int, operation: str, args: dict[str, Any]) -> Any:
        """Load the installed CAM implementation only when it is requested."""
        if __package__:
            from .cam_runtime import dispatch

            return dispatch(version, operation, args)
        else:
            from cam_runtime import dispatch as standalone_dispatch

            return standalone_dispatch(version, operation, args)

    def _execute_code_sync(
        self,
        code: str | bytes,
        *,
        filename: str = "<mcp>",
        initial_globals: dict[str, Any] | None = None,
        captured_source: bool = False,
        output: DispatchOutput | None = None,
    ) -> dict[str, Any]:
        """Execute Python code synchronously (call on main thread only).

        Args:
            code: Python code to execute.
            filename: Source name for the compiled code.
            initial_globals: Named values supplied to the execution environment.
            captured_source: Use the captured text for traceback source lines.
            output: Optional operation-scoped live output.

        Returns:
            Execution result dictionary.
        """
        start = time.perf_counter()
        stdout_capture = _BoundedCapture()
        stderr_capture = _BoundedCapture()
        stdout_capture.output = stderr_capture.output = output
        stderr_capture.stream = "stderr"

        exec_globals: dict[str, Any] = {
            "__builtins__": __builtins__,
            "_robust_mcp_cam_dispatch": self._cam_dispatch,
            "_robust_mcp_capture_document": self._capture_review_document,
            "_robust_mcp_release_document": self._release_review_document,
            "_robust_mcp_macro_review_roots": self._capture_macro_review_roots,
        }

        if initial_globals is not None:
            exec_globals.update(initial_globals)
            exec_globals["__file__"] = filename
            exec_globals["__name__"] = "__main__"

        if FREECAD_AVAILABLE:
            exec_globals["FreeCAD"] = FreeCAD
            exec_globals["App"] = FreeCAD
            exec_globals["FreeCADGui"] = FreeCADGui
            exec_globals["Gui"] = FreeCADGui

        compile_filename = filename
        if captured_source:
            if not isinstance(code, str):
                raise TypeError("Captured macro source must be text")
            compile_filename = f"<reviewed macro {uuid.uuid4().hex}>"
            linecache.cache[compile_filename] = (
                len(code),
                None,
                code.splitlines(keepends=True),
                compile_filename,
            )
        try:
            with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
                compiled = compile(code, compile_filename, "exec")
                exec(compiled, exec_globals)  # noqa: S102

            elapsed = (time.perf_counter() - start) * 1000
            result = exec_globals.get("_result_")
            try:
                _validate_result(result)
            except ValueError as e:
                return {
                    "success": False,
                    "result": None,
                    "stdout": stdout_capture.getvalue(),
                    "stderr": stderr_capture.getvalue(),
                    "execution_time_ms": elapsed,
                    "error_type": "ResultValidationError",
                    "error_message": (
                        f"Code executed, but {e}; FreeCAD changes may have occurred"
                    ),
                }
            return {
                "success": True,
                "result": result,
                "stdout": stdout_capture.getvalue(),
                "stderr": stderr_capture.getvalue(),
                "execution_time_ms": elapsed,
            }

        except BaseException as e:
            elapsed = (time.perf_counter() - start) * 1000
            message, formatted_traceback = _exception_diagnostics(e)
            return {
                "success": False,
                "result": None,
                "stdout": stdout_capture.getvalue(),
                "stderr": stderr_capture.getvalue(),
                "execution_time_ms": elapsed,
                "error_type": _bounded_text(type(e).__name__),
                "error_message": message,
                "error_traceback": formatted_traceback,
            }
        finally:
            if captured_source:
                linecache.cache.pop(compile_filename, None)

    # =========================================================================
    # Socket Server (JSON-RPC 2.0)
    # =========================================================================

    def _run_socket_server(self) -> None:
        """Run the asyncio event loop in background thread."""
        self._socket_loop = None
        try:
            self._socket_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._socket_loop)
        except Exception as e:
            if self._socket_loop is not None:
                self._socket_loop.close()
            self._listener_update(
                "socket", "failed", self._listener_failure("socket", self._port, e)
            )
            return
        try:
            self._socket_loop.run_until_complete(self._start_socket_server())
            if self._running:
                self._listener_update("socket", "running")
                self._socket_loop.run_forever()
                if self._running:
                    raise RuntimeError("listener stopped unexpectedly")
        except Exception as e:
            if self._running:
                self._listener_update(
                    "socket", "failed", self._listener_failure("socket", self._port, e)
                )
        finally:
            if self._socket_server is not None:
                self._socket_server.close()
            pending = asyncio.all_tasks(self._socket_loop)
            for task in pending:
                task.cancel()
            if pending:
                self._socket_loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True)
                )
            if self._socket_server is not None:
                self._socket_loop.run_until_complete(self._socket_server.wait_closed())
                self._socket_server = None
            self._socket_loop.close()
            if not self._running:
                self._listener_update("socket", "stopped")

    async def _start_socket_server(self) -> None:
        """Start the TCP server."""
        if os.name == "nt":
            family = socket.AF_INET6 if ":" in self._host else socket.AF_INET
            listener = socket.socket(family, socket.SOCK_STREAM)
            try:
                listener.setsockopt(
                    socket.SOL_SOCKET, vars(socket)["SO_EXCLUSIVEADDRUSE"], 1
                )
                listener.bind((self._host, self._port))
                listener.listen(socket.SOMAXCONN)
                listener.setblocking(False)
                self._socket_server = await asyncio.start_server(
                    self._handle_socket_client,
                    sock=listener,
                    limit=MAX_BRIDGE_REQUEST_BYTES,
                )
            except BaseException:
                listener.close()
                raise
        else:
            self._socket_server = await asyncio.start_server(
                self._handle_socket_client,
                self._host,
                self._port,
                limit=MAX_BRIDGE_REQUEST_BYTES,
            )

    async def _handle_socket_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Handle a connected socket client.

        Args:
            reader: Stream reader for incoming data.
            writer: Stream writer for outgoing data.
        """
        if self._socket_client_count >= MAX_SOCKET_CLIENTS:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
            return
        self._socket_client_count += 1
        session_id = uuid.uuid4().hex
        review_owners: set[str] = set()
        try:
            while self._running:
                data = await asyncio.wait_for(
                    reader.readline(), timeout=REQUEST_READ_TIMEOUT_SECONDS
                )
                if not data or len(data) > MAX_BRIDGE_REQUEST_BYTES:
                    break

                try:
                    envelope = _decode_socket_json(data)
                except (ValueError, RecursionError):
                    # No valid UTF-8 JSON framing. Do not reply to another protocol
                    # or consume any further requests from this connection.
                    break
                response = await self._process_socket_envelope(
                    envelope, session_id, review_owners
                )
                if response is None:
                    break

                response_data = json.dumps(response).encode("utf-8") + b"\n"
                writer.write(response_data)
                await writer.drain()

        except TimeoutError:
            pass  # Idle clients can reconnect with a fresh challenge.
        except Exception as e:
            if FREECAD_AVAILABLE:
                FreeCAD.Console.PrintError(f"MCP socket error: {e}\n")
        finally:
            broker = self._review_broker
            self._release_session_reservations(review_owners)
            if broker is not None:
                try:
                    for owner in review_owners:
                        broker.cancel_owner(owner)
                except Exception:
                    # Deny all pending reviews if session cleanup fails.
                    with contextlib.suppress(Exception):
                        broker.close()
            self._socket_client_count -= 1
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _process_socket_envelope(  # noqa: PLR0911
        self,
        envelope: Any,
        session_id: str | None = None,
        review_owners: set[str] | None = None,
    ) -> dict[str, Any] | None:
        """Authenticate a bounded socket envelope before parsing its request.

        Return None to disconnect on malformed authenticated JSON.

        The unauthenticated challenge operation only issues a bounded one-use
        nonce. Every JSON-RPC request must provide a proof over its exact bytes.
        """
        auth = self._authenticator
        if auth is None or not isinstance(envelope, dict):
            return {"error": "Bridge authentication required"}
        if envelope == {"type": "challenge"}:
            try:
                return {"challenge": auth.issue_challenge()}
            except RuntimeError:
                return {"error": "Bridge challenge unavailable"}
        if set(envelope) != {"client", "challenge", "proof", "body"}:
            return {"error": "Bridge authentication required"}
        body = envelope["body"]
        if not isinstance(body, str):
            return {"error": "Bridge authentication required"}
        try:
            raw_body = base64.b64decode(body, validate=True)
        except (ValueError, binascii.Error):
            return {"error": "Bridge authentication required"}
        if not auth.verify(
            envelope["client"],
            envelope["challenge"],
            "socket",
            raw_body,
            envelope["proof"],
        ):
            return {"error": "Bridge authentication required"}
        try:
            request = _decode_socket_json(raw_body)
        except (ValueError, RecursionError):
            return None
        client_id = envelope["client"]
        owner = None
        if type(client_id) is str and session_id is not None:
            owner = hashlib.sha256(
                client_id.encode("ascii") + b"\0" + session_id.encode("ascii")
            ).hexdigest()
            if (
                review_owners is not None
                and isinstance(request, dict)
                and request.get("method")
                in (
                    "review_begin",
                    "review_begin_macro",
                    "review_begin_file",
                    "review_status",
                    "review_commit",
                    "review_commit_tracked",
                    "review_cancel",
                    "review_result",
                    "capture_review_document",
                )
            ):
                if (
                    owner not in review_owners
                    and len(review_owners) >= MAX_PENDING_REQUESTS
                ):
                    return {"error": "Too many review identities on this connection"}
                review_owners.add(owner)
        return await self._process_jsonrpc_request(request, owner)

    async def _process_jsonrpc_request(  # noqa: PLR0911, PLR0912
        self,
        request: Any,
        authenticated_client: str | None = None,
    ) -> dict[str, Any]:
        """Process a JSON-RPC 2.0 request.

        Args:
            request: JSON-RPC request dictionary.
            authenticated_client: Client ID verified for this exact envelope.

        Returns:
            JSON-RPC response dictionary.
        """
        if (
            not isinstance(request, dict)
            or request.get("jsonrpc") != "2.0"
            or (
                request.get("id") is not None
                and type(request.get("id")) not in (str, int)
            )
        ):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid request"},
            }
        request_id = request.get("id")
        method = request.get("method")
        params = request.get("params", {})
        if not isinstance(params, dict):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32602, "message": "Invalid params"},
            }

        if method == "review_begin_file":
            return await self._review_begin_file(
                request_id, params, authenticated_client
            )

        if method == "capture_review_document":
            name = params.get("name")
            require_saved_path = params.get("require_saved_path", False)
            timeout_ms = params.get("timeout_ms", DEFAULT_EXECUTION_TIMEOUT_MS)
            if (
                authenticated_client is None
                or (name is not None and (type(name) is not str or not name))
                or type(require_saved_path) is not bool
            ):
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32602, "message": "Invalid capture request"},
                }
            reservations = self._document_reservations
            if reservations is None:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32000, "message": "Document review unavailable"},
                }
            try:
                capture = reservations.begin_capture(authenticated_client)
            except RuntimeError:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32000, "message": "Document review unavailable"},
                }
            code = (
                "_result_ = _robust_mcp_capture_document("
                f"{name!r}, {require_saved_path!r}, {capture!r})"
            )
            keep = False
            try:
                result = await asyncio.to_thread(
                    self._execute_via_queue, code, timeout_ms
                )
                keep = bool(result.get("success"))
            finally:
                # The GUI worker can finish after its request timed out or was cancelled.
                reservations.finish_capture(capture, keep=keep)
            return {"jsonrpc": "2.0", "id": request_id, "result": result}

        if method == "review_begin_macro":
            return await self._review_begin_macro(
                request_id, params, authenticated_client
            )

        if method in (
            "review_begin",
            "review_status",
            "review_commit",
            "review_cancel",
            "review_result",
        ):
            return self._review_request(
                request_id, method, params, authenticated_client
            )

        # Handle ping specially (no queue needed)
        if method == "ping":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": self._health_ping(),
            }

        # Handle get_instance_id specially (no queue needed)
        if method == "get_instance_id":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"instance_id": self._instance_id},
            }

        if method in (
            "execute_tracked",
            "inspect_dispatch",
            "read_dispatch",
            "review_commit_tracked",
        ):
            return await self._dispatch_rpc(
                request_id, method, params, authenticated_client
            )

        # Handle execute via queue
        if method == "execute":
            code = params.get("code", "")
            timeout_ms = params.get("timeout_ms", DEFAULT_EXECUTION_TIMEOUT_MS)

            # Execute via queue for thread safety
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: self._execute_via_queue(code, timeout_ms),
            )

            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": result,
            }

        # Unknown method
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32601,
                "message": "Method not found",
                "data": f"Unknown method: {method}",
            },
        }

    async def _dispatch_rpc(
        self, request_id: Any, method: str, params: dict[str, Any], owner: str | None
    ) -> dict[str, Any]:
        """Use distinct methods so older workbenches cannot ignore tracking."""
        reply = {"jsonrpc": "2.0", "id": request_id}
        try:
            dispatch = params["dispatch"]
            self._dispatch_key(dispatch)
            if method == "inspect_dispatch":
                result: Any = self._inspect_dispatch(dispatch, params["cancel"])
            elif method == "read_dispatch":
                result = self._read_dispatch(
                    dispatch, params["stream"], params["offset"], params["limit"]
                )
            elif method == "execute_tracked":
                result = await asyncio.to_thread(
                    self._execute_via_queue,
                    params["code"],
                    params["timeout_ms"],
                    dispatch,
                )
            else:
                with self._listener_lock:
                    broker = self._review_broker
                    if owner is None or broker is None:
                        raise ValueError("Review unavailable")
                    key = self._admission_key(dispatch)
                    progress = Dispatch(
                        _validate_execution_timeout_ms(
                            dispatch.get(
                                "queue_timeout_ms", DEFAULT_EXECUTION_TIMEOUT_MS
                            )
                        )
                    )
                    progress.output = self._allocate_output(dispatch)
                    scheduled = broker.commit(
                        owner, params["review_id"], dispatch=progress
                    )
                    if scheduled:
                        self._dispatches[key] = progress
                    result = {"scheduled": scheduled}
        except (KeyError, TypeError, ValueError, RuntimeError, queue.Full):
            return {
                **reply,
                "error": {"code": -32602, "message": "Invalid or unavailable dispatch"},
            }
        return {**reply, "result": result}

    async def _review_begin_file(  # noqa: PLR0912
        self,
        request_id: str | int | None,
        params: dict[str, Any],
        owner: str | None,
    ) -> dict[str, Any]:
        """Snapshot a file target before presenting the generated operation."""
        broker = self._review_broker
        reservations = self._document_reservations
        document_token = params.get("document_token")
        transferred = False
        admitted = False
        try:
            if broker is None or type(owner) is not str:
                raise ValueError("File review unavailable")
            required = {"code", "path", "action", "kind"}
            if set(params) not in (
                required,
                required | {"document_name", "document_token"},
            ):
                raise ValueError("Invalid file review parameters")
            document_name = params.get("document_name")
            if (document_name is None) != (document_token is None):
                raise ValueError("Document reservation is required")
            if document_token is not None and (
                type(document_token) is not str
                or not document_token
                or len(document_token) > 128
            ):
                raise ValueError("Invalid document reservation")
            if document_name is not None and (
                type(document_name) is not str
                or not document_name
                or len(document_name) > 255
            ):
                raise ValueError("Invalid reviewed document")
            code, path, action, kind = (
                params[k] for k in ("code", "path", "action", "kind")
            )
            if (
                type(path) is not str
                or type(action) is not str
                or type(kind) is not str
            ):
                raise ValueError("Invalid file target")
            _validate_execution_code(code)
            if __package__:
                from .approval import ApprovalPayload
                from .file_review import snapshot_file
                from .review_dialog import review_text
            else:
                from approval import ApprovalPayload  # type: ignore[import-not-found,no-redef]
                from file_review import snapshot_file  # type: ignore[import-not-found,no-redef]
                from review_dialog import review_text  # type: ignore[import-not-found,no-redef]
            content = code.encode("utf-8")
            if document_name is not None:
                review_text(document_name.encode("utf-8"))
            review_text(content)
            review_text(path.encode("utf-8"))
            macro_roots = (
                await self._current_macro_review_roots() if kind == "macro" else ()
            )

            def resolve_target() -> Any:
                if kind == "path":
                    return snapshot_file(path, action)
                if kind != "macro" or not macro_roots:
                    raise ValueError("Invalid file target kind")
                if (
                    not path
                    or path in {".", ".."}
                    or any(c in path for c in "/\\:\0\r\n")
                ):
                    raise ValueError("Invalid macro name")
                roots = macro_roots if action == "read" else macro_roots[:1]
                preceding_paths: list[str] = []
                for root in roots:
                    candidate = str(Path(root) / (path + ".FCMacro"))
                    try:
                        snapshot = snapshot_file(candidate, action)
                        if (
                            action in {"write", "delete"}
                            and Path(snapshot.resolved_path).parent
                            != Path(root).resolve()
                        ):
                            raise ValueError(
                                "Macro target is outside the user directory"
                            )
                        if preceding_paths:
                            from dataclasses import replace

                            snapshot = replace(
                                snapshot, preceding_paths=tuple(preceding_paths)
                            )
                        return snapshot
                    except FileNotFoundError:
                        if action != "read":
                            raise
                        preceding_paths.append(candidate)
                raise FileNotFoundError("Macro not found")

            snapshot = await asyncio.to_thread(resolve_target)
            review_text(snapshot.resolved_path.encode("utf-8"))
            if broker is None or self._review_broker is not broker:
                raise ValueError("File review stopped")
            payload = ApprovalPayload(
                "file_operation",
                content,
                file_snapshot=snapshot,
                file_target_kind=kind,
                document_name=document_name,
                document_token=document_token,
            )
            if document_token is not None:
                if reservations is None:
                    raise ValueError("Document review unavailable")
                reservations.admit(document_token, document_name)
                transferred = True
            result = {
                "review_id": cast("Any", broker).begin(
                    owner, payload, REVIEW_LEASE_SECONDS
                )
            }
            admitted = True
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except (ValueError, TypeError, UnicodeError, OSError, RuntimeError):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32000,
                    "message": "File review unavailable or invalid",
                },
            }
        finally:
            if (
                not admitted
                and reservations is not None
                and type(document_token) is str
            ):
                if transferred:
                    reservations.discard(document_token)
                else:
                    reservations.discard_capture(document_token)

    async def _review_begin_macro(
        self,
        request_id: str | int | None,
        params: dict[str, Any],
        owner: str | None,
    ) -> dict[str, Any]:
        """Capture local macro bytes off the event loop before creating a review."""
        broker = self._review_broker
        try:
            if broker is None or type(owner) is not str:
                raise ValueError("Macro review unavailable")
            if (
                set(params) != {"macro_name", "args"}
                or type(params["args"]) is not dict
            ):
                raise ValueError("Invalid macro arguments")
            import unicodedata

            args = {}
            reserved = {"FreeCAD", "FreeCADGui", "App", "Gui", "_result_"}
            for key, value in params["args"].items():
                if type(key) is not str or not key.isidentifier():
                    raise ValueError("Invalid macro argument name")
                canonical = unicodedata.normalize("NFKC", key)
                if (
                    not canonical.isidentifier()
                    or canonical.startswith("_")
                    or canonical in reserved
                    or canonical in args
                ):
                    raise ValueError("Invalid or ambiguous macro argument name")
                args[canonical] = value
            args_json = json.dumps(
                args, ensure_ascii=True, allow_nan=False, sort_keys=True
            )
            if len(args_json.encode("utf-8")) > 4096:
                raise ValueError("Macro arguments are too large")
            if __package__:
                from .approval import ApprovalPayload
                from .macro_snapshot import resolve_macro
                from .review_dialog import review_text
            else:
                from approval import ApprovalPayload  # type: ignore[import-not-found,no-redef]
                from macro_snapshot import resolve_macro  # type: ignore[import-not-found,no-redef]
                from review_dialog import review_text  # type: ignore[import-not-found,no-redef]
            macro_roots = await self._current_macro_review_roots()
            snapshot = await asyncio.to_thread(
                resolve_macro, params["macro_name"], macro_roots
            )
            review_text(snapshot.content, allow_crlf=True)
            review_text(snapshot.path.encode("utf-8"))
            if broker is None or self._review_broker is not broker:
                raise ValueError("Macro review stopped")
            if broker is None:
                raise ValueError("Macro review stopped")
            payload = ApprovalPayload(
                "run_macro", snapshot.content, snapshot.path, snapshot.sha256, args_json
            )
            result = {"review_id": broker.begin(owner, payload, REVIEW_LEASE_SECONDS)}
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except (
            ValueError,
            TypeError,
            UnicodeError,
            OSError,
            RuntimeError,
            RecursionError,
        ):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32000,
                    "message": "Macro review unavailable or invalid",
                },
            }

    def _review_request(  # noqa: PLR0912
        self,
        request_id: str | int | None,
        method: str,
        params: dict[str, Any],
        authenticated_client: str | None,
    ) -> dict[str, Any]:
        """Route review operations only after transport authentication.

        This path is disabled unless a local GUI broker has been installed.
        It does not change or guard the legacy execute method.
        """
        broker = self._review_broker
        if broker is None or type(authenticated_client) is not str:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32000, "message": "Local review is unavailable"},
            }
        try:
            if method == "review_begin":
                if set(params) != {"code"}:
                    raise ValueError("Invalid review parameters")
                code = params["code"]
                _validate_execution_code(code)
                content = code.encode("utf-8")
                if __package__:
                    from .approval import ApprovalPayload
                    from .review_dialog import review_text
                else:
                    from approval import ApprovalPayload  # type: ignore[import-not-found,no-redef]
                    from review_dialog import review_text  # type: ignore[import-not-found,no-redef]
                try:
                    review_text(content)
                except (ValueError, UnicodeError):
                    return {
                        "jsonrpc": "2.0",
                        "id": request_id,
                        "error": {
                            "code": -32602,
                            "message": "Code cannot be displayed for review: "
                            "check control characters, line endings, and size",
                        },
                    }
                result: Any = {
                    "review_id": broker.begin(
                        authenticated_client,
                        ApprovalPayload("execute_python", content),
                        REVIEW_LEASE_SECONDS,
                    )
                }
            else:
                if set(params) != {"review_id"} or type(params["review_id"]) is not str:
                    raise ValueError("Invalid review parameters")
                review_id = params["review_id"]
                if method == "review_status":
                    state = broker.status(authenticated_client, review_id)
                    result = {
                        "state": state.value if state is not None else "unavailable"
                    }
                elif method == "review_commit":
                    result = {
                        "scheduled": broker.commit(authenticated_client, review_id)
                    }
                elif method == "review_result":
                    result = {"result": broker.result(authenticated_client, review_id)}
                else:
                    result = {
                        "cancelled": broker.cancel(authenticated_client, review_id)
                    }
        except (ValueError, TypeError, UnicodeError, RuntimeError):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32000,
                    "message": "Review request unavailable or invalid",
                },
            }
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    # =========================================================================
    # XML-RPC Server (neka-nat compatible)
    # =========================================================================

    def _run_xmlrpc_server(self) -> None:
        """Run the XML-RPC server."""
        authenticator = self._authenticator

        # Custom request handler that silently handles GET requests
        # instead of logging "Unsupported method ('GET')" errors
        class QuietXMLRPCRequestHandler(xmlrpc.server.SimpleXMLRPCRequestHandler):
            """XML-RPC handler that responds gracefully to GET requests."""

            def _validate_browser_boundary(self) -> bool:
                """Reject browser origins and non-loopback or ambiguous Host headers."""
                hosts = self.headers.get_all("Host") or []
                if len(hosts) != 1 or self.headers.get_all("Origin"):
                    self.send_error(403, "Invalid request origin or host")
                    return False
                host = hosts[0]
                try:
                    parsed = urlsplit("http://" + host)
                    valid = (
                        bool(host)
                        and parsed.netloc == host
                        and not parsed.path
                        and not parsed.query
                        and not parsed.fragment
                        and parsed.username is None
                        and parsed.password is None
                        and parsed.hostname is not None
                        and (parsed.port is None or 1 <= parsed.port <= 65535)
                    )
                    hostname = parsed.hostname
                    if valid and hostname is not None and hostname != "localhost":
                        valid = ipaddress.ip_address(hostname).is_loopback
                except ValueError:
                    valid = False
                if not valid:
                    self.send_error(403, "Invalid request origin or host")
                return valid

            def handle(self) -> None:
                """Treat a closed client as an expected end of its request."""
                with contextlib.suppress(
                    ConnectionAbortedError, ConnectionResetError, BrokenPipeError
                ):
                    super().handle()

            def setup(self) -> None:
                """Apply a total deadline to reading HTTP headers and body."""
                super().setup()
                self.connection.settimeout(REQUEST_READ_TIMEOUT_SECONDS)
                self._read_timer = threading.Timer(
                    REQUEST_READ_TIMEOUT_SECONDS, self._expire_read
                )
                self._read_timer.daemon = True
                self._read_timer.start()

            def _expire_read(self) -> None:
                """Interrupt a client that has not finished sending a request."""
                with contextlib.suppress(OSError):
                    self.connection.shutdown(socket.SHUT_RDWR)

            def finish(self) -> None:
                """Release the read deadline when the handler finishes."""
                self._read_timer.cancel()
                super().finish()

            def do_POST(self) -> None:
                """Reject oversized, compressed, or ambiguously framed requests."""
                if not self._validate_browser_boundary():
                    return
                lengths = self.headers.get_all("Content-Length", [])
                if (
                    len(lengths) != 1
                    or not lengths[0].isascii()
                    or not lengths[0].isdigit()
                    or len(lengths[0]) > 10
                    or self.headers.get("Transfer-Encoding") is not None
                    or self.headers.get("Content-Encoding", "identity").lower()
                    != "identity"
                ):
                    self.send_error(400, "Invalid request framing")
                    return
                if int(lengths[0]) > MAX_BRIDGE_REQUEST_BYTES:
                    self.send_error(413, "Request too large")
                    return
                super().do_POST()

            def decode_request_content(self, data: bytes) -> bytes | None:
                """Authenticate bounded bytes before inspecting or parsing XML."""
                self._read_timer.cancel()
                if authenticator is None or not authenticator.verify_xmlrpc_headers(
                    self.headers, data
                ):
                    self.send_error(401, "Bridge authentication required")
                    return None
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    self.send_error(400, "XML must be UTF-8")
                    return None
                if "<!DOCTYPE" in text or "<!ENTITY" in text or "\x00" in text:
                    self.send_error(400, "XML declarations are not permitted")
                    return None
                return data

            def do_GET(self) -> None:
                """Handle GET requests with a friendly plain-text response.

                Responds to HTTP GET requests with a simple message instead of
                logging "Unsupported method ('GET')" errors. This is useful for
                health checks and browser probing.

                Args:
                    self: The request handler instance.

                Returns:
                    None. Writes response directly to wfile.

                Side Effects:
                    Sends HTTP 200 response with Content-type: text/plain header
                    and writes response body to self.wfile.

                Example:
                    A simple GET request to check if the bridge is running::

                        curl http://localhost:9875/
                        # Returns: FreeCAD MCP Bridge - XML-RPC endpoint (POST only)
                """
                if not self._validate_browser_boundary():
                    return
                self._read_timer.cancel()
                if self.path == "/challenge":
                    if authenticator is None:
                        self.send_error(503, "Bridge authentication unavailable")
                        return
                    try:
                        response = authenticator.issue_challenge().encode("ascii")
                    except RuntimeError:
                        self.send_error(503, "Bridge challenge unavailable")
                        return
                    self.send_response(200)
                    self.send_header("Content-type", "text/plain")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(response)))
                    self.end_headers()
                    self.wfile.write(response)
                    return
                response = b"FreeCAD MCP Bridge - XML-RPC endpoint (POST only)"
                self.send_response(200)
                self.send_header("Content-type", "text/plain")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)

            def log_message(self, format: str, *args: Any) -> None:
                """Suppress HTTP request logging to keep console output clean.

                Overrides the parent class method to prevent logging of every
                HTTP request, which would clutter the FreeCAD console.

                Args:
                    self: The request handler instance.
                    format: The format string for the log message (ignored).
                    *args: Arguments to format into the message (ignored).

                Returns:
                    None. No logging is performed.

                Behavior:
                    All log messages are silently discarded. No output is
                    produced regardless of the format or arguments passed.

                Example:
                    Calling log_message produces no output::

                        handler.log_message("%s - %s", "GET", "/")
                        # No output is produced
                """
                pass

        try:
            slots = threading.BoundedSemaphore(MAX_XMLRPC_CLIENTS)

            class LoopbackXMLRPCServer(
                socketserver.ThreadingMixIn, xmlrpc.server.SimpleXMLRPCServer
            ):
                """Allow concurrent authenticated pings while execution waits on Qt."""

                daemon_threads = True

                def process_request(self, request: Any, client_address: Any) -> None:
                    """Limit workers before starting a thread, including unauthenticated reads."""
                    if not slots.acquire(blocking=False):
                        self.shutdown_request(request)
                        return
                    try:
                        super().process_request(request, client_address)
                    except BaseException:
                        slots.release()
                        raise

                def process_request_thread(
                    self, request: Any, client_address: Any
                ) -> None:
                    """Release capacity on every handler exit."""
                    try:
                        super().process_request_thread(request, client_address)
                    finally:
                        slots.release()

                address_family = (
                    socket.AF_INET6 if ":" in self._host else socket.AF_INET
                )
                allow_reuse_address = os.name != "nt"

                def server_bind(self) -> None:
                    """Prevent another Windows process from sharing the listener."""
                    if os.name == "nt":
                        self.socket.setsockopt(
                            socket.SOL_SOCKET, vars(socket)["SO_EXCLUSIVEADDRUSE"], 1
                        )
                    super().server_bind()

            self._xmlrpc_server = LoopbackXMLRPCServer(
                (self._host, self._xmlrpc_port),
                requestHandler=QuietXMLRPCRequestHandler,
                allow_none=True,
                logRequests=False,
            )
        except Exception as e:
            self._listener_update(
                "xmlrpc",
                "failed",
                self._listener_failure("xmlrpc", self._xmlrpc_port, e),
            )
            return

        # Set a timeout so handle_request() doesn't block forever
        # This allows the server to check self._running periodically
        try:
            self._xmlrpc_server.timeout = 0.5
            # Register methods (xmlrpc stubs are overly restrictive).
            self._xmlrpc_server.register_function(self._xmlrpc_execute, "execute")  # type: ignore[arg-type]
            self._xmlrpc_server.register_function(
                self._execute_tracked,  # type: ignore[arg-type]
                "execute_tracked",
            )
            self._xmlrpc_server.register_function(
                self._xmlrpc_read_dispatch,  # type: ignore[arg-type]
                "read_dispatch",
            )
            self._xmlrpc_server.register_function(
                self._inspect_dispatch,  # type: ignore[arg-type]
                "inspect_dispatch",
            )
            self._xmlrpc_server.register_function(self._health_ping, "ping")  # type: ignore[arg-type]
            self._xmlrpc_server.register_function(
                self._xmlrpc_get_instance_id, "get_instance_id"
            )  # type: ignore[arg-type]
            self._xmlrpc_server.register_function(self._xmlrpc_get_view, "get_view")  # type: ignore[arg-type]

            self._xmlrpc_server.register_introspection_functions()
            if self._running:
                self._listener_update("xmlrpc", "running")
            while self._running:
                self._xmlrpc_server.handle_request()
        except Exception as e:
            if self._running:
                self._listener_update(
                    "xmlrpc",
                    "failed",
                    self._listener_failure("xmlrpc", self._xmlrpc_port, e),
                )
        finally:
            self._xmlrpc_server.server_close()
            # Prevent restart while an old authenticated handler can still dispatch.
            for _ in range(MAX_XMLRPC_CLIENTS):
                slots.acquire()
            if not self._running:
                self._listener_update("xmlrpc", "stopped")

    def _health_ping(self) -> dict[str, Any]:
        """Return only authenticated, non-identifying dispatch diagnostics."""
        with self._listener_lock:
            listeners = self._listener_states.copy()
        tick = self._last_gui_tick
        started = self._work_started
        now = time.monotonic()
        broker = self._review_broker
        return {
            "pong": True,
            "operation_tracking": True,
            "operation_recovery": True,
            "operation_results": True,
            "timestamp": time.time(),
            "freecad_version": self._version,
            "gui_available": self._gui_available,
            "listeners": listeners,
            "queue_depth": self._request_queue.qsize(),
            "last_gui_tick_age_ms": (now - tick) * 1000 if tick is not None else None,
            "work_elapsed_ms": (now - started) * 1000 if started is not None else None,
            "pending_review": broker.pending_review() if broker is not None else False,
            "instance_id": self._instance_id,
        }

    def _xmlrpc_get_instance_id(self) -> dict[str, Any]:
        """XML-RPC get_instance_id handler.

        Returns:
            Dictionary containing the unique instance ID for this bridge.
        """
        return {"instance_id": self._instance_id}

    def _xmlrpc_read_dispatch(
        self, dispatch: dict[str, Any], stream: str, offset: int, limit: int
    ) -> str:
        """Escape page text before XML newline normalization can change offsets."""
        return json.dumps(self._read_dispatch(dispatch, stream, offset, limit))

    def _execute_tracked(
        self, code: str, timeout_ms: int, dispatch: dict[str, Any]
    ) -> dict[str, Any]:
        """Reject missing or stale generation information before queueing XML-RPC."""
        self._dispatch_key(dispatch)
        return self._execute_via_queue(code, timeout_ms, dispatch)

    def _xmlrpc_execute(
        self,
        code: str,
        timeout_ms: int = DEFAULT_EXECUTION_TIMEOUT_MS,
    ) -> dict[str, Any]:
        """XML-RPC execute handler (neka-nat compatible).

        Args:
            code: Python code to execute.
            timeout_ms: Execution timeout in milliseconds. The default preserves
                compatibility with one-argument XML-RPC clients.

        Returns:
            Execution result dictionary.
        """
        return self._execute_via_queue(code, timeout_ms)

    # Valid view types for screenshot capture
    _VALID_VIEW_TYPES = frozenset(
        {"FitAll", "Isometric", "Front", "Back", "Top", "Bottom", "Left", "Right"}
    )

    def _xmlrpc_get_view(
        self,
        width: int = 800,
        height: int = 600,
        view_type: str = "Isometric",
    ) -> dict[str, Any]:
        """XML-RPC get_view handler for screenshots (neka-nat compatible).

        Args:
            width: Image width.
            height: Image height.
            view_type: View angle type.

        Returns:
            Dictionary with base64 image data or error.
        """
        # Validate inputs to prevent code injection
        # Type hints don't enforce at runtime, so explicit conversion is needed
        try:
            width = int(width)
            height = int(height)
        except (ValueError, TypeError) as e:
            return {"success": False, "error": f"Invalid dimensions: {e}"}

        if view_type not in self._VALID_VIEW_TYPES:
            return {
                "success": False,
                "error": f"Invalid view_type: {view_type}. "
                f"Must be one of: {', '.join(sorted(self._VALID_VIEW_TYPES))}",
            }

        if __package__:
            from . import private_scratch
        else:
            import private_scratch  # type: ignore[import-not-found,no-redef]
        scratch_code = inspect.getsource(private_scratch)
        code = f"""
{scratch_code}
import base64
import os

if not FreeCAD.GuiUp:
    _result_ = {{"success": False, "error": "GUI not available"}}
else:
    doc = FreeCAD.ActiveDocument
    if doc is None:
        _result_ = {{"success": False, "error": "No active document"}}
    else:
        view = FreeCADGui.ActiveDocument.ActiveView
        if view is None:
            _result_ = {{"success": False, "error": "No active view"}}
        else:
            # Check view type
            # Note: Use type() instead of __class__ because FreeCAD's View3DInventor
            # has a broken __class__ attribute that returns a dict of methods.
            view_class = type(view).__name__
            if view_class not in ["View3DInventor", "View3DInventorPy"]:
                _result_ = {{"success": False, "error": f"Cannot capture from {{view_class}}"}}
            else:
                # Set view angle
                view_type = {view_type!r}
                if view_type == "FitAll":
                    view.fitAll()
                elif view_type == "Isometric":
                    view.viewIsometric()
                elif view_type == "Front":
                    view.viewFront()
                elif view_type == "Back":
                    view.viewRear()
                elif view_type == "Top":
                    view.viewTop()
                elif view_type == "Bottom":
                    view.viewBottom()
                elif view_type == "Left":
                    view.viewLeft()
                elif view_type == "Right":
                    view.viewRight()

                # Capture screenshot
                with private_scratch_directory(".freecad-mcp-screenshot-") as private_dir:
                    temp_path = os.path.join(private_dir, "screenshot.png")
                    view.saveImage(temp_path, {width}, {height}, "Current")
                    with open(temp_path, "rb") as f:
                        image_data = base64.b64encode(f.read()).decode("utf-8")

                _result_ = {{
                    "success": True,
                    "data": image_data,
                    "format": "png",
                    "width": {width},
                    "height": {height},
                }}
"""
        result = self._execute_via_queue(code, 30000)
        if result.get("success") and result.get("result"):
            return result["result"]
        return {"success": False, "error": result.get("error_message", "Unknown error")}


# Backwards compatibility
start = FreecadMCPPlugin
