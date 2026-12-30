"""Regressions for bounded operation ownership, expiration and outcome evidence."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from freecad_mcp.bridge.base import ExecutionResult
from freecad_mcp.bridge.operations import (
    Operation,
    current_operation,
    observe_execution,
)
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools import operations


async def test_operation_retention_and_capacity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject duplicate or expired claims even under capacity pressure."""
    bridge = SimpleNamespace(
        inspect_dispatch=AsyncMock(),
        get_status=AsyncMock(
            return_value=SimpleNamespace(
                connected=True,
                health={"instance_id": "one", "operation_tracking": True},
            )
        ),
    )
    ledger = operations.Operations(AsyncMock(return_value=bridge))
    monkeypatch.setattr(operations, "_CAPACITY", 2)
    owner = b"caller"
    op = ledger.reserve(owner, "one", "undo")
    meta = {operations.OPERATION_META: op.operation_id}
    with pytest.raises(ToolFailure):
        await ledger._claim(owner, "redo", meta)
    assert await ledger._claim(owner, "undo", meta) is op
    with pytest.raises(ToolFailure):
        await ledger._claim(owner, "undo", meta)
    other = ledger.reserve(owner, "one", "undo")
    op.updated -= 1000
    with pytest.raises(ToolFailure):
        ledger.reserve(owner, "one", "undo")
    other.updated -= 301
    with pytest.raises(ToolFailure):
        await ledger._claim(
            owner, "undo", {operations.OPERATION_META: other.operation_id}
        )
    assert other.state == "expired"
    ledger.reserve(owner, "one", "undo")
    assert (
        op.operation_id in ledger.entries and other.operation_id not in ledger.entries
    )
    op.finish("succeeded")
    op.updated -= 601
    ledger._prune()
    assert op.operation_id not in ledger.entries


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ({"isError": True}, "failed"),
        ({"structuredContent": {"committed": False}}, "failed"),
        ({"structuredContent": {"success": False}}, "failed"),
        ({"structuredContent": {"success": True}}, "succeeded"),
        (None, "unknown"),
    ],
)
def test_logical_outcome(reply: object, expected: str) -> None:
    """A successful RPC may report a rejected model change."""
    assert operations._outcome(reply) == expected


@pytest.mark.parametrize(
    ("error", "trace", "expected"),
    [
        ("TimeoutError", None, "unknown"),
        ("RequestNotSentError", None, "failed"),
        ("ReviewExecutionUnknown", None, "unknown"),
        ("ReviewDenied", None, "denied"),
        ("OperationCancelled", None, "cancelled"),
        ("OperationCancelled", "raised by user code", "failed"),
    ],
)
async def test_dispatch_evidence(error: str, trace: str | None, expected: str) -> None:
    """Preserve ambiguous outcomes even when the handler returns normal content."""
    op = Operation(b"owner", "one", "execute_python")
    token = current_operation.set(op)

    @observe_execution
    async def execute() -> ExecutionResult:
        op.begin_dispatch()
        return ExecutionResult(False, None, "", "", 0, error, trace)

    try:
        await execute()
        op.finish("succeeded")
        assert op.state == expected and op.dispatch is None
    finally:
        current_operation.reset(token)


@pytest.mark.parametrize("stopped", ["OperationCancelled", "BridgeStopped"])
async def test_late_stop_preserves_partial_progress(stopped: str) -> None:
    """A later cancellation cannot undo an earlier mutation."""
    op = Operation(b"owner", "one", "save_document")
    token = current_operation.set(op)
    changes: list[str] = []

    @observe_execution
    async def execute() -> ExecutionResult:
        op.begin_dispatch()
        if op.dispatched == 1:
            changes.append("saved")
            return ExecutionResult(True, None, "", "", 0)
        return ExecutionResult(False, None, "", "", 0, stopped)

    try:
        await execute()
        await execute()
        op.finish("failed")
        assert changes == ["saved"] and op.state == "unknown"
    finally:
        current_operation.reset(token)


@pytest.mark.parametrize("late_confirmation", [True, False])
async def test_cancel_confirmation_survives_lost_reply(late_confirmation: bool) -> None:
    """Cancellation proof wins regardless of the order of the two replies."""
    op = Operation(b"owner", "one", "create_document")
    token = current_operation.set(op)

    async def confirm(dispatch: dict[str, str], cancel: bool) -> str:
        assert cancel and dispatch is op.dispatch
        if late_confirmation:
            op.finish("unknown")
        return "cancelled"

    ledger = operations.Operations(
        AsyncMock(return_value=SimpleNamespace(inspect_dispatch=confirm))
    )

    @observe_execution
    async def execute() -> ExecutionResult:
        op.begin_dispatch()
        assert (await ledger.inspect(op, True))["state"] == "cancelled"
        return ExecutionResult(False, None, "", "", 0, "ConnectionError")

    try:
        await execute()
        assert (await ledger.inspect(op))["state"] == "cancelled"
        op.finish("failed")
        assert op.dispatch is None and op.state == "cancelled"
    finally:
        current_operation.reset(token)


@pytest.mark.parametrize(
    ("tool", "count", "live", "expected"),
    [
        ("create_document", 1, "succeeded", "succeeded"),
        ("edit_object", 1, "failed", "failed"),
        ("save_document", 1, "succeeded", "unknown"),
        ("close_document", 1, "succeeded", "unknown"),
        ("cam_create_job", 1, "succeeded", "unknown"),
        ("cam_add_tool_controller", 1, "succeeded", "unknown"),
        ("create_document", 2, "cancelled", "unknown"),
    ],
)
async def test_late_evidence_is_caller_bound(
    tool: str, count: int, live: str, expected: str
) -> None:
    """Only an authorized caller can reconcile, and no probe may replay a call."""
    bridge = SimpleNamespace(
        get_status=AsyncMock(
            return_value=SimpleNamespace(
                connected=True,
                health={"instance_id": "one", "operation_tracking": True},
            )
        ),
        inspect_dispatch=AsyncMock(side_effect=[TimeoutError(), live]),
    )
    ledger = operations.Operations(AsyncMock(return_value=bridge))
    op = ledger.reserve(b"owner", "one", tool)
    for _ in range(count):
        op.begin_dispatch()
    op.finish("unknown")
    token = operations._owner.set(b"foreign")
    try:
        assert (await ledger.lookup(op.operation_id))["state"] == "unknown"
        bridge.inspect_dispatch.assert_not_called()
        operations._owner.set(b"owner")
        assert (await ledger.lookup(op.operation_id))["state"] == "unknown"
        assert op.recovery
        result = await ledger.lookup(op.operation_id, cancel=True)
        assert result["state"] == expected and result["dispatch_state"] == live
        assert await ledger.lookup(op.operation_id) == result
        assert bridge.inspect_dispatch.await_count == 2
        assert bridge.inspect_dispatch.await_args.args[1] is (count == 1)
        assert op.recovery is None
    finally:
        operations._owner.reset(token)


@pytest.mark.parametrize("live", ["queued", "running"])
async def test_active_recovery_renews_retention(
    monkeypatch: pytest.MonkeyPatch, live: str
) -> None:
    """Keep proof across the original expiry and reject capacity eviction."""
    monkeypatch.setattr(operations, "_CAPACITY", 1)
    bridge = SimpleNamespace(
        inspect_dispatch=AsyncMock(side_effect=[live, "succeeded"])
    )
    ledger = operations.Operations(AsyncMock(return_value=bridge))
    op = ledger.reserve(b"owner", "one", "undo")
    op.begin_dispatch()
    op.finish("unknown")
    op.updated -= 299
    assert (await ledger.inspect(op))["state"] == live
    op.updated -= 2
    with pytest.raises(ToolFailure, match="capacity"):
        ledger.reserve(b"owner", "one", "redo")
    assert (await ledger.inspect(op))["state"] == "succeeded"
    assert op.recovery is None


async def test_expired_recovery_forgets_key() -> None:
    """An old or evicted dispatch must never appear successful."""
    bridge = SimpleNamespace(
        inspect_dispatch=AsyncMock(side_effect=["running", "unknown"])
    )
    ledger = operations.Operations(AsyncMock(return_value=bridge))
    op = ledger.reserve(b"owner", "one", "undo")
    op.begin_dispatch()
    op.finish("unknown")
    assert (await ledger.inspect(op))["state"] == "running"
    op.updated -= 299
    assert (await ledger.inspect(op))["state"] == "unknown"
    op.updated -= 2
    ledger._prune()
    assert (await ledger.inspect(op))["state"] == "expired"
    assert op.recovery is None
    assert bridge.inspect_dispatch.await_count == 2
