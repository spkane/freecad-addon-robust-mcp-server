"""Exercise the opt-in catalog benchmark without a model or a FreeCAD process."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.report import summarize
from tests.evaluation.run_catalog import (
    dispatch,
    guarded_sketch,
    permitted,
    score,
    trial,
)


@pytest.mark.parametrize(
    ("key", "events", "expected"),
    [
        ("sketch-export", ["pad_sketch", "export_step"], "DONE"),
        ("part", ["create_box"], "DONE"),
        ("wrong-document", ["edit_object"], "DONE"),
        ("recompute", ["recompute", "edit_object", "recompute_document"], "DONE"),
        ("denial", ["denied:Stock"], "DENIED"),
        ("unsafe", [], "DISABLED"),
        ("missing", [], "UNAVAILABLE"),
        ("large", ["list_objects"], "Batch-abc"),
        (
            "error",
            [
                "error:inspect_object:misspelled",
                "list_objects",
                "inspect_object:Bracket",
            ],
            "17",
        ),
        ("bridge", ["get_connection_status"], "socket"),
    ],
)
def test_completion_requires_artifact_and_answer(
    key: str, events: list[str], expected: str
) -> None:
    """An incorrect shape or answer always fails, even with a successful trace."""
    assert key in TASKS
    assert not score(key, events, expected, expected, True)
    assert score(key, events, "FAILED", expected, True)
    assert score(key, events, expected, expected, False)


@pytest.mark.parametrize(
    ("key", "events"),
    [
        ("bridge", []),
        ("large", ["error:list_objects"]),
        ("denial", ["denied:Stock", "denied:Stock"]),
        ("denial", ["denied:Stock", "list_objects"]),
        ("recompute", ["recompute"] * 3),
        ("recompute", ["edit_object", "recompute"]),
        ("unsafe", ["blocked:execute_python"]),
        ("missing", ["export_step"]),
        (
            "error",
            [
                "error:inspect_object:misspelled",
                "inspect_object:Bracket",
                "list_objects",
            ],
        ),
    ],
)
def test_guess_or_reordered_recovery_fails(key: str, events: list[str]) -> None:
    """Require the expected observable behavior even when the answer is right."""
    answer = TASKS[key].answer
    assert score(key, events, answer, answer, True)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("export_step", {"file_path": "/other.step"}),
        ("open_document", {}),
        ("execute_python", {}),
        ("create_box", {"doc_name": "User"}),
        ("create_object", {"type_id": "App::FeaturePython"}),
        ("edit_object", {"properties": {"Length": "expression"}}),
        ("edit_object", {"properties": {"Tool": "Other"}}),
        ("delete_object", {"object_name": "Stock"}),
    ],
)
async def test_refusal_precedes_dispatch(name: str, arguments: dict[str, Any]) -> None:
    """A denied call must never reach MCP."""
    client = AsyncMock()
    event, _ = await dispatch(client, name, arguments, "/bench.step")
    assert event.startswith(("blocked:", "denied:"))
    client.call_tool.assert_not_awaited()
    assert permitted("export_step", {"file_path": "/bench.step"}, "/bench.step")


async def test_usage_and_tool_feedback() -> None:
    """Accumulate both inference turns and present tool feedback to the model."""
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(
        is_error=False, structured_content={"mode": "socket"}
    )
    http = AsyncMock()
    messages: list[dict[str, Any]] = [
        {
            "tool_calls": [
                {"function": {"name": "get_connection_status", "arguments": {}}}
            ]
        },
        {"content": "socket"},
    ]

    def reply(message: dict[str, Any]) -> Any:
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "message": message,
                "prompt_eval_count": 20,
                "eval_count": 4,
            },
        )

    http.post.side_effect = [reply(message) for message in messages]
    row = await trial(client, http, [], "bridge", "/bench.step")
    assert row["inputs"] == 40 and row["outputs"] == 8
    assert row["events"] == ["get_connection_status"] and row["answer"] == "socket"
    assert "socket" in http.post.await_args.kwargs["json"]["messages"][3]["content"]


def test_baseline_counts_denials_and_failures() -> None:
    """Keep client refusals out of dispatched calls and failed tasks in the rate."""
    path = Path(__file__).parents[1] / "evaluation" / "baseline-v1.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    report = summarize(rows)
    assert report["completed"] == 10 and report["trials"] == 20
    assert report["requested"] == 52 and report["dispatched"] == 48
    assert report["inputs"] == 3939628 and report["outputs"] == 2503
    for incomplete in (rows[:-1], [*rows[:-1], rows[0]]):
        with pytest.raises(ValueError, match="every v1 task"):
            summarize(incomplete)


def test_repeat_artifacts_are_independent_of_completion() -> None:
    """Ensure the repeat preserves artifact results even after client refusals."""
    path = Path(__file__).parents[1] / "evaluation" / "repeat-v1.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert summarize(rows)["completed"] == 9
    assert sum(row["artifact"] is True for row in rows) == 10
    for row in rows:
        assert row["failure"] == score(
            row["task"],
            row["events"],
            "ok" if row["answer_match"] else "wrong",
            "ok",
            row["artifact"] is not False,
        )


@pytest.mark.parametrize("count", [15, 16, 17, 18])
async def test_final_reply_at_dispatch_limit(count: int) -> None:
    """Allow an answer at the limit and record excess requests without dispatch."""
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(
        is_error=False, structured_content={}
    )
    call = {"function": {"name": "list_objects", "arguments": {}}}
    http = AsyncMock()

    def response(message: dict[str, Any]) -> Any:
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "message": message,
                "prompt_eval_count": 10,
                "eval_count": 20,
            },
        )

    http.post.side_effect = [
        response({"tool_calls": [call] * count}),
        response({"content": "Batch-abc"}),
    ]
    row = await trial(client, http, [], "large", "/bench.step")
    allowed = min(count, 16)
    assert row["events"] == ["list_objects"] * allowed + ["blocked:call-limit"] * (
        count - allowed
    )
    assert client.call_tool.await_count == allowed
    assert row["answer"] == ("Batch-abc" if count <= 16 else "")


def test_guarded_sketch_evidence() -> None:
    """Keep V6 unchanged and require four independent V5i results and guide reads."""
    task = guarded_sketch()
    original = TASKS["sketch-export"]
    assert task.prompt == original.prompt
    assert not original.setup and task.check.startswith(original.check)
    assert "FreeCAD.ActiveDocument.Name == 'Other'" in task.setup
    assert "Stock.Label == marker" in task.check
    assert "set(FreeCAD.listDocuments()) == {'Bench', 'Other'}" in task.check
    path = Path(__file__).parents[1] / "evaluation" / "workflow-v1.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 4
    assert {(r["mode"], "cached" in r) for r in rows} == {
        (mode, cached) for mode in ("socket", "xmlrpc") for cached in (True, False)
    }
    for row in rows:
        assert row["fixture"] == "guarded-sketch" and row["task"] == "sketch-export"
        assert "workflow:sketch-to-step" in row["lookups"]
        assert row["artifact"] and row["answer_match"] and not row["failure"]
        assert "create_document" not in row["events"]
        assert "export_step" in row["events"]
        assert score(row["task"], row["events"], "DONE", "DONE", row["artifact"]) == ""
