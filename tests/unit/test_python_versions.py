"""Keep package metadata and independently provisioned interpreters aligned."""

import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PIN = (ROOT / ".python-version").read_text().strip()


def test_project_python_versions() -> None:
    """The default runtime must also exercise the lowest supported version."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    mise = tomllib.loads((ROOT / ".mise.toml").read_text())
    minor = PIN.rsplit(".", 1)[0]
    assert mise["tools"]["python"] == PIN
    assert project["project"]["requires-python"] == f">={PIN}"
    assert project["tool"]["mypy"]["python_version"] == minor
    assert project["tool"]["ruff"]["target-version"] == "py" + minor.replace(".", "")


def test_python_build_and_release_environments() -> None:
    """Both Docker stages and isolated release jobs must use the project pin."""
    docker = (ROOT / "Dockerfile").read_text()
    image = f"python:{PIN}-alpine"
    assert re.findall(r"^FROM (python:\S+)", docker, re.MULTILINE) == [image, image]
    assert f'org.opencontainers.image.base.name="{image}"' in docker
    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    assert hooks["default_language_version"]["python"] == f"python{PIN}"
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/mcp-server-release.yaml").read_text()
    )
    install = workflow["jobs"]["test-install"]
    assert "python-version" not in install["strategy"]["matrix"]
    assert any(f"--python {PIN}" in step.get("run", "") for step in install["steps"])
