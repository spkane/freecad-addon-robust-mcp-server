"""Regression checks for the GUI workflow's nested shell script."""

import subprocess
import sys
from pathlib import Path
from textwrap import dedent
from unittest.mock import MagicMock

import pytest

from tests.integration import gui_probe


def test_gui_container_script_has_no_unescaped_single_quotes() -> None:
    """A single quote would end the host shell's quoted container script."""
    workflow = (
        Path(__file__).resolve().parents[2] / ".github/workflows/test-gui.yaml"
    ).read_text(encoding="utf-8")
    script = workflow.split("/bin/bash -c '\n", 1)[1].split("\n            '", 1)[0]
    assert "'" not in script


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ({"success": True, "result": True}, True),
        ({"success": True, "result": False}, False),
        ({"success": False, "result": True}, False),
        ({"success": True}, False),
    ],
)
def test_gui_probe_checks_execution_and_gui_result(
    monkeypatch: pytest.MonkeyPatch, response: object, expected: bool
) -> None:
    """A successful request alone must not establish that the GUI is active."""
    proxy = MagicMock()
    proxy.execute.return_value = response
    monkeypatch.setattr(gui_probe, "integration_proxy", lambda: proxy)
    assert gui_probe.gui_is_ready() is expected


@pytest.mark.skipif(sys.platform == "win32", reason="The GUI workflow runs on Ubuntu")
@pytest.mark.parametrize("outcome", ["success", "failure", "cancelled", "skipped"])
def test_weekly_summary(outcome: str, tmp_path: Path) -> None:
    """Run the report step and distinguish an interrupted GUI run from no run."""
    workflow = (
        Path(__file__).resolve().parents[2] / ".github/workflows/test-gui.yaml"
    ).read_text(encoding="utf-8")
    step = workflow.split("      - name: Report canary result", 1)[1].split(
        "\n      - ", 1
    )[0]
    script = dedent(step.split("run: |\n", 1)[1])
    summary = tmp_path / "summary.md"
    subprocess.run(
        ["/bin/bash", "-eo", "pipefail"],
        input=script,
        text=True,
        check=True,
        env={
            "REQUESTED_TAG": "weekly-2026.12.30",
            "SELECTED_TAG": "weekly-2026.12.23",
            "JOB_STATUS": "failure" if outcome == "skipped" else outcome,
            "TEST_OUTCOME": outcome,
            "GITHUB_STEP_SUMMARY": str(summary),
        },
    )
    report = summary.read_text(encoding="utf-8")
    assert "Requested: weekly-2026.12.30" in report
    assert "Selected: weekly-2026.12.23" in report
    assert "**Fallback**" in report
    if outcome == "skipped":
        assert "GUI step did not run" in report
    else:
        assert f"weekly-2026.12.23 ({outcome})" in report
