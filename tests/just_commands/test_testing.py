"""Tests for testing module just commands.

These tests verify that test commands work correctly.
Note: We avoid running integration tests here to prevent recursion.
"""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import pytest

from tests.just_commands.conftest import assert_command_executed

if TYPE_CHECKING:
    from tests.just_commands.conftest import JustRunner


class TestTestingSyntax:
    """Syntax validation tests for testing commands."""

    TESTING_COMMANDS: ClassVar[list[str]] = [
        "testing::unit",
        "testing::cov",
        "testing::quick",
        "testing::integration",
        "testing::verbose",
        "testing::all",
        "testing::watch",
        "testing::check-deps",
        "testing::integration-freecad-auto",
        "testing::just-syntax",
        "testing::just-runtime",
        "testing::just-all",
        "testing::just-release",
        "testing::release-test",
        "testing::integration-headless-release",
        "testing::integration-gui-release",
        "testing::kill-bridge",
    ]

    @pytest.mark.just_syntax
    @pytest.mark.parametrize("command", TESTING_COMMANDS)
    def test_testing_command_syntax(self, just: JustRunner, command: str) -> None:
        """Testing command should have valid syntax."""
        result = just.dry_run(command)
        assert result.success, f"Syntax error in '{command}': {result.stderr}"


class TestTestingRuntime:
    """Runtime tests for testing commands.

    Note: We use --collect-only or run minimal tests to avoid
    long execution times and recursion issues.
    """

    @pytest.mark.just_runtime
    @pytest.mark.parametrize(
        ("process_name", "expected"),
        [
            ("FreeCADThumbnai", 0),
            ("freecad", 1),
            ("FreeCADCmd", 1),
            ("FreeCAD.exe", 1),
            ("freecad-python3", 1),
            ("freecadcmd-python3", 1),
            ("freecadcmd-pyth", 1),
        ],
    )
    def test_wait_for_freecad_exit_matches_application_names(
        self, process_name: str, expected: int
    ) -> None:
        """Thumbnail helpers must not block cleanup; running FreeCAD must."""
        helper = Path(__file__).resolve().parents[2] / "scripts/bridge-helpers.sh"
        result = subprocess.run(  # noqa: S603
            [
                "/bin/bash",
                "-c",
                """
                . "$1"
                pgrep() {
                    [ "$1" = "-ix" ] || return 2
                    printf '%s\\n' "$2" >/dev/null
                    printf '%s\\n' "$PROCESS_NAME" | grep -Eix "$2" >/dev/null
                }
                sleep() { :; }
                wait_for_freecad_exit 1
                """,
                "bash",
                str(helper),
            ],
            env={**os.environ, "PROCESS_NAME": process_name},
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == expected, result.stdout + result.stderr

    @pytest.mark.just_runtime
    @pytest.mark.parametrize(
        ("mode", "executable"),
        [("gui", "FreeCAD.exe"), ("headless", "FreeCADCmd.exe")],
    )
    @pytest.mark.parametrize(
        "installations",
        [
            ("FreeCAD 1.0",),
            ("FreeCAD 1.1",),
            ("FreeCAD",),
            ("FreeCAD 1.1", "FreeCAD 1.0", "FreeCAD"),
        ],
    )
    def test_freecad_executable_finds_windows_installation(
        self, tmp_path: Path, mode: str, executable: str, installations: tuple[str, ...]
    ) -> None:
        """Find FreeCAD under Program Files when it is absent from PATH."""
        helper = Path(__file__).resolve().parents[2] / "scripts/bridge-helpers.sh"
        candidates = [tmp_path / name / "bin" / executable for name in installations]
        for candidate in candidates:
            candidate.parent.mkdir(parents=True)
            candidate.write_text("")
            candidate.chmod(0o755)
        result = subprocess.run(  # noqa: S603
            [
                "/bin/bash",
                "-c",
                'OSTYPE=msys; . "$1"; find_freecad_executable "$2"',
                "bash",
                str(helper),
                mode,
            ],
            env={"PATH": str(tmp_path), "PROGRAMFILES": str(tmp_path)},
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == str(candidates[0])

    @pytest.mark.just_runtime
    @pytest.mark.parametrize("mode", ["gui", "headless"])
    def test_missing_freecad_executable_reports_error(
        self, tmp_path: Path, mode: str
    ) -> None:
        """Executable discovery must report a clear error when PATH is empty."""
        helper = Path(__file__).resolve().parents[2] / "scripts/bridge-helpers.sh"
        result = subprocess.run(  # noqa: S603
            [
                "/bin/bash",
                "-c",
                'OSTYPE=msys; . "$1"; find_freecad_executable "$2"',
                "bash",
                str(helper),
                mode,
            ],
            env={"PATH": str(tmp_path)},
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0
        assert f"FreeCAD {mode} executable not found" in result.stderr

    @pytest.mark.just_runtime
    @pytest.mark.parametrize(
        "command",
        [
            "testing::integration-headless-release",
            "testing::integration-gui-release",
            "testing::integration-freecad-auto",
        ],
    )
    @pytest.mark.parametrize("port", [9875, 9876])
    def test_release_integration_refuses_occupied_port(
        self, just: JustRunner, command: str, port: int
    ) -> None:
        """An unrelated listener must be left running before release tests start."""
        with socket.socket() as listener:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError:
                pytest.skip(f"Port {port} is already occupied")
            listener.listen()
            result = just.run(command, timeout=15)
            assert not result.success
            assert "already" in result.output and "port" in result.output
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                pass

    @pytest.mark.just_syntax
    @pytest.mark.parametrize(
        "command",
        [
            "testing::integration-headless-release",
            "testing::integration-gui-release",
            "testing::integration-freecad-auto",
        ],
    )
    def test_integration_cleanup_targets_started_process(
        self, just: JustRunner, command: str
    ) -> None:
        """Automatic test runners must not terminate arbitrary port owners."""
        result = just.dry_run(command)
        assert result.success
        assert 'stop_owned_freecad "$FREECAD_PID"' in result.output
        assert "graceful_kill_bridge_ports" not in result.output
        assert "kill_port" not in result.output
        assert "is_bridge_running 9875 verbose" in result.output
        assert result.output.index("require_bridge_pairing") < result.output.index(
            "FREECAD_CMD=$(find_freecad_executable"
        )

    @pytest.mark.just_runtime
    @pytest.mark.parametrize(
        "command",
        ["testing::integration-headless-release", "testing::integration-gui-release"],
    )
    def test_release_uses_temporary_profile(
        self, just: JustRunner, tmp_path: Path, command: str
    ) -> None:
        """Exercise the install and exit trap without opening ports or starting FreeCAD."""
        rendered = just.dry_run(command)
        assert rendered.success
        script = rendered.output
        assert '--user-cfg "$RELEASE_PROFILE/user.cfg"' in script
        assert '--system-cfg "$RELEASE_PROFILE/system.cfg"' in script
        # Keep the actual exit trap and installation. Skip local pairing and
        # simulate a startup failure immediately after the workbench is ready.
        setup = script[: script.index("if is_port_in_use")]
        install = script[
            script.index("RELEASE_PROFILE=$(mktemp") : script.index("FREECAD_CMD=$(")
        ]
        result = subprocess.run(  # noqa: S603 - checked release recipe
            [
                "/bin/bash",
                "-c",
                setup
                + install
                + """
                test "$FREECAD_USER_HOME" = "$FREECAD_USER_DATA"
                test -d "$FREECAD_USER_TEMP"
                test -f "$FREECAD_USER_DATA/Mod/RobustMCPBridge/package.xml"
                echo "$FREECAD_USER_DATA" > "$TMPDIR/installed-profile"
                # GUI shutdown tests run in a child process after early cleanup.
                if [[ "$EARLY_CLEANUP" == 1 ]]; then
                    cleanup
                    test -z "${FREECAD_USER_HOME-}${FREECAD_USER_DATA-}${FREECAD_USER_TEMP-}"
                    test ! -e "$(cat "$TMPDIR/installed-profile")"
                fi
                exit 42
            """,
            ],
            cwd=just.project_root,
            env={
                **os.environ,
                "EARLY_CLEANUP": "1" if command.endswith("gui-release") else "0",
                "TMPDIR": str(tmp_path),
                "HOME": str(tmp_path),
                "XDG_DATA_HOME": str(tmp_path),
                "APPDATA": str(tmp_path),
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert result.returncode == 42, result.stdout + result.stderr
        profile = Path((tmp_path / "installed-profile").read_text().strip())
        assert profile.parent == tmp_path
        assert not profile.exists()

    @pytest.mark.just_runtime
    @pytest.mark.parametrize("cwd", [".", "just"])
    def test_readiness_probe_reports_failure_only_in_verbose_mode(
        self, cwd: str
    ) -> None:
        """A failed authenticated probe exposes its exception on request."""
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        helper = Path(__file__).resolve().parents[2] / "scripts/bridge-helpers.sh"
        env = {
            **os.environ,
            "FREECAD_SOCKET_HOST": "127.0.0.1",
            "FREECAD_BRIDGE_CLIENT_ID": "readiness-test",
            "FREECAD_BRIDGE_SECRET": "61" * 32,
        }
        for mode in ("quiet", "verbose"):
            result = subprocess.run(  # noqa: S603
                [
                    "/bin/bash",
                    "-c",
                    '. "$1"; is_bridge_running "$2" "$3"',
                    "bash",
                    str(helper),
                    str(port),
                    mode,
                ],
                env=env,
                cwd=helper.parent.parent / cwd,
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
            assert result.returncode != 0
            if mode == "verbose":
                assert "ConnectionRefusedError" in result.stderr
            else:
                assert not result.stdout and not result.stderr

    @pytest.mark.just_runtime
    def test_kill_bridge_targets_default_ports(self, just: JustRunner) -> None:
        """Record intended port operations without terminating local listeners."""
        recipe = just.dry_run("testing::kill-bridge")
        assert recipe.success
        assert "force_kill_bridge_ports" in recipe.output
        helper = just.project_root / "scripts/bridge-helpers.sh"
        result = subprocess.run(  # noqa: S603 - use a recording function
            [
                "/bin/bash",
                "-c",
                """
                . "$1"
                kill_port() { echo "$@"; }
                force_kill_bridge_ports
            """,
                "bash",
                str(helper),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.splitlines() == ["9875 -9", "9876 -9"]

    @pytest.mark.just_runtime
    def test_unit_command_recognizes_pytest(self, just: JustRunner) -> None:
        """Unit test command should at least recognize pytest."""
        # Run with --collect-only to just validate pytest setup
        result = just.run(
            "testing::unit",
            timeout=60,
            env={"PYTEST_ADDOPTS": "--collect-only -q"},
        )
        # Should at least find some tests or run without error
        assert_command_executed(result, "testing::unit")

    @pytest.mark.just_runtime
    def test_quick_command_recognizes_markers(self, just: JustRunner) -> None:
        """Quick test command should recognize the 'not slow' marker."""
        result = just.run(
            "testing::quick",
            timeout=60,
            env={"PYTEST_ADDOPTS": "--collect-only -q"},
        )
        assert_command_executed(result, "testing::quick")

    @pytest.mark.just_runtime
    def test_gui_release_sequencing(self, just: JustRunner) -> None:
        """Verify integration-gui-release shutdown sequencing and standalone test selection."""
        dryRunResult = just.dry_run("testing::integration-gui-release")
        assert dryRunResult.success, (
            f"Dry-run failed for integration-gui-release: {dryRunResult.stderr}"
        )

        # just --dry-run writes the expanded script to stderr
        scriptText = dryRunResult.output

        # --- Verify first pytest run filters out standalone tests ---
        assert '-m "not standalone_freecad"' in scriptText, (
            "First pytest run must exclude standalone_freecad tests"
        )

        # --- Verify shutdown sequence order ---
        # Find positions of critical operations after stopping FreeCAD.
        # Use the "Stopping FreeCAD" marker to anchor past the function
        # definition, trap registrations, and comments that also mention cleanup.
        stopMarker = "Stopping FreeCAD for standalone tests"
        stopPos = scriptText.find(stopMarker)
        assert stopPos != -1, "Recipe must log 'Stopping FreeCAD for standalone tests'"

        cleanupPos = scriptText.find("cleanup", stopPos)
        assert cleanupPos != -1, "cleanup call not found after stop marker"

        startedFalsePos = scriptText.find('FREECAD_PID=""', stopPos)
        assert startedFalsePos != -1, "FREECAD_PID reset not found after stop marker"

        portsPos = scriptText.find("wait_for_ports_free", stopPos)
        assert portsPos != -1, "wait_for_ports_free not found after stop marker"

        exitPos = scriptText.find("wait_for_freecad_exit", stopPos)
        assert exitPos != -1, "wait_for_freecad_exit not found after stop marker"

        assert cleanupPos < startedFalsePos, (
            "cleanup must be called before resetting FREECAD_PID"
        )
        assert startedFalsePos < portsPos, (
            "FREECAD_PID must be reset before wait_for_ports_free"
        )
        assert portsPos < exitPos, (
            "wait_for_ports_free must be called before wait_for_freecad_exit"
        )

        # --- Verify standalone tests are conditional on prior success ---
        standaloneGuard = 'if [ "$TEST_EXIT_CODE" -eq 0 ]'
        assert standaloneGuard in scriptText, (
            "Standalone tests must be guarded by TEST_EXIT_CODE == 0 check"
        )

        # The standalone pytest must target test_shutdown_crash.py specifically
        assert "test_shutdown_crash.py" in scriptText, (
            "Standalone pytest must target test_shutdown_crash.py"
        )

        # The guard must appear after wait_for_freecad_exit
        guardPos = scriptText.find(standaloneGuard)
        assert guardPos != -1, "TEST_EXIT_CODE guard not found in scriptText"
        assert guardPos > exitPos, (
            "Standalone test guard must come after wait_for_freecad_exit"
        )
