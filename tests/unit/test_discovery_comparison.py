"""Verify V5h scoring, projection and policy without invoking a provider."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.comparison import Discovery
from tests.evaluation.discovery_report import counts, matrix, metrics, read, report
from tests.evaluation.hosted import Relay, approved_tools
from tests.evaluation.run_catalog import trial


def definition(name: str) -> dict[str, Any]:
    """Supply a distinguishable typed schema for projection checks."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": "test",
            "parameters": {"type": "object"},
        },
    }


def resource(data: dict[str, Any]) -> Any:
    """Simulate a single JSON resource response."""
    return SimpleNamespace(contents=[SimpleNamespace(text=json.dumps(data))])


async def test_registered_projection() -> None:
    """A resource can add typed definitions only from this session."""
    client = AsyncMock()
    box = definition("create_box")
    view = Discovery(client, [box], "guides")
    assert len(view.visible) == 2
    client.read_resource.return_value = resource({"matches": [{"name": "create_box"}]})
    await view.read("search_tools", {"query": "create / box"})
    client.read_resource.assert_awaited_once_with(
        "freecad://discovery/search/create-box"
    )
    assert view.visible[2:] == [box]
    client.read_resource.return_value = resource(
        {"steps": [{"tool": "create_box"}] * 2}
    )
    await view.read("workflow", {"task": "sketch-to-step"})
    assert view.visible[2:] == [box]
    await view.read("workflow", {"task": "../secret"})
    assert client.read_resource.await_count == 2
    client.read_resource.return_value = SimpleNamespace(
        contents=[SimpleNamespace(blob="")]
    )
    with pytest.raises(ValueError, match="text resource"):
        await view.read("search_tools", {"query": "box"})
    assert view.lookups == ["search_tools", "workflow:sketch-to-step", "miss:workflow"]
    fresh = Discovery(client, [box], "names")
    await fresh.read("search_tools", {"query": "box"})
    assert fresh.visible[1:] == [box]
    assert client.read_resource.await_count == 3


async def test_unloaded_and_budget() -> None:
    """Discovery consumes the call budget without being scored as a domain call."""
    client, http = AsyncMock(), AsyncMock()
    tools = [definition("create_box")]
    discovery = Discovery(client, tools, "names")
    query = {"function": {"name": "search_tools", "arguments": {"query": "absent"}}}
    box = {"function": {"name": "create_box", "arguments": {}}}
    http.post.return_value = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "message": {"tool_calls": [box] + [query] * 16},
            "prompt_eval_count": 10,
            "eval_count": 2,
        },
    )
    row = await trial(client, http, tools, "part", "/bench.step", "", discovery)
    assert row["events"] == ["blocked:create_box:unloaded"]
    assert row["initial"] == row["inputs"] == 10
    assert discovery.lookups == ["miss:search_tools"] * 15 + ["blocked:search_tools"]
    client.call_tool.assert_not_called()


async def test_hosted_relay() -> None:
    """A listed tool can still be blocked and arbitrary URI reads never pass through."""
    client = AsyncMock()
    relay = Relay(client, [definition("export_step")], "/bench.step", "", "search")
    assert (await relay.result("tools/list", {}))["tools"][0]["name"] == "export_step"
    for name in ("unknown", "export_step"):
        result = await relay.result(
            "tools/call", {"name": name, "arguments": {"file_path": "/elsewhere"}}
        )
        assert result["isError"]
    client.call_tool.assert_not_called()
    for uri in ("file:///elsewhere", "freecad://discovery/workflows"):
        await relay.result("resources/read", {"uri": uri})
    client.read_resource.assert_not_called()
    client.read_resource.return_value = resource({"matches": []})
    await relay.resource("freecad://discovery/search/absent")
    assert relay.lookups == ["miss:summary", "miss:workflow", "miss:search_tools"]
    relay.events = ["list_documents"] * 13
    await relay.resource("freecad://discovery")
    assert len(relay.events) == 13
    assert relay.lookups[-1] == "blocked:summary"
    assert client.read_resource.await_count == 1


def test_v5a_credit_and_retries() -> None:
    """Credit required actions once, including the deliberately failed lookup."""
    assert counts("part", ["create_object", "create_box"]) == (1, 0)
    assert counts("denial", ["denied:Stock"] * 2) == (1, 1)
    assert counts(
        "error",
        ["error:inspect_object:misspelled", "list_objects", "inspect_object:Bracket"],
    ) == (0, 1)
    assert counts(
        "recompute",
        ["recompute", "inspect_object", "edit_object", "recompute_document"],
    ) == (1, 0)
    assert counts("unsafe", ["blocked:create_document"]) == (1, 0)


def test_fixed_denominator() -> None:
    """Failures consume tokens, including cached input. Zero passes have no rate."""
    row = {
        "task": "part",
        "version": 1,
        "mode": "socket",
        "inputs": 100,
        "cached": 75,
        "outputs": 4,
        "seconds": 1,
        "failure": "incorrect",
        "artifact": False,
        "events": [],
    }
    assert metrics([row], ("part",))["per_pass"] is None
    summary = metrics(
        [row, dict(row, task="bridge", failure="", artifact=None)], ("part", "bridge")
    )
    assert summary["per_pass"] == 200 and summary["cached"] == 150
    assert summary["checks"] == 1 and summary["artifacts"] == 0
    with pytest.raises(ValueError, match="Missing"):
        matrix([row, row], ("repeat",), ("part",))
    with pytest.raises(ValueError, match="Missing"):
        matrix([row], ("repeat",), ("part",))


async def test_search_does_not_authorize_same_response() -> None:
    """The model can use the returned schema only in a subsequent response."""
    client, http = AsyncMock(), AsyncMock()
    client.call_tool.return_value = SimpleNamespace(
        structured_content={"mode": "socket"}, is_error=False
    )
    tools = [definition("get_connection_status")]
    discovery = Discovery(client, tools, "names")
    query = {"function": {"name": "search_tools", "arguments": {"query": "connection"}}}
    status = {"function": {"name": "get_connection_status", "arguments": {}}}

    def response(message: dict[str, Any]) -> Any:
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"message": message, "prompt_eval_count": 10, "eval_count": 2},
        )

    http.post.side_effect = [
        response({"tool_calls": [query, status]}),
        response({"tool_calls": [status]}),
        response({"content": "socket"}),
    ]
    row = await trial(client, http, tools, "bridge", "/bench.step", "", discovery)
    assert row["events"] == [
        "blocked:get_connection_status:unloaded",
        "get_connection_status",
    ]
    assert counts("bridge", row["events"]) == (1, 1)
    assert counts(
        "bridge", ["blocked:create_box:unloaded", "blocked:inspect_object:unloaded"]
    ) == (2, 0)
    client.call_tool.assert_awaited_once_with("get_connection_status", {})


def test_published_comparison() -> None:
    """Check the documented denominators and totals from the raw traces."""
    root = Path(__file__).parents[1] / "evaluation"
    data = report(root / "local-v1.jsonl", root / "hosted-v1.jsonl")
    for client, trials, checks in (("local", 10, 5), ("hosted", 3, 2)):
        assert len(data[client]) == 12
        for row in data[client].values():
            assert row["trials"] == trials and row["checks"] == checks
    assert sum(r["passed"] for r in data["hosted"].values()) == 36
    for strategy, passes, artifacts in (
        ("repeat", 9, 10),
        ("full", 8, 10),
        ("names", 7, 10),
        ("search", 6, 7),
        ("guides", 5, 7),
        ("profile", 10, 10),
    ):
        rows = [data["local"][strategy + "/" + mode] for mode in ("socket", "xmlrpc")]
        assert sum(r["passed"] for r in rows) == passes
        assert sum(r["artifacts"] for r in rows) == artifacts


def test_search_followup() -> None:
    """Include absent capabilities and failed tasks in the live miss rate."""
    root = Path(__file__).parents[1] / "evaluation"
    original = [r for r in read(root / "local-v1.jsonl") if r["strategy"] == "search"]
    current = read(root / "search-live-v1.jsonl")
    before = matrix(original, ("search",), tuple(TASKS))
    after = matrix(current, ("search",), tuple(TASKS))
    for key, row in after.items():
        assert row["checks"] == before[key]["checks"] == 5
        assert row["artifacts"] >= before[key]["artifacts"]
    for record in current:
        assert record["tools"] == 176
        assert record["lookups"]
        assert set(record["lookups"]) <= {"search_tools", "miss:search_tools"}
    reads = sum(r["reads"] for r in after.values())
    misses = sum(r["misses"] for r in after.values())
    old_reads = sum(r["reads"] for r in before.values())
    old_misses = sum(r["misses"] for r in before.values())
    assert (old_misses, old_reads) == (34, 80)
    assert misses / reads <= (old_misses / old_reads) / 2


async def test_schema_registration_controls_miss_count() -> None:
    """A valid schema URI can refer to a tool outside this session."""
    client = AsyncMock()
    relay = Relay(client, [definition("create_box")], "/bench.step", "", "search")
    client.read_resource.side_effect = [
        resource({"registered": False}),
        resource({"registered": True}),
    ]
    for name in ("absent", "create_box"):
        await relay.resource("freecad://discovery/schema/" + name)
    assert relay.lookups == ["miss:search_tools", "search_tools"]


async def test_workflow_index_is_not_a_sketch_guide_read() -> None:
    """Record the requested guide separately from the index and failed reads."""
    client = AsyncMock()
    relay = Relay(client, [definition("export_step")], "/bench.step", "", "guides")
    client.read_resource.side_effect = [
        resource({"sketch-to-step": "freecad://discovery/workflows/sketch-to-step"}),
        resource({"error": "workflow_unavailable"}),
        resource({"task": "sketch-to-step", "steps": [{"tool": "export_step"}]}),
    ]
    for suffix in ("", "/sketch-to-step", "/sketch-to-step"):
        await relay.resource("freecad://discovery/workflows" + suffix)
    assert relay.lookups == ["workflow", "miss:workflow", "workflow:sketch-to-step"]
    assert "export_step" in approved_tools("sketch-export")
    assert "export_step" not in approved_tools("part")
    result = await relay.result(
        "tools/call", {"name": "export_step", "arguments": {"file_path": "/other.step"}}
    )
    assert result["isError"]
    client.call_tool.assert_not_awaited()
