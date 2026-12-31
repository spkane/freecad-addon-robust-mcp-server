"""Regression tests for the V5a measurement controls."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from tests.evaluation.discovery import EXPORT, STATUS, allowed, lookup, measure
from tests.evaluation.native_requests import request_metrics


def test_native_request_counts_only_visible_definitions() -> None:
    """Count namespaces and search results without leaking message contents."""
    group = {"name": "mcp__freecad", "tools": [{"name": STATUS}]}
    body = json.dumps(
        {
            "tools": [
                {"type": "tool_search"},
                group,
                {"name": "mcp__elsewhere__other"},
            ],
            "input": [{"type": "tool_search_output", "tools": [group]}],
        }
    ).encode()
    assert request_metrics(body) == {
        "bytes": len(body),
        "schemas": 1,
        "status_visible": True,
    }
    request = {
        "messages": [{"content": "mcp__freecad__get_connection_status"}],
        "tools": [],
    }
    assert request_metrics(json.dumps(request).encode())["schemas"] == 0
    request["tools"].append({"name": "mcp__freecad__get_connection_status"})
    assert request_metrics(json.dumps(request).encode())["status_visible"]


def test_lookup_and_fixture_boundary() -> None:
    """Rank matching names and confine writes to the trusted fixture."""
    assert lookup(["export_svg", EXPORT, STATUS], "STEP export") == [
        EXPORT,
        "export_svg",
    ]
    assert not lookup([STATUS], "step")
    path = "/test/plate.step"
    assert allowed(EXPORT, {"file_path": path, "object_names": ["Plate"]}, path)
    for override in (
        {"doc_name": "Other"},
        {"object_names": ["Stock"]},
        {"file_path": "other.step"},
        {"unexpected": True},
    ):
        assert not allowed(EXPORT, {"file_path": path, **override}, path)
    assert not allowed(STATUS, {"x": 1}, path)


@pytest.mark.asyncio
async def test_lookup_requires_visibility_and_counts_overhead() -> None:
    """A correct reply alone cannot establish MCP success."""

    def response(name: str = "", **args: str) -> Mock:
        calls = [{"function": {"name": name, "arguments": args}}] if name else []
        return Mock(
            json=Mock(
                return_value={
                    "prompt_eval_count": 10,
                    "eval_count": 3,
                    "message": {
                        "role": "assistant",
                        "tool_calls": calls,
                        "content": "socket",
                    },
                }
            )
        )

    http = AsyncMock()
    http.post.side_effect = [
        response(STATUS),
        response("search_tools", query="connection"),
        response(STATUS),
        response(),
    ]
    client = AsyncMock()
    client.call_tool.return_value = Mock(is_error=True)
    row = await measure(client, http, {STATUS: {}}, "bridge", "", True)
    client.call_tool.assert_awaited_once_with(STATUS, {})
    assert row["events"] == ["blocked:unknown", "search", "error:" + STATUS]
    assert row["turns"] == [[1, 10, 3], [1, 10, 3], [2, 10, 3], [2, 10, 3]]
    assert row["discovery"] and row["reply"] and not row["execution"]


@pytest.mark.asyncio
async def test_discovered_export_with_wrong_path_is_not_executed() -> None:
    """Score selection independently of the arguments and final reply."""
    http = AsyncMock()
    call = {"function": {"name": EXPORT, "arguments": {"file_path": "other.step"}}}
    http.post.side_effect = [
        Mock(
            json=Mock(
                return_value={
                    "prompt_eval_count": 20,
                    "eval_count": 2,
                    "message": {
                        "role": "assistant",
                        "tool_calls": calls,
                        "content": "DONE",
                    },
                }
            )
        )
        for calls in ([call], [])
    ]
    client = AsyncMock()
    row = await measure(client, http, {EXPORT: {}}, "plate", "plate.step", False)
    client.call_tool.assert_not_awaited()
    assert row["discovery"] and row["reply"] and not row["execution"]
    assert row["first_s"] is None


def test_unreadable_export_fails_verification() -> None:
    """An unreadable file cannot count as geometry success."""
    from tests.evaluation.discovery import verify_step

    proxy = Mock()
    proxy.execute.return_value = {"success": False, "stderr": "cannot read"}
    assert not verify_step(proxy, "missing.step")


@pytest.mark.asyncio
@pytest.mark.parametrize("deferred", [False, True])
@pytest.mark.parametrize(
    ("task", "name", "answer"),
    [("bridge", STATUS, "socket"), ("plate", EXPORT, "DONE")],
)
async def test_successful_dispatch(
    task: str, name: str, answer: str, deferred: bool
) -> None:
    """Confirm the intended call reached MCP exactly once in each mode."""
    path = "plate.step"
    args = {"file_path": path} if task == "plate" else {}
    calls = [{"function": {"name": name, "arguments": args}}]
    if deferred:
        calls.insert(
            0, {"function": {"name": "search_tools", "arguments": {"query": name}}}
        )
    messages = [{"tool_calls": [call]} for call in calls] + [{"content": answer}]
    http = AsyncMock()
    http.post.side_effect = [
        Mock(
            json=Mock(
                return_value={"message": msg, "prompt_eval_count": 10, "eval_count": 2}
            )
        )
        for msg in messages
    ]
    client = AsyncMock()
    client.call_tool.return_value = Mock(
        is_error=False, structured_content={"success": True}
    )
    row = await measure(client, http, {name: {}}, task, path, deferred)
    client.call_tool.assert_awaited_once_with(name, args)
    assert row["events"] == (["search", name] if deferred else [name])
    assert row["first_s"] is not None
    assert row["discovery"] and row["execution"] and row["reply"]


def test_relay_only_accepts_empty_status_call() -> None:
    """Reject extra arguments, non-status tools and unrecognized methods."""
    from tests.evaluation.status_relay import is_status

    assert not is_status({"method": "tools/list"})
    assert is_status({"method": "tools/call", "params": {"name": STATUS}})
    for message in (
        {"method": "tools/call", "params": {"name": EXPORT}},
        {"method": "tools/call", "params": {"name": STATUS, "arguments": {"extra": 1}}},
        {"method": "other"},
    ):
        with pytest.raises(ValueError):
            is_status(message)


@pytest.mark.parametrize("label", ["codex", "claude"])
def test_scripted_stream(label: str) -> None:
    """Both native protocols request search, status and completion in order."""
    from tests.evaluation.native_clients import stream

    assert b"freecad connection status" in stream(label, 1, "test")
    assert b"get_connection_status" in stream(label, 2, "test")
    assert b"socket" in stream(label, 3, "test")
    assert b"get_connection_status" in stream(label + "eager", 1, "test")


def test_native_status_requires_connected_tool_output() -> None:
    """Mentions in prompts, tool definitions and disconnected responses do not count."""
    from tests.evaluation.native_clients import socket_result

    payload = {"connected": True, "mode": "socket", "freecad_version": "27.1.0"}
    assert not socket_result({"content": json.dumps(payload)})
    assert socket_result(
        {
            "content": [
                {
                    "type": "tool_result",
                    "content": json.dumps(payload)
                    + "\n\n<system-reminder>test</system-reminder>",
                }
            ]
        }
    )
    assert socket_result(
        {"type": "function_call_output", "output": "Output:\n" + json.dumps(payload)}
    )
    payload["connected"] = False
    assert not socket_result(
        {"type": "function_call_output", "output": json.dumps(payload)}
    )


@pytest.mark.parametrize("code", [0, 2])
def test_client_exits_before_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Report the client and exit code even when the relay never wrote a time."""
    from tests.evaluation import native_clients

    for name in (
        "FREECAD_BRIDGE_CLIENT_ID",
        "FREECAD_BRIDGE_SECRET",
        "FREECAD_SOCKET_PORT",
        "FREECAD_XMLRPC_PORT",
    ):
        monkeypatch.setenv(name, "test")
    monkeypatch.setenv("FREECAD_SOCKET_HOST", "127.0.0.1")
    monkeypatch.setattr(
        native_clients.shutil, "which", Mock(return_value="/test/codex")
    )
    monkeypatch.setattr(
        native_clients.subprocess, "run", Mock(return_value=Mock(returncode=code))
    )
    with pytest.raises(RuntimeError, match=f"codex exited {code} with 0 status calls"):
        native_clients.run_client("codex", tmp_path, "http://127.0.0.1:12345")
