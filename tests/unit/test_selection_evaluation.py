"""Offline checks for the V5c tool choice probe."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from freecad_mcp.tools.catalog import TOOLS
from tests.evaluation import selection


def test_single_proposal_only() -> None:
    """Reject unknown, absent or multiple calls without recording arguments."""
    names = {"create_box"}
    call = {"function": {"name": "create_box", "arguments": {"length": 15}}}
    assert selection.proposal({}, names) == "none"
    assert selection.proposal({"tool_calls": [call, call]}, names) == "multiple"
    assert selection.proposal({"tool_calls": [call]}, names) == "create_box"
    assert selection.proposal({"tool_calls": [call]}, set()) == "unknown"


@pytest.mark.asyncio
async def test_selection_requests(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Check prompt isolation, live help, token accounting and redaction offline."""
    post = AsyncMock(
        return_value=Mock(
            json=Mock(
                return_value={
                    "message": {
                        "content": "private",
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "unlisted",
                                    "arguments": {"path": "private"},
                                }
                            }
                        ],
                    },
                    "prompt_eval_count": 55,
                    "eval_count": 7,
                }
            )
        )
    )
    monkeypatch.setattr(selection.httpx2.AsyncClient, "post", post)
    await selection.measure(selection.CASES)
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert post.await_count == len(selection.CASES)
    for (name, task), request, row in zip(
        selection.CASES.items(), post.await_args_list, rows, strict=True
    ):
        payload = request.kwargs["json"]
        assert payload["messages"] == [
            {"role": "system", "content": selection.mcp.instructions},
            {"role": "user", "content": "Propose one tool call. " + task},
        ]
        tools = {
            entry["function"]["name"]: entry["function"] for entry in payload["tools"]
        }
        assert len(tools) == 176
        assert tools[name]["description"] and tools[name]["parameters"]
        assert row == {
            "version": 1,
            "expected": name,
            "selected": "unknown",
            "prompt": 55,
            "generated": 7,
        }


@pytest.mark.parametrize(
    "variant", ["baseline", "initial", "compact", "holdout-baseline", "holdout-compact"]
)
def test_selection_trace(variant: str) -> None:
    """Keep one sanitized, measured response per fixed selection task."""
    path = Path(selection.__file__).with_name(f"selection-{variant}-v1.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    cases = selection.HOLDOUT if variant.startswith("holdout-") else selection.CASES
    assert [row["expected"] for row in rows] == list(cases)
    for row in rows:
        assert set(row) == {"version", "expected", "selected", "prompt", "generated"}
        assert row["version"] == 1
        assert row["prompt"] > 0 and row["generated"] >= 0
        assert row["selected"] in TOOLS or row["selected"] in {
            "none",
            "multiple",
            "unknown",
        }
