"""Bound and validate authenticated listener probes independently of work."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from freecad_mcp.bridge.base import ConnectionStatus

HEALTH_TIMEOUT_SECONDS = 2.0
_State = Literal["starting", "running", "failed", "disabled", "stopped"]
_Age = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]


class _Listeners(BaseModel):
    """Expose only the two supported listener states."""

    socket: _State
    xmlrpc: _State


class _Health(BaseModel):
    """Allowlist diagnostics so payloads and raw listener errors stay local."""

    instance_id: UUID
    operation_results: bool = Field(default=False, strict=True)
    operation_recovery: bool = Field(default=False, strict=True)
    operation_tracking: bool = Field(default=False, strict=True)
    listeners: _Listeners
    queue_depth: int = Field(ge=0, strict=True)
    last_gui_tick_age_ms: _Age | None
    work_elapsed_ms: _Age | None
    pending_review: bool | None
    freecad_version: str = Field(
        pattern=r"^(unknown|[0-9]+([.][0-9]+)*)$", max_length=64
    )
    gui_available: bool


async def probe_status(
    mode: str, probe: Callable[[float], Awaitable[Any]], timeout_seconds: float
) -> ConnectionStatus:
    """Bound the whole exchange, including connection, signing and response."""
    started = time.monotonic()
    budget = min(timeout_seconds, HEALTH_TIMEOUT_SECONDS)
    try:
        async with asyncio.timeout(budget):
            reply = await probe(budget)
        if not isinstance(reply, dict) or reply.get("pong") is not True:
            raise ValueError("Invalid ping")
        latency = (time.monotonic() - started) * 1000
        if "listeners" not in reply:
            # Older workbenches have only a ping. Never fall back to queued code.
            return ConnectionStatus(
                True,
                mode,
                freecad_version="unknown",
                gui_available=None,
                last_ping_ms=latency,
            )
        health = _Health.model_validate(reply)
        return ConnectionStatus(
            True,
            mode,
            health.freecad_version,
            health.gui_available,
            latency,
            health=health.model_dump(
                mode="json", exclude={"freecad_version", "gui_available"}
            ),
        )
    except TimeoutError:
        return ConnectionStatus(False, mode, error="Bridge health probe timed out")
    except Exception:
        return ConnectionStatus(False, mode, error="Bridge health probe failed")
