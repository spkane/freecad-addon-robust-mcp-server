"""Exercise install recipes with disposable uv tools and FreeCAD profiles."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import pytest
from scripts.install_workbench import default_mod_directory

if TYPE_CHECKING:
    from tests.just_commands.conftest import JustRunner


def assert_status_path(output: str, expected: Path) -> None:
    """Compare the full reported path, including Git Bash conversion on Windows."""
    expected_path = str(expected)
    if os.name == "nt":
        bash = shutil.which("bash")
        assert bash is not None
        conversion = subprocess.run(  # noqa: S603 - fixed command and test path
            [bash, "-c", 'cygpath -u "$1"', "bash", expected_path],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        expected_path = conversion.stdout.strip()
    reported_path = next(
        line.split("Path: ", 1)[1].strip()
        for line in output.splitlines()
        if line.startswith("  Path: ")
    )
    assert reported_path == expected_path


class TestInstallSyntax:
    """Syntax validation tests for install commands."""

    INSTALL_COMMANDS: ClassVar[list[str]] = [
        "install::mcp-server",
        "install::mcp-server-clean",
        "install::uninstall-mcp-server",
        "install::mcp-bridge-workbench",
        "install::uninstall-mcp-bridge-workbench",
        "install::status",
        "install::uninstall",
        "install::cleanup",
    ]

    @pytest.mark.just_syntax
    @pytest.mark.parametrize("command", INSTALL_COMMANDS)
    def test_install_command_syntax(self, just: JustRunner, command: str) -> None:
        """Install command should have valid syntax."""
        result = just.dry_run(command)
        assert result.success, f"Syntax error in '{command}': {result.stderr}"

    @pytest.mark.just_syntax
    def test_server_install_python(self, just: JustRunner) -> None:
        """Install the server with the same interpreter used for development."""
        result = just.dry_run("install::mcp-server")
        assert result.success
        assert "uv tool install --python 3.13.18" in result.output

    @pytest.mark.just_syntax
    def test_workbench_installer_uses_portable_script(self, just: JustRunner) -> None:
        """The workbench recipe delegates to the platform-independent installer."""
        result = just.dry_run("install::mcp-bridge-workbench")
        assert result.success
        assert "scripts/install_workbench.py" in result.output


class TestInstallRuntime:
    """Runtime tests for install commands."""

    @pytest.fixture(autouse=True)
    def isolated_installation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Redirect nested just invocations, including default profile discovery."""
        home = tmp_path / "test home"
        home.mkdir()
        for key in ("HOME", "USERPROFILE"):
            monkeypatch.setenv(key, str(home))
        for key in (
            "APPDATA",
            "LOCALAPPDATA",
            "XDG_DATA_HOME",
            "XDG_CONFIG_HOME",
            "XDG_CACHE_HOME",
            "UV_CACHE_DIR",
            "UV_TOOL_DIR",
            "UV_TOOL_BIN_DIR",
        ):
            monkeypatch.setenv(key, str(home / key))
        # Just exports an empty Mod argument for several nested recipes. Keep
        # both the override and platform-specific default inside the sandbox.
        monkeypatch.delenv("FREECAD_INSTALL_MOD_DIR", raising=False)
        assert default_mod_directory().resolve().is_relative_to(home.resolve())
        monkeypatch.setenv("PATH", str(Path(sys.executable).parent), prepend=os.pathsep)
        monkeypatch.setenv("PATH", os.environ["UV_TOOL_BIN_DIR"], prepend=os.pathsep)

    @pytest.mark.just_runtime
    def test_workbench_installer_with_explicit_mod_directory(
        self, just: JustRunner, tmp_path: Path
    ) -> None:
        """The real just recipe installs only into the explicitly selected Mod."""
        mod_dir = tmp_path / "selected profile" / "Mod"
        result = just.run("install::mcp-bridge-workbench", str(mod_dir), timeout=120)
        assert result.success, result.output
        assert (mod_dir / "RobustMCPBridge" / "package.xml").is_file()
        assert (
            mod_dir / "RobustMCPBridge/freecad/RobustMCPBridge/__init__.py"
        ).is_file()

        # Exercise relative paths through the same native Windows CI test.
        relative_mod = tmp_path / "relative profile" / "Mod"
        try:
            relative_arg = os.path.relpath(relative_mod, just.project_root)
        except ValueError:
            pytest.skip("Temporary directory is on a different Windows drive")
        relative_result = just.run(
            "install::mcp-bridge-workbench", relative_arg, timeout=120
        )
        assert relative_result.success, relative_result.output
        assert (relative_mod / "RobustMCPBridge/package.xml").is_file()

    @pytest.mark.just_runtime
    def test_status_runs(self, just: JustRunner) -> None:
        """Status command should run and show installation status."""
        result = just.run("install::status", timeout=60)
        assert result.success, f"Status failed: {result.stderr}"
        # Should contain some expected output
        assert "Installation Status" in result.stdout

    @pytest.mark.just_runtime
    def test_relative_mod_directory_uses_invocation_directory(
        self, just: JustRunner, tmp_path: Path
    ) -> None:
        """Installation and status resolve the same path relative to the caller."""
        executable = shutil.which("just")
        assert executable is not None
        args = [executable, "--justfile", str(just.project_root / "justfile")]
        install = subprocess.run(  # noqa: S603 - fixed just command and disposable path
            [*args, "install::mcp-bridge-workbench", "profile/Mod"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert install.returncode == 0, install.stderr
        target = tmp_path / "profile/Mod/RobustMCPBridge/package.xml"
        assert target.is_file()
        status = subprocess.run(  # noqa: S603 - fixed just command and disposable path
            [*args, "install::status", "profile/Mod"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert status.returncode == 0, status.stderr
        assert_status_path(status.stdout, target.parent)

    @pytest.mark.just_runtime
    def test_status_uses_selected_mod_directory(
        self, just: JustRunner, tmp_path: Path
    ) -> None:
        """Status inspects the same explicitly selected profile as installation."""
        mod_dir = tmp_path / "selected profile" / "Mod"
        (mod_dir / "RobustMCPBridge").mkdir(parents=True)
        result = just.run("install::status", str(mod_dir), timeout=60)
        assert result.success, result.stderr
        assert "Robust MCP Bridge Workbench: INSTALLED" in result.stdout
        assert_status_path(result.stdout, mod_dir / "RobustMCPBridge")

    @pytest.mark.just_runtime
    def test_freecad_dirs_helper_runs(self, just: JustRunner) -> None:
        """Private _freecad-dirs helper should work."""
        result = just.run("install::_freecad-dirs", timeout=10)
        assert result.success, f"_freecad-dirs failed: {result.stderr}"
        # Should output shell code to set directories
        assert "MOD_DIR" in result.stdout
        assert "MACRO_DIR" in result.stdout

    @pytest.mark.just_runtime
    @pytest.mark.slow
    def test_mcp_server_install_uninstall(self, just: JustRunner) -> None:
        """MCP server install and uninstall should work."""
        executable = Path(os.environ["UV_TOOL_BIN_DIR"]) / (
            "freecad-mcp.exe" if os.name == "nt" else "freecad-mcp"
        )
        tool = Path(os.environ["UV_TOOL_DIR"]) / "freecad-robust-mcp"
        result = just.run("install::mcp-server", timeout=300)
        assert result.success, result.output
        assert tool.is_dir()
        assert executable.is_file()
        assert shutil.which("freecad-mcp") == str(executable)

        status = just.run("install::status", timeout=60)
        assert status.success, status.output
        assert "Version: freecad-mcp " in status.stdout

        uninstall = just.run("install::uninstall-mcp-server", timeout=60)
        assert uninstall.success, uninstall.output
        assert not tool.exists()
        assert not os.path.lexists(executable)

    @pytest.mark.just_runtime
    @pytest.mark.parametrize("command", ["install::uninstall", "install::cleanup"])
    def test_remove_only_selected_components(
        self, just: JustRunner, command: str
    ) -> None:
        """Cleanup additionally removes legacy files but preserves unrelated data."""
        mod = default_mod_directory()
        macro = mod.parent / "Macro"
        legacy = mod / "MCPBridge"
        legacy.mkdir(parents=True)
        macro.mkdir()
        old_macro = macro / "StartMCPBridge.FCMacro"
        old_macro.touch()
        other = mod / "OtherWorkbench"
        other.mkdir()
        other_macro = macro / "Other.FCMacro"
        other_macro.touch()
        install = just.run("install::mcp-bridge-workbench", timeout=120)
        assert install.success, install.output
        assert (mod / "RobustMCPBridge/package.xml").is_file()

        result = just.run(command, timeout=120)
        assert result.success, result.output
        assert not (mod / "RobustMCPBridge").exists()
        assert legacy.is_dir() == (command == "install::uninstall")
        assert old_macro.is_file() == (command == "install::uninstall")
        assert other.is_dir()
        assert other_macro.is_file()
