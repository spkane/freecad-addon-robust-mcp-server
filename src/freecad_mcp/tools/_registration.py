"""Bind typed handlers to catalog definitions and enforce registration boundaries."""

from collections.abc import Awaitable, Callable
from functools import wraps
from inspect import signature
from typing import Any

from mcp.types import ToolAnnotations

from freecad_mcp.bridge.file_review import (
    file_review_document,
    file_review_document_token,
    file_review_new_document,
    file_review_target,
    release_document_reservation,
)
from freecad_mcp.errors import ToolFailure
from freecad_mcp.tools.catalog import TOOLS

_FILE_TARGETS = {
    spec.name: spec.file_target for spec in TOOLS.values() if spec.file_target
}


def catalog_tool(
    mcp: Any,
    *,
    allow_unsafe_code: bool | None = None,
    file_access: bool = False,
    get_bridge: Callable[[], Awaitable[Any]] | None = None,
    allow_new_document: bool = False,
    validate: Callable[[dict[str, Any]], None] | None = None,
) -> Callable[[Any], Any]:
    """Register the original typed handler only when its policy matches the catalog.

    Require explicit opt-in at the handler as well as the definition. A missing
    entry or a classification mistake must never expose an unreviewed handler.
    """

    def register(function: Any) -> Any:
        spec = TOOLS[function.__name__]
        if spec.unsafe != (allow_unsafe_code is not None):
            raise ValueError(f"Unsafe registration mismatch for {spec.name}")
        if file_access != bool(spec.file_target):
            raise ValueError(f"File registration mismatch for {spec.name}")
        if spec.unsafe and not allow_unsafe_code:
            return function
        if not (spec.file_target or spec.unsafe):
            return mcp.tool(title=spec.title, description=spec.tool_description)(
                function
            )
        annotations = ToolAnnotations(
            read_only_hint=spec.read_only_hint,
            destructive_hint=not spec.read_only_hint,
            idempotent_hint=spec.read_only_hint,
            open_world_hint=True,
        )
        handler = _wrap_file_target(function, get_bridge, allow_new_document, validate)
        return mcp.tool(
            title=spec.title, description=spec.tool_description, annotations=annotations
        )(handler)

    return register


def file_tool(
    mcp: Any,
    *,
    get_bridge: Callable[[], Awaitable[Any]] | None = None,
    allow_new_document: bool = False,
    validate: Callable[[dict[str, Any]], None] | None = None,
    allow_unsafe_code: bool | None = None,
) -> Callable[[Any], Any]:
    """Require an explicit review target for every file handler."""
    return catalog_tool(
        mcp,
        file_access=True,
        get_bridge=get_bridge,
        allow_new_document=allow_new_document,
        validate=validate,
        allow_unsafe_code=allow_unsafe_code,
    )


def _wrap_file_target(
    function: Any,
    get_bridge: Callable[[], Awaitable[Any]] | None = None,
    allow_new_document: bool = False,
    validate: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    target = _FILE_TARGETS.get(function.__name__)
    if target is None:
        return function
    call_signature = signature(function)
    validate_arguments = validate or (lambda _arguments: None)

    @wraps(function)
    async def reviewed(*args: Any, **kwargs: Any) -> Any:  # noqa: PLR0912
        bound = call_signature.bind(*args, **kwargs)
        bound.apply_defaults()
        validate_arguments(bound.arguments)
        field, *nested = target[0].split(".")
        path = bound.arguments[field]
        for key in nested:
            path = path.get(key) if isinstance(path, dict) else None
        create_new = False
        reservation = None
        if (
            get_bridge is not None
            and "doc_name" in bound.arguments
            and (path or (function.__name__ == "cam_create_job" and path is not None))
        ):
            from freecad_mcp.bridge.socket import SocketBridge
            from freecad_mcp.config import get_config

            clear_token = file_review_target.set(None)
            try:
                bridge = await get_bridge()
                requested_name = bound.arguments["doc_name"]
                if (
                    isinstance(bridge, SocketBridge)
                    and bool(path)
                    and not get_config().allow_unreviewed_file_operations
                ):
                    selected = await bridge.capture_review_document(requested_name)
                    if selected is None:
                        if requested_name is not None or not allow_new_document:
                            raise ToolFailure("No active document")
                        create_new = True
                    else:
                        bound.arguments["doc_name"] = selected["name"]
                        reservation = selected["token"]
                elif not requested_name:
                    active = await bridge.get_active_document()
                    if active is None:
                        if not allow_new_document:
                            raise ToolFailure("No active document")
                        create_new = True
                    else:
                        bound.arguments["doc_name"] = active.name
            finally:
                file_review_target.reset(clear_token)
        token = file_review_target.set((path, target[1], target[2]) if path else None)
        document_token = file_review_new_document.set(create_new)
        name_token = file_review_document.set(
            bound.arguments.get("doc_name") if reservation is not None else None
        )
        reservation_token = file_review_document_token.set(reservation)
        try:
            return await function(*bound.args, **bound.kwargs)
        finally:
            file_review_document_token.reset(reservation_token)
            file_review_document.reset(name_token)
            file_review_new_document.reset(document_token)
            file_review_target.reset(token)
            if reservation is not None:
                await release_document_reservation(bridge, reservation)

    return reviewed
