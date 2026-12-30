"""Socket bridge for FreeCAD communication via JSON-RPC.

This bridge communicates with FreeCAD using JSON-RPC over TCP sockets,
providing a modern, lightweight alternative to XML-RPC.

Based on learnings from competitive analysis:
- Simple socket-based approach (inspired by bonninr/freecad_mcp)
- Connection recovery mechanisms (from jango-blockchained)
- Automatic reconnection on connection loss
"""

import asyncio
import base64
import contextlib
import json
import time
import uuid
from collections.abc import Callable
from typing import Any

from freecad_mcp.bridge.authentication import request_proof_message
from freecad_mcp.bridge.base import (
    DEFAULT_EXECUTION_TIMEOUT_MS,
    ConnectionStatus,
    DocumentInfo,
    ExecutionResult,
    FreecadBridge,
    MacroInfo,
    ObjectInfo,
    ScreenshotResult,
    ViewAngle,
    WorkbenchInfo,
    resolve_execution_timeout_ms,
)
from freecad_mcp.bridge.console import (
    build_console_output_code,
    console_output_from_result,
)
from freecad_mcp.bridge.health import probe_status
from freecad_mcp.bridge.object_editing import build_object_edit_code
from freecad_mcp.bridge.object_inspection import build_object_inspection_code
from freecad_mcp.bridge.operations import current_operation, observe_execution
from freecad_mcp.bridge.screenshot import build_screenshot_code
from freecad_mcp.errors import BridgeFailure, BridgeStateError, failure_reason

DEFAULT_SOCKET_HOST = "localhost"
DEFAULT_SOCKET_PORT = 9876
DEFAULT_TIMEOUT = 30.0
EXECUTION_RESPONSE_GRACE_SECONDS = 1.0
# The bridge's lease is 300 seconds. Leave time for a commit to reach its queue.
REVIEW_DECISION_TIMEOUT_SECONDS = 295.0
REVIEW_POLL_INTERVAL_SECONDS = 0.25
# The workbench applies this limit to the complete newline-delimited envelope,
# including base64 expansion and the request proof.
MAX_SOCKET_REQUEST_BYTES = 64 * 1024
# Captured streams, result values, and error diagnostics can expand substantially
# when JSON escapes control characters. Bound the wire frame while allowing them.
MAX_SOCKET_RESPONSE_BYTES = 32 * 1024 * 1024


class JsonRpcError(Exception):
    """JSON-RPC error response."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        """Initialize JSON-RPC error.

        Args:
            code: Error code.
            message: Error message.
            data: Additional error data.
        """
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class RequestNotSentError(TimeoutError):
    """Request deadline expired before any write attempt to FreeCAD."""


class SocketBridge(FreecadBridge):
    """Bridge that communicates with FreeCAD via JSON-RPC over sockets.

    This bridge provides a lightweight, modern protocol for FreeCAD
    communication. It supports automatic reconnection and connection
    health monitoring.

    Attributes:
        host: Socket server hostname.
        port: Socket server port.
        timeout: Connection and request timeout in seconds.
    """

    def __init__(
        self,
        host: str = DEFAULT_SOCKET_HOST,
        port: int = DEFAULT_SOCKET_PORT,
        timeout: float = DEFAULT_TIMEOUT,
        auto_reconnect: bool = True,
        *,
        execution_timeout_ms: int = DEFAULT_EXECUTION_TIMEOUT_MS,
        client_id: str | None = None,
        signer: Callable[[bytes], bytes] | None = None,
    ) -> None:
        """Initialize the socket bridge.

        Args:
            host: Socket server hostname.
            port: Socket server port.
            timeout: Connection and request timeout in seconds.
            auto_reconnect: Whether to automatically reconnect on connection loss.
            execution_timeout_ms: Default execution timeout in milliseconds.
            client_id: Identity of the paired client.
            signer: Protected provider that signs request proof messages.
        """
        self._host = host
        self._port = port
        self._timeout = timeout
        self._execution_timeout_ms = resolve_execution_timeout_ms(
            execution_timeout_ms,
            DEFAULT_EXECUTION_TIMEOUT_MS,
        )
        self._auto_reconnect = auto_reconnect
        self._client_id = client_id
        self._signer = signer
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self.operation_instance: str | None = None
        self._connected = False
        self._lock = asyncio.Lock()
        self._reconnect_lock = asyncio.Lock()

    async def connect(self) -> None:
        """Establish connection to FreeCAD socket server.

        Raises:
            ConnectionError: If connection cannot be established.
        """
        try:
            await self._open_streams()
            await self.ping()
        except TimeoutError as e:
            await self.disconnect()
            msg = f"Connection to {self._host}:{self._port} timed out"
            raise ConnectionError(msg) from e
        except Exception as e:
            await self.disconnect()
            msg = f"Failed to connect to {self._host}:{self._port}: {e}"
            raise ConnectionError(msg) from e

    async def _open_streams(self) -> None:
        """Open socket streams without issuing a nested request."""
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(
                self._host, self._port, limit=MAX_SOCKET_RESPONSE_BYTES
            ),
            timeout=self._timeout,
        )
        self._connected = True

    async def disconnect(self) -> None:
        """Close connection to FreeCAD socket server."""
        writer = self._writer
        self._reader = None
        self._writer = None
        self._connected = False
        if writer:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def is_connected(self) -> bool:
        """Check if bridge is connected to FreeCAD."""
        if not self._connected or self._writer is None:
            return False

        try:
            await self.ping()
            return True
        except Exception:
            self._connected = False
            return False

    def _get_request_streams(
        self,
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Return the current request streams.

        Returns:
            The active reader and writer streams.

        Raises:
            ConnectionError: If the bridge is not currently connected.
        """
        if self._connected and self._writer is not None and self._reader is not None:
            if self._reader.at_eof() is True or self._writer.is_closing() is True:
                self._discard_request_streams(self._writer)
                raise ConnectionError("Socket connection has closed")
            return self._reader, self._writer

        msg = "Not connected to socket server"
        raise ConnectionError(msg)

    async def _reconnect_request_streams(self) -> None:
        """Replace missing request streams without holding the request lock.

        Raises:
            ConnectionError: If replacement streams cannot be established.
        """
        async with self._reconnect_lock:
            if (
                self._connected
                and self._writer is not None
                and self._reader is not None
            ):
                return

            await self.disconnect()
            try:
                await self._open_streams()
            except Exception as e:
                await self.disconnect()
                msg = "Not connected to socket server"
                raise ConnectionError(msg) from e

    async def _reconnect_before_deadline(self, deadline: float) -> None:
        """Reconnect while the caller's pre-send deadline remains.

        Args:
            deadline: Absolute event-loop time by which the request must be sent.

        Raises:
            TimeoutError: If the deadline expires during reconnection.
            ConnectionError: If reconnection fails.
        """
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError

        await asyncio.wait_for(
            self._reconnect_request_streams(),
            timeout=remaining,
        )

    async def _send_request_once(
        self,
        request: dict[str, Any],
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        response_timeout: float,
    ) -> Any:
        """Send one request over streams selected under the request lock.

        Args:
            request: JSON-RPC request payload.
            reader: Current response stream.
            writer: Current request stream.
            response_timeout: Response timeout in seconds.

        Returns:
            Result from the JSON-RPC response.

        Raises:
            ConnectionError: If the server closes the connection or returns
                invalid JSON.
            JsonRpcError: If the server returns an error response.
            TimeoutError: If the response deadline expires.
        """
        if self._client_id is None or self._signer is None:
            raise ConnectionError("A paired client and protected signer are required")
        try:
            async with asyncio.timeout(response_timeout):
                writer.write(b'{"type":"challenge"}\n')
                await writer.drain()
                challenge_data = await self._read_response_line(reader, writer)
                try:
                    challenge_response = json.loads(challenge_data)
                    challenge = challenge_response["challenge"]
                    body = json.dumps(request).encode("utf-8")
                    message = request_proof_message(
                        self._client_id, challenge, "socket", body
                    )
                except (ValueError, KeyError, TypeError, UnicodeDecodeError) as e:
                    raise ConnectionError(
                        "Bridge did not provide a valid challenge"
                    ) from e
                proof = await asyncio.to_thread(self._signer, message)
                if not isinstance(proof, bytes) or not proof or len(proof) > 8192:
                    raise ConnectionError("Bridge signer returned an invalid proof")
                envelope = {
                    "client": self._client_id,
                    "challenge": challenge,
                    "body": base64.b64encode(body).decode("ascii"),
                    "proof": base64.b64encode(proof).decode("ascii"),
                }
                frame = json.dumps(envelope).encode("utf-8") + b"\n"
                if len(frame) > MAX_SOCKET_REQUEST_BYTES:
                    raise JsonRpcError(
                        -32600,
                        "Request exceeds the socket frame limit after encoding; "
                        "no execution request was sent",
                    )
                writer.write(frame)
                await writer.drain()
                response_data = await self._read_response_line(reader, writer)
        except (TimeoutError, asyncio.CancelledError):
            self._discard_request_streams(writer)
            raise

        if not response_data:
            if self._writer is writer:
                self._connected = False
            msg = "Connection closed by server"
            raise ConnectionError(msg)

        try:
            response = json.loads(response_data.decode("utf-8"))
        except json.JSONDecodeError as e:
            msg = f"Invalid JSON response: {e}"
            raise ConnectionError(msg) from e

        if "error" in response:
            error = response["error"]
            if not isinstance(error, dict):
                raise ConnectionError("Bridge rejected authentication")
            raise JsonRpcError(
                code=error.get("code", -1),
                message=error.get("message", "Unknown error"),
                data=error.get("data"),
            )

        return response.get("result")

    async def _read_response_line(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> bytes:
        """Read a bounded response and discard an oversized stream."""
        try:
            return await reader.readline()
        except ValueError as e:
            self._discard_request_streams(writer)
            raise ConnectionError("Bridge response exceeds the socket limit") from e

    def _discard_request_streams(self, writer: asyncio.StreamWriter) -> None:
        """Close and clear a failed stream pair.

        Args:
            writer: Writer associated with the failed request.
        """
        writer.close()
        if self._writer is writer:
            self._reader = None
            self._writer = None
            self._connected = False

    async def _acquire_request_lock(self, deadline: float) -> None:
        """Acquire the request lock before an absolute send deadline.

        Args:
            deadline: Absolute event-loop time by which the lock must be acquired.

        Raises:
            TimeoutError: If the deadline expires while waiting for the lock.
        """
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError
        await asyncio.wait_for(self._lock.acquire(), timeout=remaining)

    @staticmethod
    def _connection_failure_message(
        error: ConnectionError | ConnectionResetError | BrokenPipeError,
    ) -> str:
        """Return the public message for a recoverable connection failure."""
        if isinstance(error, (ConnectionResetError, BrokenPipeError)):
            return f"Connection lost: {error}"
        return "Not connected to socket server"

    async def _recover_request_connection(
        self,
        error: ConnectionError | ConnectionResetError | BrokenPipeError,
        deadline: float,
    ) -> None:
        """Recover a request connection outside the request lock.

        Args:
            error: Failure that required reconnection.
            deadline: Absolute event-loop time by which the request must be sent.

        Raises:
            ConnectionError: If reconnection is disabled or fails.
            TimeoutError: If the request deadline expires during reconnection.
        """
        message = self._connection_failure_message(error)
        if not self._auto_reconnect:
            raise ConnectionError(message) from error

        try:
            await self._reconnect_before_deadline(deadline)
        except ConnectionError as e:
            raise ConnectionError(message) from e

    @staticmethod
    def _request_deadline_error(request_may_have_been_sent: bool) -> TimeoutError:
        """Classify a pre-send deadline based on earlier write attempts.

        Args:
            request_may_have_been_sent: Whether this logical request has already
                reached a stream write attempt.

        Returns:
            A conservative timeout when an earlier attempt may have reached
            FreeCAD, otherwise a definitive request-not-sent timeout.
        """
        if request_may_have_been_sent:
            return TimeoutError()
        return RequestNotSentError()

    async def _send_request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        response_timeout: float | None = None,
        request_timeout: float | None = None,
    ) -> Any:
        """Send a JSON-RPC request and wait for response.

        Args:
            method: Method name to call.
            params: Method parameters.
            response_timeout: Optional response timeout in seconds. The bridge
                connection timeout applies when omitted.
            request_timeout: Optional deadline in seconds for acquiring the
                request lock and sending the request. The bridge connection
                timeout applies when omitted.

        Returns:
            Result from the JSON-RPC response.

        Raises:
            ConnectionError: If not connected.
            JsonRpcError: If server returns an error.
            TimeoutError: If the request or response deadline expires.
        """
        request_id = str(uuid.uuid4())
        request = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }
        response_deadline = (
            self._timeout if response_timeout is None else response_timeout
        )
        send_deadline = asyncio.get_running_loop().time() + (
            self._timeout if request_timeout is None else request_timeout
        )
        request_may_have_been_sent = False

        while True:
            try:
                await self._acquire_request_lock(send_deadline)
            except TimeoutError as e:
                raise self._request_deadline_error(request_may_have_been_sent) from e

            recovery_error: ConnectionError | ConnectionResetError | BrokenPipeError
            try:
                if asyncio.get_running_loop().time() >= send_deadline:
                    raise self._request_deadline_error(request_may_have_been_sent)

                try:
                    reader, writer = self._get_request_streams()
                except ConnectionError as e:
                    recovery_error = e
                else:
                    request_may_have_been_sent = True
                    try:
                        return await self._send_request_once(
                            request,
                            reader,
                            writer,
                            response_deadline,
                        )
                    except (ConnectionResetError, BrokenPipeError) as e:
                        self._discard_request_streams(writer)
                        raise ConnectionError(
                            "Connection lost during request; execution may have occurred"
                        ) from e
            finally:
                self._lock.release()

            try:
                await self._recover_request_connection(recovery_error, send_deadline)
            except TimeoutError as e:
                raise self._request_deadline_error(request_may_have_been_sent) from e

    async def ping(self) -> float:
        """Ping FreeCAD to check connection and measure latency.

        Returns:
            Round-trip time in milliseconds.

        Raises:
            ConnectionError: If not connected.
        """
        start = time.perf_counter()
        await self._send_request("ping")
        return (time.perf_counter() - start) * 1000

    async def inspect_dispatch(self, dispatch: dict[str, Any], cancel: bool) -> str:
        """Check or cancel a queued dispatch without waiting for the ordinary call."""
        return await self._probe_health(2.0, dispatch, cancel)

    async def read_dispatch(
        self, dispatch: dict[str, Any], stream: str, offset: int, limit: int
    ) -> dict[str, Any]:
        """Read a page on an independent authenticated connection."""
        return await self._probe_health(2.0, dispatch, page=(stream, offset, limit))

    async def _probe_health(
        self,
        budget: float,
        dispatch: dict[str, Any] | None = None,
        cancel: bool = False,
        page: tuple[str, int, int] | None = None,
    ) -> Any:
        """Use a short-lived stream so a probe cannot consume an execution reply."""
        reader, writer = await asyncio.open_connection(
            self._host, self._port, limit=MAX_SOCKET_RESPONSE_BYTES
        )
        try:
            request: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": str(uuid.uuid4()),
                "method": "ping",
            }
            if page is not None:
                stream, offset, limit = page
                request.update(
                    method="read_dispatch",
                    params={
                        "dispatch": dispatch,
                        "stream": stream,
                        "offset": offset,
                        "limit": limit,
                    },
                )
            elif dispatch is not None:
                request.update(
                    method="inspect_dispatch",
                    params={"dispatch": dispatch, "cancel": cancel},
                )
            return await self._send_request_once(request, reader, writer, budget)
        finally:
            writer.close()

    async def get_status(self) -> ConnectionStatus:
        """Probe the configured listener even if the ordinary stream went stale."""
        status = await probe_status("socket", self._probe_health, self._timeout)
        if status.connected:
            self.operation_instance = (
                status.health["instance_id"]
                if status.health and status.health.get("operation_tracking")
                else None
            )
        return status

    # =========================================================================
    # Code Execution
    # =========================================================================

    async def execute_reviewed_python(
        self, code: str, timeout_ms: int | None = None
    ) -> ExecutionResult:
        """Review and execute code over one non-reconnecting socket session.

        A dedicated connection keeps concurrent bridge requests independent.
        Once commit is sent, loss of a response is reported as ambiguous and
        the request is never replayed.
        """
        return await self._execute_reviewed_request(
            "review_begin", {"code": code}, timeout_ms
        )

    async def execute_reviewed_macro(
        self, macro_name: str, args: dict[str, Any] | None = None
    ) -> ExecutionResult:
        """Request review of a snapshot captured by the FreeCAD bridge."""
        return await self._execute_reviewed_request(
            "review_begin_macro", {"macro_name": macro_name, "args": args or {}}, None
        )

    async def capture_review_document(
        self, name: str | None, *, require_saved_path: bool = False
    ) -> dict[str, str] | None:
        """Select and reserve the exact document on FreeCAD's GUI thread."""
        timeout_ms = resolve_execution_timeout_ms(None, self._execution_timeout_ms)
        try:
            result = await self._send_request(
                "capture_review_document",
                {
                    "name": name,
                    "require_saved_path": require_saved_path,
                    "timeout_ms": timeout_ms,
                },
                response_timeout=timeout_ms / 1000 + EXECUTION_RESPONSE_GRACE_SECONDS,
                request_timeout=timeout_ms / 1000,
            )
        except JsonRpcError as exc:
            if exc.code == -32601:
                raise BridgeStateError(
                    "ReviewUnavailable: update the FreeCAD workbench to a "
                    "version compatible with this server"
                ) from exc
            raise BridgeStateError(
                "ReviewUnavailable: unable to reserve document"
            ) from exc
        except (TimeoutError, ConnectionError) as exc:
            raise BridgeStateError(
                "ReviewUnavailable: check the FreeCAD bridge connection. "
                "The file operation was not started."
            ) from exc
        if not isinstance(result, dict) or not result.get("success"):
            raise BridgeStateError("ReviewUnavailable: unable to reserve document")
        selected = result.get("result")
        if selected is None:
            return None
        if not isinstance(selected, dict) or any(
            not isinstance(selected.get(key), str) for key in ("name", "path", "token")
        ):
            raise BridgeStateError("ReviewUnavailable: invalid document reservation")
        return selected

    async def release_review_document(self, token: str) -> None:
        """Best-effort release of a document reservation that was not claimed."""
        from freecad_mcp.bridge.file_review import file_review_target

        target = file_review_target.set(None)
        # Best-effort cleanup must survive denial and never change the outcome.
        operation = current_operation.set(None)
        try:
            await self.execute_python(f"_robust_mcp_release_document({token!r})")
        finally:
            current_operation.reset(operation)
            file_review_target.reset(target)

    async def execute_reviewed_file(
        self,
        code: str,
        path: str,
        action: str,
        kind: str,
        timeout_ms: int | None = None,
    ) -> ExecutionResult:
        """Review one generated operation and its file target in FreeCAD."""
        from freecad_mcp.bridge.file_review import (
            file_review_document,
            file_review_document_token,
        )

        params = {"code": code, "path": path, "action": action, "kind": kind}
        document_name = file_review_document.get()
        if document_name is not None:
            document_token = file_review_document_token.get()
            if document_token is None:
                raise BridgeStateError(
                    "ReviewUnavailable: document reservation missing"
                )
            params["document_name"] = document_name
            params["document_token"] = document_token
        return await self._execute_reviewed_request(
            "review_begin_file", params, timeout_ms
        )

    @observe_execution
    async def _execute_reviewed_request(  # noqa: PLR0912
        self, begin_method: str, params: dict[str, Any], timeout_ms: int | None
    ) -> ExecutionResult:
        """Run the shared single-use review protocol without replay on failure."""
        started = time.perf_counter()
        writer: asyncio.StreamWriter | None = None
        committed = False
        denied = False
        try:
            execution_timeout = (
                resolve_execution_timeout_ms(timeout_ms, self._execution_timeout_ms)
                / 1000
            )
            reader, stream_writer = await asyncio.wait_for(
                asyncio.open_connection(
                    self._host, self._port, limit=MAX_SOCKET_RESPONSE_BYTES
                ),
                timeout=self._timeout,
            )
            writer = stream_writer

            async def request(method: str, params: dict[str, Any]) -> dict[str, Any]:
                response = await self._send_request_once(
                    {
                        "jsonrpc": "2.0",
                        "id": str(uuid.uuid4()),
                        "method": method,
                        "params": params,
                    },
                    reader,
                    stream_writer,
                    self._timeout,
                )
                if not isinstance(response, dict):
                    raise ValueError("Bridge returned an invalid review response")
                return response

            async with asyncio.timeout(REVIEW_DECISION_TIMEOUT_SECONDS):
                response = await request(begin_method, params)
                review_id = response["review_id"]
                if type(review_id) is not str or not 1 <= len(review_id) <= 64:
                    raise ValueError("Bridge returned an invalid review identifier")
                op = current_operation.get()
                if op is not None:
                    op.state = "awaiting_approval"
                while True:
                    response = await request("review_status", {"review_id": review_id})
                    state = response.get("state")
                    if state == "approved":
                        break
                    if state != "pending":
                        denied = state == "denied"
                        raise ValueError(f"Local review ended: {state}")
                    await asyncio.sleep(REVIEW_POLL_INTERVAL_SECONDS)

                commit_params: dict[str, Any] = {"review_id": review_id}
                method = "review_commit"
                if op is not None:
                    method = "review_commit_tracked"
                    commit_params["dispatch"] = op.begin_dispatch(
                        round(execution_timeout * 1000)
                    )
                    execution_timeout = op.response_wait(execution_timeout)
                # Only definite pre-admission rejections are safe to classify.
                committed = True
                try:
                    response = await request(method, commit_params)
                except JsonRpcError as exc:
                    if op is not None and exc.code in (-32601, -32602):
                        committed = False
                        await self.get_status()
                    raise
                if response.get("scheduled") is not True:
                    committed = False
                    raise ValueError("Local review could not be committed")

            async with asyncio.timeout(execution_timeout):
                while True:
                    response = await request("review_result", {"review_id": review_id})
                    result = response.get("result")
                    if result is not None:
                        if (
                            not isinstance(result, dict)
                            or type(result.get("success")) is not bool
                        ):
                            raise ValueError(
                                "Bridge returned an invalid execution result"
                            )
                        reported_time = result.get("execution_time_ms")
                        execution_time = (
                            float(reported_time)
                            if isinstance(reported_time, (int, float))
                            and not isinstance(reported_time, bool)
                            and 0 <= reported_time < float("inf")
                            else (time.perf_counter() - started) * 1000
                        )
                        return ExecutionResult(
                            success=result["success"],
                            result=result.get("result"),
                            stdout=result.get("stdout", ""),
                            stderr=result.get("stderr")
                            or result.get("error_message", ""),
                            execution_time_ms=execution_time,
                            error_type=result.get("error_type"),
                            error_traceback=result.get("error_traceback"),
                            error_message=result.get("error_message"),
                        )
                    status = await request("review_status", {"review_id": review_id})
                    state = status.get("state")
                    if state in ("expired", "denied"):
                        committed = False
                        denied = state == "denied"
                        raise ValueError("Local review ended before execution")
                    if state == "unavailable":
                        raise ValueError("Local review result is no longer available")
                    await asyncio.sleep(REVIEW_POLL_INTERVAL_SECONDS)
        except (
            TimeoutError,
            ConnectionError,
            OSError,
            JsonRpcError,
            ValueError,
            KeyError,
            TypeError,
        ) as error:
            message = str(error) or type(error).__name__
            if committed:
                message += "; execution may already be running and was not retried"
            return ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr=message,
                execution_time_ms=(time.perf_counter() - started) * 1000,
                error_type="ReviewDenied"
                if denied
                else "ReviewExecutionUnknown"
                if committed
                else "ReviewUnavailable",
            )
        finally:
            if writer is not None:
                writer.close()
                with contextlib.suppress(Exception):
                    await writer.wait_closed()

    @observe_execution
    async def execute_python(  # noqa: PLR0911
        self,
        code: str,
        timeout_ms: int | None = None,
    ) -> ExecutionResult:
        """Execute Python code in FreeCAD context via socket.

        Args:
            code: Python code to execute.
            timeout_ms: Optional per-call timeout in milliseconds. The configured
                bridge default applies when omitted.

        Returns:
            ExecutionResult with execution outcome.
        """
        from freecad_mcp.bridge.file_review import (
            ensure_review_result,
            file_review_target,
        )
        from freecad_mcp.config import get_config

        target = file_review_target.get()
        if target is not None and not get_config().allow_unreviewed_file_operations:
            return ensure_review_result(
                await self.execute_reviewed_file(code, *target, timeout_ms=timeout_ms)
            )
        try:
            effective_timeout_ms = resolve_execution_timeout_ms(
                timeout_ms,
                self._execution_timeout_ms,
            )
        except ValueError as e:
            return ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr=str(e),
                execution_time_ms=0,
                error_type="ValueError",
                error_message=str(e),
            )

        start = time.perf_counter()

        try:
            op = current_operation.get()
            params: dict[str, Any] = {"code": code, "timeout_ms": effective_timeout_ms}
            response_wait = (
                effective_timeout_ms / 1000 + EXECUTION_RESPONSE_GRACE_SECONDS
            )
            if op is not None:
                params["dispatch"] = op.begin_dispatch(effective_timeout_ms)
                response_wait = op.response_wait(response_wait)
            result = await self._send_request(
                "execute_tracked" if op is not None else "execute",
                params,
                response_timeout=response_wait,
                request_timeout=effective_timeout_ms / 1000,
            )
            elapsed = (time.perf_counter() - start) * 1000

            if isinstance(result, dict):
                return ExecutionResult(
                    success=result.get("success", False),
                    result=result.get("result"),
                    stdout=result.get("stdout", ""),
                    stderr=(result.get("stderr") or result.get("error_message", "")),
                    execution_time_ms=elapsed,
                    error_type=result.get("error_type"),
                    error_traceback=result.get("error_traceback"),
                    error_message=result.get("error_message"),
                )
            else:
                return ExecutionResult(
                    success=True,
                    result=result,
                    stdout="",
                    stderr="",
                    execution_time_ms=elapsed,
                )

        except TimeoutError as e:
            if isinstance(e, RequestNotSentError):
                error_message = (
                    f"Execution request expired after {effective_timeout_ms}ms "
                    "before being sent; code was not executed"
                )
                error_type = "RequestNotSentError"
            else:
                error_message = (
                    f"Execution response timed out after {effective_timeout_ms}ms; "
                    "code already running in FreeCAD may continue"
                )
                error_type = "TimeoutError"
            return ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr=error_message,
                execution_time_ms=float(effective_timeout_ms),
                error_type=error_type,
            )
        except JsonRpcError as e:
            if op is not None and e.code in (-32601, -32602):
                # Refresh a stale generation for future calls. Never replay this one.
                await self.get_status()
            elapsed = (time.perf_counter() - start) * 1000
            return ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr=e.message,
                execution_time_ms=elapsed,
                error_type="JsonRpcError",
            )
        except ConnectionError as e:
            return ExecutionResult(
                success=False,
                result=None,
                stdout="",
                stderr=str(e),
                execution_time_ms=0,
                error_type="ConnectionError",
            )

    # =========================================================================
    # Document Management
    # =========================================================================

    async def get_documents(self) -> list[DocumentInfo]:
        """Get list of open documents."""
        result = await self.execute_python(
            """
_result_ = []
for doc in FreeCAD.listDocuments().values():
    _result_.append({
        "name": doc.Name,
        "label": doc.Label,
        "path": doc.FileName or None,
        "objects": [obj.Name for obj in doc.Objects],
        "is_modified": doc.Modified if hasattr(doc, "Modified") else False,
        "active_object": doc.ActiveObject.Name if doc.ActiveObject else None,
    })
"""
        )

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to list documents"))
        if result.result:
            return [DocumentInfo(**doc) for doc in result.result]
        return []

    async def get_active_document(self) -> DocumentInfo | None:
        """Get the active document."""
        result = await self.execute_python(
            """
doc = FreeCAD.ActiveDocument
if doc:
    _result_ = {
        "name": doc.Name,
        "label": doc.Label,
        "path": doc.FileName or None,
        "objects": [obj.Name for obj in doc.Objects],
        "is_modified": doc.Modified if hasattr(doc, "Modified") else False,
        "active_object": doc.ActiveObject.Name if doc.ActiveObject else None,
    }
else:
    _result_ = None
"""
        )

        if not result.success:
            raise BridgeStateError(
                failure_reason(result, "Active document lookup failed")
            )
        if result.result:
            return DocumentInfo(**result.result)
        return None

    async def create_document(
        self, name: str, label: str | None = None
    ) -> DocumentInfo:
        """Create a new document."""
        label = label or name
        result = await self.execute_python(
            f"""
doc = FreeCAD.newDocument({name!r})
doc.Label = {label!r}
_result_ = {{
    "name": doc.Name,
    "label": doc.Label,
    "path": doc.FileName or None,
    "objects": [],
    "is_modified": False,
}}
"""
        )

        if result.success and result.result:
            return DocumentInfo(**result.result)

        raise BridgeFailure(failure_reason(result, "Failed to create document"))

    async def open_document(self, path: str) -> DocumentInfo:
        """Open an existing document."""
        result = await self.execute_python(
            f"""
import os
if not os.path.exists({path!r}):
    raise FileNotFoundError("File not found: " + repr({path!r}))

doc = FreeCAD.openDocument({path!r})
_result_ = {{
    "name": doc.Name,
    "label": doc.Label,
    "path": doc.FileName or None,
    "objects": [obj.Name for obj in doc.Objects],
    "is_modified": doc.Modified if hasattr(doc, "Modified") else False,
}}
"""
        )

        if result.success and result.result:
            return DocumentInfo(**result.result)

        if "FileNotFoundError" in (result.error_type or ""):
            raise FileNotFoundError(result.stderr)

        raise BridgeFailure(failure_reason(result, "Failed to open document"))

    async def save_document(
        self,
        doc_name: str | None = None,
        path: str | None = None,
    ) -> str:
        """Save a document."""
        code = f"""
doc = FreeCAD.ActiveDocument if {doc_name!r} is None else FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("No active document" if {doc_name!r} is None else "Document not found: " + repr({doc_name!r}))

save_path = {path!r} or doc.FileName
if not save_path:
    raise ValueError("No path specified for new document")

doc.saveAs(save_path)
_result_ = save_path
"""
        result = await self.execute_python(code)

        if result.success and result.result:
            return result.result

        raise BridgeFailure(failure_reason(result, "Failed to save document"))

    async def close_document(self, doc_name: str | None = None) -> None:
        """Close a document."""
        code = f"""
doc_name = {doc_name!r}
if doc_name is None:
    doc = FreeCAD.ActiveDocument
    if doc:
        doc_name = doc.Name
    else:
        raise ValueError("No active document")

FreeCAD.closeDocument(doc_name)
_result_ = True
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to close document"))

    # =========================================================================
    # Object Management
    # =========================================================================

    async def get_objects(self, doc_name: str | None = None) -> list[ObjectInfo]:
        """Get all objects in a document."""
        code = f"""
doc = FreeCAD.ActiveDocument if {doc_name!r} is None else FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("No document found")

objects = []
for obj in doc.Objects:
    obj_info = {{
        "name": obj.Name,
        "label": obj.Label,
        "type_id": obj.TypeId,
        "visibility": obj.ViewObject.Visibility if hasattr(obj, "ViewObject") and obj.ViewObject else True,
        "children": [c.Name for c in obj.OutList] if hasattr(obj, "OutList") else [],
        "parents": [p.Name for p in obj.InList] if hasattr(obj, "InList") else [],
    }}
    objects.append(obj_info)

_result_ = objects
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to list objects"))
        if result.result:
            return [ObjectInfo(**obj) for obj in result.result]
        return []

    async def get_object(
        self,
        obj_name: str,
        doc_name: str | None = None,
        *,
        include_properties: bool = True,
        include_shape: bool = True,
    ) -> ObjectInfo:
        """Get detailed object information."""
        code = build_object_inspection_code(
            obj_name,
            doc_name,
            include_properties=include_properties,
            include_shape=include_shape,
        )
        result = await self.execute_python(code)

        if result.success and result.result:
            return ObjectInfo(**result.result)

        raise BridgeFailure(failure_reason(result, "Failed to get object"))

    async def create_object(
        self,
        type_id: str,
        name: str | None = None,
        properties: dict[str, Any] | None = None,
        doc_name: str | None = None,
    ) -> ObjectInfo:
        """Create a new object."""
        properties = properties or {}
        code = f"""
doc = FreeCAD.ActiveDocument if {doc_name!r} is None else FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("No document found")

obj = doc.addObject({type_id!r}, {name!r} or "")

# Set properties
for prop_name, prop_val in {properties!r}.items():
    if hasattr(obj, prop_name):
        setattr(obj, prop_name, prop_val)

doc.recompute()

_result_ = {{
    "name": obj.Name,
    "label": obj.Label,
    "type_id": obj.TypeId,
    "visibility": True,
    "children": [c.Name for c in obj.OutList] if hasattr(obj, "OutList") else [],
    "parents": [p.Name for p in obj.InList] if hasattr(obj, "InList") else [],
}}
"""
        result = await self.execute_python(code)

        if result.success and result.result:
            return ObjectInfo(**result.result)

        raise BridgeFailure(failure_reason(result, "Failed to create object"))

    async def edit_object(
        self,
        obj_name: str,
        properties: dict[str, Any],
        doc_name: str | None = None,
    ) -> ObjectInfo:
        """Edit object properties."""
        code = build_object_edit_code(obj_name, properties, doc_name)
        result = await self.execute_python(code)

        if result.success and result.result:
            return ObjectInfo(**result.result)

        raise BridgeFailure(failure_reason(result, "Failed to edit object"))

    async def delete_object(
        self,
        obj_name: str,
        doc_name: str | None = None,
    ) -> None:
        """Delete an object."""
        code = f"""
doc = FreeCAD.ActiveDocument if {doc_name!r} is None else FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("No document found")

obj = doc.getObject({obj_name!r})
if obj is None:
    raise ValueError("Object not found: " + repr({obj_name!r}))

doc.removeObject({obj_name!r})
_result_ = True
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to delete object"))

    # =========================================================================
    # View and Screenshot
    # =========================================================================

    async def get_screenshot(
        self,
        view_angle: ViewAngle | None = None,
        width: int = 800,
        height: int = 600,
        doc_name: str | None = None,
    ) -> ScreenshotResult:
        """Capture a screenshot of the 3D view via socket."""
        view_angle_str = view_angle.value if view_angle else "Isometric"
        code = build_screenshot_code(doc_name, view_angle_str, width, height)
        result = await self.execute_python(code)

        if result.success and result.result:
            return ScreenshotResult(
                success=True,
                data=result.result["data"],
                format=result.result["format"],
                width=result.result["width"],
                height=result.result["height"],
                view_angle=view_angle,
            )

        return ScreenshotResult(
            success=False,
            error=failure_reason(result, "Failed to capture screenshot"),
            width=width,
            height=height,
            view_angle=view_angle,
        )

    async def set_view(
        self,
        view_angle: ViewAngle,
        doc_name: str | None = None,
    ) -> None:
        """Set the 3D view angle."""
        view_angle_str = view_angle.value
        code = f"""
doc = FreeCAD.ActiveDocument if {doc_name!r} is None else FreeCAD.getDocument({doc_name!r})
if doc is None:
    raise ValueError("No document found")

if not FreeCAD.GuiUp:
    _result_ = True
else:
    view = FreeCADGui.ActiveDocument.ActiveView
    if view is None:
        raise ValueError("No active view")

    view_type = {view_angle_str!r}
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

    _result_ = True
"""
        result = await self.execute_python(code)
        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to set view"))

    # =========================================================================
    # Macros
    # =========================================================================

    async def get_macros(self) -> list[MacroInfo]:
        """Get list of available macros."""
        code = """
import os

macro_paths = []

user_path = FreeCAD.getUserMacroDir(True)
if os.path.exists(user_path):
    macro_paths.append(("user", user_path))

system_path = FreeCAD.getResourceDir() + "Macro"
if os.path.exists(system_path):
    macro_paths.append(("system", system_path))

macros = []
for source, path in macro_paths:
    for filename in os.listdir(path):
        if filename.endswith(".FCMacro"):
            macro_file = os.path.join(path, filename)
            description = ""
            try:
                with open(macro_file, "r") as f:
                    for line in f:
                        if line.startswith("#"):
                            desc = line.lstrip("#").strip()
                            if desc and not desc.startswith("!") and not desc.startswith("-*-"):
                                description = desc
                                break
            except Exception:
                pass

            macros.append({
                "name": filename[:-8],
                "path": macro_file,
                "description": description,
                "is_system": source == "system",
            })

_result_ = macros
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to list macros"))
        if result.result:
            return [MacroInfo(**m) for m in result.result]
        return []

    async def run_macro(
        self,
        macro_name: str,
        args: dict[str, Any] | None = None,
    ) -> ExecutionResult:
        """Run a macro by name."""
        args = args or {}
        code = f"""
import os

macro_name = {macro_name!r}
macro_file = None

user_path = FreeCAD.getUserMacroDir(True)
user_macro = os.path.join(user_path, macro_name + ".FCMacro")
if os.path.exists(user_macro):
    macro_file = user_macro

if not macro_file:
    system_path = FreeCAD.getResourceDir() + "Macro"
    system_macro = os.path.join(system_path, macro_name + ".FCMacro")
    if os.path.exists(system_macro):
        macro_file = system_macro

if not macro_file:
    raise FileNotFoundError(f"Macro not found: {{macro_name}}")

args = {args!r}
for k, v in args.items():
    exec(f"{{k}} = {{v!r}}")

with open(macro_file, "r") as f:
    macro_code = f.read()

exec(macro_code)
_result_ = True
"""
        return await self.execute_python(code)

    async def create_macro(
        self,
        name: str,
        code: str,
        description: str = "",
    ) -> MacroInfo:
        """Create a new macro."""
        create_code = f"""
import os

macro_file = globals().get("_robust_mcp_reviewed_file_path") or os.path.join(FreeCAD.getUserMacroDir(True), {name!r} + ".FCMacro")
os.makedirs(os.path.dirname(macro_file), exist_ok=True)

header = ""
if {description!r}:
    header = "".join("# " + line + "\\n" for line in {description!r}.splitlines()) + "\\n"

full_code = header + "# -*- coding: utf-8 -*-\\n# FreeCAD Macro: " + " ".join({name!r}.splitlines()) + '''
# Created via MCP Bridge

import FreeCAD
import FreeCADGui

''' + {code!r}

with open(macro_file, "w") as f:
    f.write(full_code)

_result_ = {{
    "name": {name!r},
    "path": macro_file,
    "description": {description!r},
    "is_system": False,
}}
"""
        result = await self.execute_python(create_code)

        if result.success and result.result:
            return MacroInfo(**result.result)

        raise BridgeFailure(failure_reason(result, "Failed to create macro"))

    # =========================================================================
    # Workbenches
    # =========================================================================

    async def get_workbenches(self) -> list[WorkbenchInfo]:
        """Get list of available workbenches."""
        code = """
workbenches = []
active_wb = FreeCADGui.activeWorkbench() if FreeCAD.GuiUp else None
active_name = active_wb.__class__.__name__ if active_wb else None

if FreeCAD.GuiUp:
    for name in FreeCADGui.listWorkbenches():
        wb = FreeCADGui.getWorkbench(name)
        workbenches.append({
            "name": name,
            "label": wb.MenuText if hasattr(wb, "MenuText") else name,
            "icon": wb.Icon if hasattr(wb, "Icon") else "",
            "is_active": name == active_name,
        })
else:
    common = ["StartWorkbench", "PartWorkbench", "PartDesignWorkbench",
              "DraftWorkbench", "SketcherWorkbench", "MeshWorkbench"]
    for name in common:
        workbenches.append({
            "name": name,
            "label": name.replace("Workbench", ""),
            "icon": "",
            "is_active": False,
        })

_result_ = workbenches
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to list workbenches"))
        if result.result:
            return [WorkbenchInfo(**wb) for wb in result.result]
        return []

    async def activate_workbench(self, workbench_name: str) -> None:
        """Activate a workbench."""
        code = f"""
if FreeCAD.GuiUp:
    try:
        FreeCADGui.activateWorkbench({workbench_name!r})
        _result_ = True
    except Exception as e:
        raise ValueError(f"Failed to activate workbench: {{e}}")
else:
    _result_ = True
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeFailure(failure_reason(result, "Failed to activate workbench"))

    # =========================================================================
    # Version and Environment
    # =========================================================================

    async def get_freecad_version(self) -> dict[str, Any]:
        """Get FreeCAD version information."""
        code = """
import sys
_result_ = {
    "version": ".".join(str(x) for x in FreeCAD.Version()[:3]),
    "version_tuple": FreeCAD.Version()[:3],
    "build_date": FreeCAD.Version()[3] if len(FreeCAD.Version()) > 3 else "unknown",
    "python_version": sys.version,
    "gui_available": FreeCAD.GuiUp,
}
"""
        result = await self.execute_python(code)

        if not result.success:
            raise BridgeStateError(
                failure_reason(result, "Failed to get FreeCAD version")
            )
        if result.result:
            return result.result

        return {
            "version": "unknown",
            "version_tuple": [],
            "build_date": "unknown",
            "python_version": "",
            "gui_available": False,
        }

    async def is_gui_available(self) -> bool:
        """Check if FreeCAD GUI is available."""
        result = await self.execute_python("_result_ = FreeCAD.GuiUp")
        if not result.success:
            raise BridgeStateError(
                failure_reason(result, "Failed to check GUI availability")
            )
        return bool(result.result)

    # =========================================================================
    # Console
    # =========================================================================

    async def get_console_output(self, lines: int = 100) -> list[str]:
        """Get recent Report view output or report that capture is unavailable."""
        result = await self.execute_python(build_console_output_code(lines))
        return console_output_from_result(result)
