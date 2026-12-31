"""Exercise the opt-in catalog benchmark without a model or a FreeCAD process."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.report import summarize
from tests.evaluation.run_catalog import dispatch, permitted, score, trial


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


async def test_excess_requests_are_counted_without_dispatch() -> None:
    """Include calls after the sixteenth in a batch in the requested cost."""
    client = AsyncMock()
    client.call_tool.return_value = SimpleNamespace(
        is_error=False, structured_content={}
    )
    call = {"function": {"name": "list_objects", "arguments": {}}}
    http = AsyncMock()
    http.post.return_value = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {
            "message": {"tool_calls": [call] * 18},
            "prompt_eval_count": 10,
            "eval_count": 20,
        },
    )
    row = await trial(client, http, [], "large", "/bench.step")
    assert row["events"] == ["list_objects"] * 16 + ["blocked:call-limit"] * 2
    assert client.call_tool.await_count == 16
