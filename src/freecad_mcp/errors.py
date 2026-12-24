"""Public failures for FreeCAD tools and resources.

The SDK treats ResourceError as anticipated both in tools and in resources.
Keep the original built-in exception categories for direct Python callers.
Only use these exceptions with client-facing text, never arbitrary exceptions.
"""

import logging
import re
from typing import TYPE_CHECKING

from mcp.server.mcpserver.exceptions import ResourceError, ToolError

if TYPE_CHECKING:
    from freecad_mcp.bridge.base import ExecutionResult

logger = logging.getLogger(__name__)


class ToolFailure(ToolError, ValueError):
    """A rejected tool argument or a failed FreeCAD operation."""


class BridgeFailure(ResourceError, ValueError):
    """An operation failed in a bridge shared by tools and resources."""


class BridgeStateError(ResourceError, RuntimeError):
    """The requested bridge or session state is unavailable."""


class BridgeTimeout(ResourceError, TimeoutError):
    """A bridge deadline expired while reading a resource or calling a tool."""


class BridgeConnectionError(ResourceError, ConnectionError):
    """The bridge connection failed while handling a request."""


CONNECTION_HINT = (
    "Not connected to FreeCAD. Start the Robust MCP Bridge in FreeCAD, "
    "check the connection mode and pairing, then run freecad-mcp --check. "
    "Check the model before retrying a change."
)
CONNECTION_ERRORS = {
    "ConnectionError",
    "ConnectionRefusedError",
    "ConnectionResetError",
    "ConnectionAbortedError",
    "BrokenPipeError",
    "RemoteDisconnected",
    "ProtocolError",
    "gaierror",
}
# Only report diagnostics from known modeling and input failures. In particular,
# serialization errors and unexpected Python exceptions stay in the server log.
_OPERATION_ERRORS = {
    "ValueError",
    "AttributeError",
    "RuntimeError",
    "TypeError",
    "IndexError",
    "KeyError",
    "FileNotFoundError",
    "FileExistsError",
    "PermissionError",
    "OSError",
    "ImportError",
    "ModuleNotFoundError",
    "Part.OCCError",
    "OCCError",
    "FreeCADError",
    "ResultValidationError",
    "Overloaded",
}
_MAX_REASON = 512
_PRIVATE_DETAIL = re.compile(
    r"Traceback|\bFile [\"']|(?:^|[\s\"'(=:])(?:/|[A-Z]:[\\/]|\\\\|~/)"
    r"|\bBearer\s|(?:password|secret|token|api[_-]?key|authorization)\s*[:=]"
    r"|[0-9a-f]{64}",
    re.IGNORECASE,
)


def public_message(message: str, fallback: str) -> str:
    """Limit diagnostics to one printable line without obvious private data."""
    lines = message.strip().splitlines()
    if not lines:
        return fallback
    line = lines[0]
    if "CAM output publication failed after these files were published:" in line:
        return (
            "CAM output publication failed after some files were published. "
            "Inspect the output directory before using any programs."
        )
    if not line.isprintable() or _PRIVATE_DETAIL.search(line):
        return fallback
    if len(line) > _MAX_REASON:
        return line[: _MAX_REASON - 3] + "..."
    return line


def failure_reason(result: "ExecutionResult", fallback: str) -> str:
    """Select a bounded FreeCAD diagnostic without returning captured streams.

    Newer bridges supply error_message separately from stderr. Older bridges
    may supply only a formatted traceback. Never use a frame, source line or
    arbitrary last line from a multiline traceback as the exception message.
    """
    kind = result.error_type
    trace = result.error_traceback or ""
    if trace:
        logger.debug("%s: %s", fallback, trace)
    if kind in CONNECTION_ERRORS:
        return CONNECTION_HINT
    if kind == "RequestNotSentError":
        return "Execution request expired before being sent. Code was not executed."
    if kind == "TimeoutError":
        cancelled = "queued code was cancelled before execution" in (
            result.error_message or ""
        )
        return (
            "Execution timed out. Queued code was cancelled before execution."
            if cancelled
            else "Execution timed out. Code already running in FreeCAD may continue. "
            "Check the model before retrying."
        )
    if kind and kind not in _OPERATION_ERRORS:
        return fallback
    return _operation_reason(result, fallback)


def _operation_reason(result: "ExecutionResult", fallback: str) -> str:
    """Prefer the exception message and recognize legacy traceback summaries."""
    file_hints = {
        "FileNotFoundError": "File not found. Check the selected path.",
        "FileExistsError": "File already exists. Check the output path.",
        "PermissionError": "Permission denied. Check file access.",
    }
    fallback = file_hints.get(result.error_type or "", fallback)
    if result.error_message:
        return public_message(result.error_message, fallback)
    lines = (result.error_traceback or "").rstrip().splitlines()
    if not lines:
        return fallback
    last = lines[-1].removeprefix("Traceback: ")
    if len(lines) > 1 and last.partition(": ")[0] not in _OPERATION_ERRORS:
        return fallback
    if last.startswith((" ", "\t", "File ", "Traceback")):
        return fallback
    return public_message(last, fallback)
