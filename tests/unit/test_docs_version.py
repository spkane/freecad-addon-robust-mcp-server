"""Test documentation deployment version selection without publishing."""

import os
import subprocess  # nosec B404 - run the repository's version selection step
from pathlib import Path

import pytest
import yaml


@pytest.mark.parametrize(
    ("event", "ref_type", "ref", "version", "expected"),
    [
        ("push", "branch", "main", "", "latest"),
        ("push", "tag", "robust-mcp-server-v1.2.3-rc1", "", "1.2.3-rc1"),
        ("workflow_dispatch", "branch", "main", "dev", "dev"),
        ("workflow_dispatch", "branch", "main", "dev\nset_latest=true", None),
        ("workflow_dispatch", "branch", "main", "--push", None),
        ("push", "tag", "robust-mcp-server-v$(echo example)", "", None),
    ],
)
def test_doc_version(
    tmp_path: Path,
    event: str,
    ref_type: str,
    ref: str,
    version: str,
    expected: str | None,
) -> None:
    """Only safe version labels may reach the deployment job outputs."""
    workflow = Path(__file__).resolve().parents[2] / ".github/workflows/docs.yaml"
    jobs = yaml.safe_load(workflow.read_text())["jobs"]
    script = next(
        step["run"]
        for job in jobs.values()
        for step in job["steps"]
        if step.get("id") == "version"
    )
    assert "${{" not in script
    result = subprocess.run(  # nosec B603  # noqa: S603 - repository script
        ["bash", "-eu", "-c", script],  # noqa: S607
        cwd=tmp_path,
        env={
            **os.environ,
            "GITHUB_EVENT_NAME": event,
            "GITHUB_REF_TYPE": ref_type,
            "GITHUB_REF_NAME": ref,
            "INPUT_VERSION": version,
            "INPUT_SET_LATEST": "false",
            "GITHUB_OUTPUT": "output",
        },
        check=False,
    )
    output = tmp_path / "output"
    if expected is None:
        assert result.returncode != 0
        assert not output.exists()
    else:
        assert result.returncode == 0
        latest = "true" if event == "push" and ref_type == "branch" else "false"
        assert output.read_text().splitlines() == [
            f"version={expected}",
            f"set_latest={latest}",
        ]
