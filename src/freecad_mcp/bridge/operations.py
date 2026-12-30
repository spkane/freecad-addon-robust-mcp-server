"""Request-local operation state shared by MCP and the network adapters."""

import secrets
import time
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, ParamSpec
from uuid import uuid4

from freecad_mcp.bridge.base import ExecutionResult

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
    dispatch: dict[str, str] | None = None
    dispatched: int = 0
    outcome: str | None = None

    def begin_dispatch(self) -> dict[str, str]:
        """Generate a private single-dispatch capability distinct from public IDs."""
        if self.outcome in {"cancelled", "unknown", "denied"}:
            raise RuntimeError("Operation cannot continue")
        self.dispatched += 1
        self.dispatch = {"instance_id": self.instance_id, "key": secrets.token_hex(32)}
        self.state = "queued" if self.dispatched == 1 else "running"
        return self.dispatch

    def finish(self, state: str) -> None:
        """Forget dispatch authority and retain only the outcome."""
        self.dispatch = None
        self.state = self.outcome or state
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
        result = await execute(*args, **kwargs)
        if op is not None and op.outcome != "cancelled":
            op.dispatch = None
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
        return result

    return observed
