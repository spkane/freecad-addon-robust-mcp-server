"""Verify CAM candidate checks cannot be bypassed by publication jobs."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _workflow(name: str) -> dict:
    """Read a repository-owned GitHub Actions workflow."""
    return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())


def test_server_publication_depends_on_cam_artifact_gate() -> None:
    """Image publication and PyPI publication wait for the artifact gate."""
    jobs = _workflow("mcp-server-release.yaml")["jobs"]
    assert "cam-release-gate" in jobs["container-candidate"]["needs"]
    assert "container-candidate" in jobs["docker-release"]["needs"]
    for publication in ("publish-pypi", "publish-testpypi"):
        assert "container-candidate" in jobs[publication]["needs"]
    assert not jobs["cam-release-gate"].get("continue-on-error", False)
    gate_steps = jobs["cam-release-gate"]["steps"]
    gate = next(
        step
        for step in gate_steps
        if step.get("uses") == "./.github/actions/test-cam-release"
    )
    assert not gate.get("continue-on-error", False)


def test_workbench_archive_gate_precedes_release() -> None:
    """The exact uploaded archive is exercised before the release is published."""
    jobs = _workflow("mcp-workbench-release.yaml")["jobs"]
    assert jobs["prepare"]["permissions"] == {"contents": "read"}
    assert jobs["cam-release-gate"]["permissions"] == {"contents": "read"}
    assert "prepare" in jobs["cam-release-gate"]["needs"]
    assert "cam-release-gate" in jobs["validate-and-release"]["needs"]
    gate = jobs["cam-release-gate"]
    assert not gate.get("continue-on-error", False)
    step = next(
        step
        for step in gate["steps"]
        if step.get("uses") == "./.github/actions/test-cam-release"
    )
    assert not step.get("continue-on-error", False)
    assert step["with"]["workbench-archive"].startswith("workbench-candidate/")
    assert any(
        step.get("name") == "Download tested workbench archives"
        for step in jobs["validate-and-release"]["steps"]
    )


def test_component_releases_share_serial_publication_group() -> None:
    """Both component workflows serialize all publication and inventory work."""
    server = _workflow("mcp-server-release.yaml")
    workbench = _workflow("mcp-workbench-release.yaml")
    assert server["concurrency"]["group"] == workbench["concurrency"]["group"]
    assert server["concurrency"].get("cancel-in-progress") is False
    assert workbench["concurrency"].get("cancel-in-progress") is False


def test_staging_and_inventory_reconciliation_precede_publication() -> None:
    """Reconciliation and durable staging happen before external publication."""
    server = _workflow("mcp-server-release.yaml")["jobs"]
    assert "stage-server-release" in server["docker-release"]["needs"]
    assert "container-candidate" in server["stage-server-release"]["needs"]
    gate_steps = server["cam-release-gate"]["steps"]
    check = next(
        i
        for i, step in enumerate(gate_steps)
        if re.search(r"manage_cam_inventory check(?:\s|$)", step.get("run", ""))
    )
    exercise = next(
        i
        for i, step in enumerate(gate_steps)
        if step.get("uses") == "./.github/actions/test-cam-release"
    )
    assert gate_steps[check]["run"].startswith("python3 ")
    assert check < exercise
    stage_steps = server["stage-server-release"]["steps"]
    stage_check = next(
        i
        for i, step in enumerate(stage_steps)
        if re.search(r"manage_cam_inventory check(?:\s|$)", step.get("run", ""))
    )
    stage = next(
        i
        for i, step in enumerate(stage_steps)
        if "gh release create" in step.get("run", "")
    )
    assert stage_check < stage
    assert server["update-cam-inventory"]["needs"] == ["create-github-release"]
    assert server["update-cam-inventory"]["if"] == (
        "always() && needs.create-github-release.result == 'success'"
    )
    workbench = _workflow("mcp-workbench-release.yaml")["jobs"]
    steps = workbench["validate-and-release"]["steps"]
    positions = {step.get("name"): i for i, step in enumerate(steps)}
    assert (
        positions["Recheck reviewed inventory before staging"]
        < positions["Stage GitHub Release"]
        < positions["Create GitHub Release"]
    )
    gate_steps = workbench["cam-release-gate"]["steps"]
    gate_positions = {step.get("name"): i for i, step in enumerate(gate_steps)}
    assert (
        gate_positions["Reconcile published CAM releases with reviewed inventory"]
        < gate_positions["Exercise the exact workbench archive and candidate wheel"]
    )
    assert workbench["update-cam-inventory"]["needs"] == ["validate-and-release"]
    for job in (server["update-cam-inventory"], workbench["update-cam-inventory"]):
        assert job["permissions"] == {"contents": "write", "pull-requests": "write"}


def test_reviewed_inventory_rechecked_before_each_publication() -> None:
    """Inventory changes during a release stop each publication step."""
    server = _workflow("mcp-server-release.yaml")["jobs"]
    for job_name, publication in (
        ("docker-release", "Promote the tested digest"),
        ("publish-pypi", "Publish to PyPI"),
        ("publish-testpypi", "Publish to TestPyPI"),
        ("create-github-release", "Create GitHub Release"),
    ):
        steps = server[job_name]["steps"]
        check = next(
            i
            for i, step in enumerate(steps)
            if "manage_cam_inventory check-current" in step.get("run", "")
        )
        publish = next(
            i for i, step in enumerate(steps) if step.get("name") == publication
        )
        assert check < publish
    steps = _workflow("mcp-workbench-release.yaml")["jobs"]["validate-and-release"][
        "steps"
    ]
    check = next(
        i
        for i, step in enumerate(steps)
        if "manage_cam_inventory check-current" in step.get("run", "")
    )
    publish = next(
        i for i, step in enumerate(steps) if step.get("name") == "Create GitHub Release"
    )
    assert check < publish


@pytest.mark.parametrize(
    ("workflow", "staging", "publishing", "assets"),
    [
        (
            "mcp-server-release.yaml",
            "stage-server-release",
            "create-github-release",
            ("dist/*",),
        ),
        (
            "mcp-workbench-release.yaml",
            "validate-and-release",
            "validate-and-release",
            (".zip", ".tar.gz"),
        ),
    ],
)
def test_component_releases_publish_the_staged_artifacts(
    workflow: str, staging: str, publishing: str, assets: tuple[str, ...]
) -> None:
    """Publication must preserve the draft's tested assets and CAM marker."""
    jobs = _workflow(workflow)["jobs"]
    stage = next(
        step["run"]
        for step in jobs[staging]["steps"]
        if "gh release create" in step.get("run", "")
    )
    assert "--draft" in stage and "--verify-tag" in stage
    assert "--prerelease=" in stage and "--generate-notes" in stage
    assert "--notes-file" in stage and "cam-gate-v1.json" in stage
    assert all(asset in stage for asset in assets)
    publish = next(
        step
        for step in jobs[publishing]["steps"]
        if step.get("name") == "Create GitHub Release"
    )
    assert (
        publish["run"]
        == 'gh release edit "$GITHUB_REF_NAME" --verify-tag --draft=false'
    )


def test_freecad_setup_extracts_only_verified_download() -> None:
    """An extracted tree from a previous run must never bypass digest verification."""
    action = yaml.safe_load(
        (ROOT / ".github/actions/setup-freecad/action.yaml").read_text()
    )
    steps = action["runs"]["steps"]
    assert not any(step.get("uses", "").startswith("actions/cache@") for step in steps)
    commands = "\n".join(step.get("run", "") for step in steps)
    assert (
        commands.index("curl -L")
        < commands.index("sha256sum --check")
        < commands.index("chmod +x FreeCAD.AppImage")
        < commands.index("test ! -e squashfs-root")
        < commands.index("./FreeCAD.AppImage --appimage-extract")
    )
