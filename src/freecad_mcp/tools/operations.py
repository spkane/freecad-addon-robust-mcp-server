"""Track logical MCP tool calls separately from connection-bound FreeCAD reviews."""

import asyncio
import hashlib
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext

from freecad_mcp.bridge.operations import Operation, current_operation
from freecad_mcp.config import TransportType, get_config
from freecad_mcp.errors import ToolFailure

OPERATION_META = "freecad-mcp.org/operationId"
_CONTROL = {
    "prepare_operation",
    "get_operation_status",
    "cancel_operation",
    "get_connection_status",
    "get_mcp_server_environment",
}
_ACTIVE = {"queued", "running", "awaiting_approval"}
_RETENTION = 300
_CAPACITY = 512
_owner: ContextVar[bytes | None] = ContextVar("operation_owner", default=None)


def _caller(ctx: ServerRequestContext[Any], stdio_owner: bytes) -> bytes | None:
    """A stdio process serves one caller. Shared HTTP requires independent proof."""
    if ctx.request is None:
        return stdio_owner if get_config().transport == TransportType.STDIO else None
    keys = ctx.request.headers.getlist("x-freecad-operation-key")
    if len(keys) != 1 or not re.fullmatch("[0-9a-f]{64}", keys[0]):
        return None
    return hashlib.sha256(keys[0].encode("ascii")).digest()


def _outcome(reply: Any) -> str:
    """Account for tool-level failures even on successful MCP exchanges."""
    if not isinstance(reply, dict):
        return "unknown"
    value = reply.get("structuredContent")
    if reply.get("isError") or (
        isinstance(value, dict)
        and (value.get("success") is False or value.get("committed") is False)
    ):
        return "failed"
    return "succeeded"


class Operations:
    """Bounded, event-loop-local index. Never retain arguments, results or reviews."""

    def __init__(self, get_bridge: Callable[[], Awaitable[Any]]) -> None:
        self.get_bridge = get_bridge
        self.entries: dict[str, Operation] = {}
        self.enabled: set[str] | None = None
        self.stdio_owner = secrets.token_bytes(32)

    def _prune(self) -> None:
        now = time.monotonic()
        for key, op in list(self.entries.items()):
            if op.state in _ACTIVE:
                continue
            age = now - op.updated
            if age >= 2 * _RETENTION:
                del self.entries[key]
            elif age >= _RETENTION:
                op.state = "expired"

    def reserve(self, owner: bytes, instance: str, name: str) -> Operation:
        """Issue an unguessable, single-use ID before any tool code runs."""
        self._prune()
        if len(self.entries) >= _CAPACITY:
            for key, op in self.entries.items():
                if op.state not in _ACTIVE and op.state != "reserved":
                    del self.entries[key]
                    break
            else:
                raise ToolFailure("Operation capacity reached")
        op = Operation(owner, instance, name)
        self.entries[op.operation_id] = op
        return op

    async def instance(self) -> str | None:
        """Require an authenticated probe of the current bridge generation."""
        bridge = await self.get_bridge()
        if not hasattr(bridge, "inspect_dispatch"):
            return None
        status = await bridge.get_status()
        if not status.connected:
            raise ToolFailure("Bridge unavailable. Check its status before retrying.")
        if status.health and status.health.get("operation_tracking"):
            return str(status.health["instance_id"])
        return None

    async def inspect(self, op: Operation, cancel: bool = False) -> dict[str, Any]:
        """Read an active dispatch without holding the ordinary stream lock."""
        state = op.state
        dispatch = op.dispatch
        if dispatch is not None and op.dispatched == 1:
            try:
                async with asyncio.timeout(2):
                    bridge = await self.get_bridge()
                    live = await bridge.inspect_dispatch(dispatch, cancel)
            except Exception:
                live = "unknown"
            if live == "cancelled":
                op.outcome = "cancelled"
                op.finish("cancelled")
                state = op.state
            elif op.dispatch is not dispatch:
                state = op.state
            elif live in ("queued", "running"):
                state = live
            else:
                state = "unknown"
        return {
            "operation_id": op.operation_id,
            "instance_id": op.instance_id,
            "tool": op.tool,
            "state": state,
        }

    async def lookup(
        self, operation_id: str | None, *, cancel: bool = False
    ) -> dict[str, Any]:
        """Hide foreign records and invalidate old generations without replay."""
        owner = _owner.get()
        self._prune()
        if owner is None:
            raise ToolFailure(
                "Operation tracking requires a private caller key over HTTP"
            )
        try:
            instance = await self.instance()
        except ToolFailure:
            if operation_id is None:
                raise
            return {"operation_id": operation_id, "state": "unknown"}
        if operation_id is None:
            recent = [
                item
                for item in reversed(self.entries.values())
                if item.owner == owner and item.instance_id == instance
            ][:10]
            return {
                "operations": list(
                    await asyncio.gather(*(self.inspect(item) for item in recent))
                )
            }
        op = self.entries.get(operation_id)
        if op is None or op.owner != owner or op.instance_id != instance:
            return {"operation_id": operation_id, "state": "unknown"}
        return await self.inspect(op, cancel)

    async def __call__(
        self, ctx: ServerRequestContext[Any], call_next: CallNext
    ) -> HandlerResult:
        """Wrap the existing handler, retaining MCP validation and review policy."""
        if ctx.method != "tools/call" or ctx.params is None:
            return await call_next(ctx)
        name = ctx.params.get("name")
        if not isinstance(name, str):
            return await call_next(ctx)
        owner = _caller(ctx, self.stdio_owner)
        token = _owner.set(owner)
        try:
            if name in _CONTROL or (
                self.enabled is not None and name not in self.enabled
            ):
                return await call_next(ctx)
            try:
                op = await self._claim(owner, name, ctx.meta or {})
            except ToolFailure as exc:
                return {
                    "isError": True,
                    "content": [{"type": "text", "text": str(exc)}],
                    "resultType": "complete",
                }
            if op is None:
                return await call_next(ctx)
            return await self._invoke(ctx, call_next, op)
        finally:
            _owner.reset(token)

    async def _claim(
        self, owner: bytes | None, name: str, meta: Any
    ) -> Operation | None:
        """Check and consume a reservation atomically after the last await."""
        explicit = OPERATION_META in meta
        if owner is None and not explicit:
            return None
        # Ordinary calls use the generation negotiated at connection startup.
        # Each tracked dispatch checks it again at the workbench before queueing.
        instance = (
            await self.instance()
            if explicit
            else getattr(await self.get_bridge(), "operation_instance", None)
        )
        if owner is None or not isinstance(instance, str):
            if explicit:
                raise ToolFailure("Operation tracking unavailable")
            return None
        if explicit:
            self._prune()
            key = meta[OPERATION_META]
            op = self.entries.get(key) if isinstance(key, str) else None
            if (
                op is None
                or op.owner != owner
                or op.instance_id != instance
                or op.tool != name
                or op.state != "reserved"
            ):
                raise ToolFailure("Unknown, mismatched or already submitted operation")
        else:
            op = self.reserve(owner, instance, name)
        op.state = "running"
        return op

    @staticmethod
    async def _invoke(
        ctx: ServerRequestContext[Any], call_next: CallNext, op: Operation
    ) -> HandlerResult:
        token = current_operation.set(op)
        try:
            reply = await call_next(ctx)
            op.finish(_outcome(reply))
            if isinstance(reply, dict):
                reply["_meta"] = {
                    **(reply.get("_meta") or {}),
                    OPERATION_META: op.operation_id,
                }
            return reply
        except BaseException:
            op.finish("unknown" if op.dispatched else "failed")
            raise
        finally:
            current_operation.reset(token)


def register_operation_tools(
    mcp: Any, get_bridge: Callable[[], Awaitable[Any]]
) -> None:
    """Expose reservations, caller-scoped status and queued cancellation."""
    operations = Operations(get_bridge)

    async def track(
        ctx: ServerRequestContext[Any], call_next: CallNext
    ) -> HandlerResult:
        """Resolve enabled names after all registration modules have loaded."""
        if operations.enabled is None and ctx.method == "tools/call":
            operations.enabled = {t.name for t in await mcp.list_tools()}
        return await operations(ctx, call_next)

    mcp.middleware.append(track)

    @mcp.tool()
    async def prepare_operation(tool_name: str) -> dict[str, Any]:
        """Reserve an ID for one tools/call using _meta["freecad-mcp.org/operationId"].

        Pass the enabled tool name. This never executes a tool or grants approval.
        """
        owner = _owner.get()
        if owner is None:
            raise ToolFailure(
                "Operation tracking requires a private caller key over HTTP"
            )
        if tool_name in _CONTROL or tool_name not in (operations.enabled or ()):
            raise ToolFailure("Select an enabled execution or modeling tool")
        instance = await operations.instance()
        if not instance:
            raise ToolFailure("Operation tracking requires an updated network bridge")
        return await operations.inspect(operations.reserve(owner, instance, tool_name))

    @mcp.tool()
    async def get_operation_status(operation_id: str | None = None) -> dict[str, Any]:
        """Get one outcome or the ten most recent operations for this caller and bridge.

        Unknown outcomes require inspection before retrying. No output is replayed.
        """
        return await operations.lookup(operation_id)

    @mcp.tool()
    async def cancel_operation(operation_id: str) -> dict[str, Any]:
        """Cancel only an unclaimed first dispatch. Require state cancelled as proof."""
        return await operations.lookup(operation_id, cancel=True)
