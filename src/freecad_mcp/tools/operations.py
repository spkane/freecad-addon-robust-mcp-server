"""Track logical MCP tool calls separately from connection-bound FreeCAD reviews."""

import asyncio
import hashlib
import json
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from contextvars import Context, ContextVar
from typing import Any, Literal

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from pydantic import StrictBool, StrictInt

from freecad_mcp.bridge.base import resolve_execution_timeout_ms
from freecad_mcp.bridge.operations import CODE_TOOLS, Operation, current_operation
from freecad_mcp.config import TransportType, get_config
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools._registration import catalog_tool
from freecad_mcp.tools.catalog import TOOLS

OPERATION_META = "freecad-mcp.org/operationId"
_CONTROL = {
    "prepare_operation",
    "get_operation_status",
    "cancel_operation",
    "get_operation_result",
    "get_connection_status",
    "get_mcp_server_environment",
}
_ACTIVE = {"queued", "running", "awaiting_approval"}
_RETENTION = 300
_CAPACITY = 512
_RESULT_LIMIT = 262144
_RESULT_SLOTS = 16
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
    """Bounded, event-loop-local index. Retain only explicitly requested output."""

    def __init__(self, get_bridge: Callable[[], Awaitable[Any]]) -> None:
        self.get_bridge = get_bridge
        self.entries: dict[str, Operation] = {}
        self.enabled: set[str] | None = None
        self.stdio_owner = secrets.token_bytes(32)
        self._cleanup: asyncio.TimerHandle | None = None

    def _schedule_cleanup(self) -> None:
        """Use one timer for all retained payloads, including idle servers."""
        if self._cleanup is None:
            self._cleanup = asyncio.get_running_loop().call_later(
                5, self._cleanup_results, context=Context()
            )

    def _cleanup_results(self) -> None:
        self._cleanup = None
        self._prune()
        if any(
            op.result_text is not None or op.page_dispatch is not None
            for op in self.entries.values()
        ):
            self._schedule_cleanup()

    def _prune(self) -> None:
        now = time.monotonic()
        for key, op in list(self.entries.items()):
            if op.state in _ACTIVE and op.recovery is None:
                continue
            age = now - op.updated
            if age >= 2 * _RETENTION:
                del self.entries[key]
            elif age >= _RETENTION:
                op.result_text = op.page_dispatch = None
                op.recovery = None
                op.recovered = None
                op.state = "expired"

    def reserve(self, owner: bytes, instance: str, name: str) -> Operation:
        """Issue an unguessable, single-use ID before any tool code runs."""
        self._prune()
        if len(self.entries) >= _CAPACITY:
            for key, op in self.entries.items():
                # An incomplete page proves queued or running work without
                # distinguishing the two. Expiry clears the recovery key.
                if op.recovery is not None and op.page_complete is False:
                    continue
                if op.state not in _ACTIVE and op.state != "reserved":
                    del self.entries[key]
                    break
            else:
                raise ToolFailure("Operation capacity reached")
        op = Operation(owner, instance, name)
        self.entries[op.operation_id] = op
        return op

    async def instance(
        self, *, require_recovery: bool = False, require_results: bool = False
    ) -> str | None:
        """Require an authenticated probe of the current bridge generation."""
        bridge = await self.get_bridge()
        if not hasattr(bridge, "inspect_dispatch"):
            return None
        status = await bridge.get_status()
        if not status.connected:
            raise ToolFailure("Bridge unavailable. Check its status before retrying.")
        if require_results and not (
            status.health and status.health.get("operation_results")
        ):
            raise ToolFailure("Result paging requires an updated FreeCAD workbench")
        if require_recovery and not (
            status.health and status.health.get("operation_recovery")
        ):
            raise ToolFailure("Custom timeouts require an updated FreeCAD workbench")
        if status.health and status.health.get("operation_tracking"):
            return str(status.health["instance_id"])
        return None

    async def inspect(self, op: Operation, cancel: bool = False) -> dict[str, Any]:
        """Read active or late dispatch evidence off the ordinary stream."""
        state = op.state
        dispatch = op.recovery or op.dispatch
        if dispatch is not None and (op.dispatched == 1 or op.recovery is not None):
            try:
                async with asyncio.timeout(2):
                    bridge = await self.get_bridge()
                    live = await bridge.inspect_dispatch(
                        dispatch, cancel and op.dispatched == 1
                    )
            except Exception:
                live = "unknown"
            # A response can race the original handler, another probe or expiry.
            if op.recovery is dispatch and live in ("succeeded", "failed", "cancelled"):
                op.recovered = live
                # File tools can time out during document or CAM preference
                # lookup. A successful lookup does not prove a later edit ran.
                partial = op.dispatched != 1 or (
                    live == "succeeded"
                    and op.tool in TOOLS
                    and TOOLS[op.tool].approval in {"file", "save_if_requested"}
                )
                op.outcome = "unknown" if partial else live
                op.finish(op.outcome)
                state = op.state
            elif op.dispatch is not dispatch and op.recovery is not dispatch:
                state = op.state
            elif live == "cancelled":
                op.outcome = "cancelled"
                op.finish("cancelled")
                state = op.state
            elif live in ("queued", "running"):
                if op.recovery is dispatch:
                    # Protect confirmed active work from capacity eviction, but
                    # let it age out if probes stop or the bridge disappears.
                    op.updated = time.monotonic()
                    op.state = live
                state = live
            elif live in ("succeeded", "failed"):
                # The tool still has a chance to validate its normal reply.
                state = "running"
            else:
                state = "unknown"
        return {
            "operation_id": op.operation_id,
            "instance_id": op.instance_id,
            "tool": op.tool,
            "state": state,
            **({"dispatch_state": op.recovered} if op.recovered else {}),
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

    def _save_result(self, op: Operation, reply: dict[str, Any]) -> None:
        """Cache only a public logical result, never intermediate bridge values."""
        if (
            not op.retain_result
            or op.tool in CODE_TOOLS
            or op.state in {"unknown", "denied", "cancelled"}
        ):
            return
        value = reply.get("structuredContent")
        if value is None:
            value = reply.get("content")
        try:
            text = json.dumps(value, separators=(",", ":"), allow_nan=False)
        except (ValueError, TypeError, RecursionError):
            return
        retained = [
            item for item in self.entries.values() if item.result_text is not None
        ]
        if len(retained) >= _RESULT_SLOTS:
            min(retained, key=lambda item: item.updated).result_text = None
        op.result_text = text[:_RESULT_LIMIT]
        op.truncated = len(text) > _RESULT_LIMIT
        self._schedule_cleanup()

    async def page(
        self, operation_id: str, stream: str, offset: int, limit: int
    ) -> dict[str, Any]:
        """Check caller and generation on every independent, non-consuming read."""
        if (
            stream not in ("result", "stdout", "stderr")
            or type(offset) is not int
            or not 0 <= offset <= _RESULT_LIMIT
            or type(limit) is not int
            or not 1 <= limit <= 8192
        ):
            raise ToolFailure("Invalid operation page")
        unavailable = {"available": False}
        owner = _owner.get()
        if owner is None:
            raise ToolFailure(
                "Operation tracking requires a private caller key over HTTP"
            )
        try:
            instance = await self.instance()
        except ToolFailure:
            return unavailable
        self._prune()
        op = self.entries.get(operation_id)
        if (
            op is None
            or op.owner != owner
            or op.instance_id != instance
            or not op.retain_result
            or op.state in {"expired", "cancelled", "denied"}
        ):
            return unavailable
        dispatch = op.page_dispatch
        if dispatch is not None:
            try:
                async with asyncio.timeout(2):
                    bridge = await self.get_bridge()
                    page = await bridge.read_dispatch(dispatch, stream, offset, limit)
            except Exception:
                return unavailable
            self._prune()
            if (
                not isinstance(page, dict)
                or self.entries.get(operation_id) is not op
                or op.page_dispatch is not dispatch
                or op.state in {"denied", "cancelled"}
                or not isinstance(page.get("data"), str)
                or type(page.get("retained_chars")) is not int
                or not 0 <= page["retained_chars"] <= _RESULT_LIMIT
                or type(page.get("complete")) is not bool
                or type(page.get("truncated")) is not bool
                or len(page["data"])
                != min(limit, max(0, page["retained_chars"] - offset))
            ):
                return unavailable
        elif stream == "result" and op.result_text is not None:
            page = {
                "data": op.result_text[offset : offset + limit],
                "retained_chars": len(op.result_text),
                "truncated": op.truncated,
                "complete": True,
            }
        else:
            return unavailable
        if offset > page["retained_chars"]:
            raise ToolFailure("Offset exceeds retained output")
        if dispatch is not None and op.page_complete is not True:
            # Concurrent reads can finish out of order. Completion is final.
            op.page_complete = page["complete"]
            if op.recovery is dispatch and not op.page_complete:
                op.updated = time.monotonic()
        return {
            "available": True,
            "stream": stream,
            "offset": offset,
            "next_offset": offset + len(page["data"]),
            "data": page["data"],
            "retained_chars": page["retained_chars"],
            "complete": page["complete"],
            "truncated": page["truncated"],
        }

    async def _invoke(
        self, ctx: ServerRequestContext[Any], call_next: CallNext, op: Operation
    ) -> HandlerResult:
        token = current_operation.set(op)
        try:
            reply = await call_next(ctx)
            op.finish(_outcome(reply))
            if isinstance(reply, dict):
                self._save_result(op, reply)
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
            if op.page_dispatch is not None:
                self._schedule_cleanup()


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

    @catalog_tool(mcp)
    async def prepare_operation(
        tool_name: str,
        queue_timeout_ms: int | None = None,
        wait_timeout_ms: int | None = None,
        retain_result: StrictBool = False,
    ) -> dict[str, Any]:
        """Reserve an ID for one tools/call using _meta["freecad-mcp.org/operationId"].

        Optional queue and client response budgets are 1000-600000 milliseconds.
        A short wait does not stop running work. Poll the original ID after timeout.
        Set retain_result=true for bounded pages via get_operation_result.
        This never executes a tool or grants approval.
        """
        owner = _owner.get()
        if owner is None:
            raise ToolFailure(
                "Operation tracking requires a private caller key over HTTP"
            )
        if tool_name in _CONTROL or tool_name not in (operations.enabled or ()):
            raise ToolFailure("Select an enabled execution or modeling tool")
        custom = queue_timeout_ms is not None or wait_timeout_ms is not None
        try:
            for value in (queue_timeout_ms, wait_timeout_ms):
                if value is not None:
                    resolve_execution_timeout_ms(value, value)
        except ValueError as exc:
            raise ToolFailure("Timeouts must be between 1000 and 600000 ms") from exc
        instance = await operations.instance(
            require_recovery=custom, require_results=retain_result
        )
        if not instance:
            raise ToolFailure("Operation tracking requires an updated network bridge")
        op = operations.reserve(owner, instance, tool_name)
        op.retain_result = retain_result
        op.queue_timeout_ms = queue_timeout_ms
        op.wait_timeout_ms = wait_timeout_ms
        return await operations.inspect(op)

    @catalog_tool(mcp)
    async def get_operation_status(operation_id: str | None = None) -> dict[str, Any]:
        """Get one outcome or the ten most recent operations for this caller and bridge.

        After a timeout, poll the original ID. A recovered dispatch_state covers
        one dispatch only. Inspect the model if state stays unknown. No replay.
        """
        return await operations.lookup(operation_id)

    @catalog_tool(mcp)
    async def get_operation_result(
        operation_id: str,
        stream: Literal["result", "stdout", "stderr"] = "result",
        offset: StrictInt = 0,
        limit: StrictInt = 4096,
    ) -> dict[str, Any]:
        """Read retained characters after prepare_operation(retain_result=true).

        Request 1-8192 characters. Continue at next_offset until complete and
        next_offset equals retained_chars. A truncated JSON prefix is incomplete.
        Python and macros expose live stdout/stderr and the final JSON _result_.
        Other tools expose the public JSON result after completion.
        """
        return await operations.page(operation_id, stream, offset, limit)

    @catalog_tool(mcp)
    async def cancel_operation(operation_id: str) -> dict[str, Any]:
        """Cancel only an unclaimed first dispatch. Require state cancelled as proof."""
        return await operations.lookup(operation_id, cancel=True)
