"""Request-local operation state shared by MCP and the network adapters."""

import secrets
import time
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, ParamSpec
from uuid import uuid4

from freecad_mcp.bridge.base import DEFAULT_EXECUTION_TIMEOUT_MS, ExecutionResult

CODE_TOOLS = {"execute_python", "run_macro"}
_P = ParamSpec("_P")


@dataclass
class Operation:
    """One logical MCP call, possibly comprising multiple sequential RPCs."""

    owner: bytes
    instance_id: str
    tool: str
    operation_id: str = field(default_factory=lambda: str(uuid4()))
    state: str = "reserved"
    updated: float = field(default_factory=time.monotonic)
    dispatch: dict[str, Any] | None = None
    recovery: dict[str, Any] | None = None
    queue_timeout_ms: int | None = None
    wait_timeout_ms: int | None = None
    recovered: str | None = None
    dispatched: int = 0
    outcome: str | None = None
    retain_result: bool = False
    page_dispatch: dict[str, Any] | None = field(default=None, repr=False)
    page_complete: bool | None = None
    result_text: str | None = field(default=None, repr=False)
    truncated: bool = False

    def response_wait(self, default: float) -> float:
        """A separate client wait never changes the worker execution deadline."""
        return self.wait_timeout_ms / 1000 if self.wait_timeout_ms else default

    def begin_dispatch(
        self, execution_ms: int = DEFAULT_EXECUTION_TIMEOUT_MS
    ) -> dict[str, Any]:
        """Generate a private single-dispatch capability distinct from public IDs."""
        if self.outcome in {"cancelled", "unknown", "denied"}:
            raise RuntimeError("Operation cannot continue")
        self.dispatched += 1
        self.dispatch = {
            "instance_id": self.instance_id,
            "key": secrets.token_hex(32),
            "queue_timeout_ms": self.queue_timeout_ms or execution_ms,
        }
        if self.retain_result and self.tool in CODE_TOOLS:
            self.dispatch["retain_result"] = True
            self.page_dispatch = self.dispatch
        self.state = "queued" if self.dispatched == 1 else "running"
        return self.dispatch

    def finish(self, state: str) -> None:
        """Keep a private probe key only while execution remains uncertain."""
        self.state = self.outcome or state
        self.recovery = self.dispatch if self.state == "unknown" else None
        self.dispatch = None
        self.updated = time.monotonic()


current_operation: ContextVar[Operation | None] = ContextVar(
    "current_operation", default=None
)


def observe_execution(
    execute: Callable[_P, Awaitable[ExecutionResult]],
) -> Callable[_P, Coroutine[Any, Any, ExecutionResult]]:
    """Remember dispatch evidence before tools translate failures into MCP errors."""

    @wraps(execute)
    async def observed(*args: _P.args, **kwargs: _P.kwargs) -> ExecutionResult:
        op = current_operation.get()
        try:
            result = await execute(*args, **kwargs)
        except BaseException:
            # Even a handler that translates a transport exception cannot
            # establish whether the dispatch took effect.
            if op is not None and op.dispatch is not None:
                op.outcome = "unknown"
            raise
        if op is not None and op.outcome != "cancelled":
            op.state = "running"
            if not result.success:
                if result.error_traceback:
                    # User code can raise exceptions named like transport errors.
                    op.outcome = "failed"
                elif result.error_type == "ReviewDenied":
                    op.outcome = "denied"
                elif result.error_type in {"OperationCancelled", "BridgeStopped"}:
                    op.outcome = "cancelled" if op.dispatched == 1 else "unknown"
                elif result.error_type in {
                    "TimeoutError",
                    "ReviewExecutionUnknown",
                    "ConnectionError",
                    "RemoteDisconnected",
                    "BrokenPipeError",
                    "ConnectionResetError",
                    "ProtocolError",
                    "ResponseError",
                    "OSError",
                }:
                    op.outcome = "unknown"
                elif op.outcome is None:
                    op.outcome = "failed"
            if op.outcome != "unknown":
                op.dispatch = None
        return result

    return observed
