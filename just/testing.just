# Testing commands
# Usage: just testing::unit, just testing::integration, etc.

# Project root directory (justfile_directory() returns the main justfile's directory)
project_root := justfile_directory()

# Run unit tests only (excludes integration tests)
unit:
    uv run pytest {{project_root}}/tests/unit

# Run tests with coverage (excludes integration tests)
# Note: Uses bash script to ensure .coverage file is created in project root
cov:
    #!/usr/bin/env bash
    set -euo pipefail
    cd "{{project_root}}"
    uv run pytest tests/unit --cov=freecad_mcp --cov-report=term-missing --cov-report=html:htmlcov

# Run tests without slow markers (excludes integration tests)
quick:
    uv run pytest {{project_root}}/tests/unit -m "not slow"

# Run only integration tests (requires running FreeCAD Robust MCP Bridge)
integration:
    uv run pytest {{project_root}}/tests/integration -v

# Run tests with verbose output (excludes integration tests)
verbose:
    uv run pytest {{project_root}}/tests/unit -v --tb=long

# Run all tests including integration (auto-starts FreeCAD headless)
# Runs unit tests first (no FreeCAD needed), then delegates to integration-freecad-auto
all:
    #!/usr/bin/env bash
    set -euo pipefail

    echo "Running unit tests..."
    echo ""
    uv run pytest "{{project_root}}/tests/unit" -v

    echo ""
    echo "Unit tests passed! Now running integration tests..."
    echo ""

    # Delegate to integration-freecad-auto for FreeCAD lifecycle management
    just testing::integration-freecad-auto

# Run tests in watch mode (re-runs on file changes)
# Note: --config specifies .pytest-watch.cfg to avoid pytest-watch parsing
# pyproject.toml as INI (it fails on valid TOML [[array.tables]] syntax)
watch:
    #!/usr/bin/env bash
    set -euo pipefail

    echo ""
    echo "========================================"
    echo "  WATCH MODE - Running initial tests..."
    echo "========================================"
    echo ""

    uv run pytest-watch \
        --config "{{project_root}}/.pytest-watch.cfg" \
        --afterrun "echo '' && echo '========================================' && echo '  WATCHING for file changes...' && echo '  Press Ctrl+C to exit watch mode' && echo '========================================' && echo ''" \
        "{{project_root}}/tests/unit"

# Run integration tests with automatic FreeCAD headless startup
integration-freecad-auto:
    #!/usr/bin/env bash
    set -euo pipefail

    # Source shared bridge helper functions
    . "{{project_root}}/scripts/bridge-helpers.sh"

    # Track whether we started FreeCAD (so cleanup knows to stop it)
    FREECAD_PID=""

    # Cleanup function to ensure FreeCAD is stopped
    cleanup() {
        if [ -n "$FREECAD_PID" ]; then
            echo ""
            echo "Stopping FreeCAD..."
            stop_owned_freecad "$FREECAD_PID"
        fi
    }

    # Set trap: EXIT runs cleanup on normal exit, INT/TERM run cleanup then exit
    trap cleanup EXIT
    trap 'cleanup; exit 130' INT
    trap 'cleanup; exit 143' TERM

    echo "Starting FreeCAD headless server for integration tests..."
    echo ""

    if is_port_in_use 9875 || is_port_in_use 9876; then
        echo "ERROR: A bridge port is already in use; stop its owner before testing."
        exit 1
    fi
    require_bridge_pairing

    # Start FreeCAD headless in background
    # Redirect stderr to log file (not /dev/null) so startup failures are visible
    # Background process won't fail the script when killed by cleanup trap
    FREECAD_LOG="{{project_root}}/freecad-headless.log"
    FREECAD_CMD=$(find_freecad_executable headless)
    "$FREECAD_CMD" "{{project_root}}/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py" 2>"$FREECAD_LOG" &
    FREECAD_PID=$!

    # Give FreeCAD time to start the XML-RPC server
    echo "Waiting for FreeCAD Robust MCP Bridge to start..."
    sleep 5

    # Check if the bridge is ready (verify XML-RPC ping, not just port open)
    MAX_RETRIES=30
    RETRY_COUNT=0
    while ! is_bridge_running; do
        RETRY_COUNT=$((RETRY_COUNT + 1))
        if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
            echo "ERROR: The authenticated bridge readiness check timed out."
            echo "FreeCAD may have started, but the bridge did not pass the authenticated probe."
            echo "--- Authenticated readiness probe ---"
            if is_bridge_running 9875 verbose; then
                echo "The probe succeeded on the diagnostic retry."
            fi
            echo "Check log file for details: $FREECAD_LOG"
            if [ -f "$FREECAD_LOG" ]; then
                echo "--- Last 20 lines of log ---"
                tail -20 "$FREECAD_LOG"
            fi
            exit 1
        fi
        echo "  Waiting... ($RETRY_COUNT/$MAX_RETRIES)"
        sleep 1
    done

    echo "FreeCAD Robust MCP Bridge is ready!"
    echo ""

    # Run integration tests
    TEST_EXIT_CODE=0
    uv run pytest "{{project_root}}/tests/integration" -v || TEST_EXIT_CODE=$?

    # Cleanup is handled by trap
    exit $TEST_EXIT_CODE

# =============================================================================
# Test Setup
# =============================================================================

# Check if test dependencies are installed (fails if any are missing)
check-deps:
    @uv run python -c "import pytest" 2>/dev/null && echo "✓ pytest installed" || { echo "✗ pytest not installed"; exit 1; }
    @uv run python -c "import pytest_cov" 2>/dev/null && echo "✓ pytest-cov installed" || { echo "✗ pytest-cov not installed"; exit 1; }
    @uv run python -c "import pytest_asyncio" 2>/dev/null && echo "✓ pytest-asyncio installed" || { echo "✗ pytest-asyncio not installed"; exit 1; }

# =============================================================================
# Just Command Tests
# =============================================================================

# Run just command syntax tests (fast, validates all commands parse correctly)
just-syntax:
    uv run pytest {{project_root}}/tests/just_commands -m "just_syntax" -v

# Run just command runtime tests (slower, actually executes commands)
just-runtime:
    uv run pytest {{project_root}}/tests/just_commands -m "just_runtime and not slow" -v

# Run all just command tests
just-all:
    uv run pytest {{project_root}}/tests/just_commands -v

# Run just command release tests (tests release commands with cleanup)
just-release:
    uv run pytest {{project_root}}/tests/just_commands -m "just_release" -v

# =============================================================================
# Release Testing (Comprehensive Pre-Release Validation)
# =============================================================================

# Run all tests required before a release can be created
# This includes: unit tests, headless integration, GUI integration, Docker, and just commands
# All tests must pass for a release to proceed.
release-test:
    #!/usr/bin/env bash
    set -euo pipefail

    # Source shared bridge helpers for wait_for_ports_free / wait_for_freecad_exit
    . "{{project_root}}/scripts/bridge-helpers.sh"

    # Helper: wait for FreeCAD to fully exit between release-test steps.
    # Calls wait_for_ports_free and wait_for_freecad_exit with || true so
    # set -e does not abort the script if the wait times out.
    wait_between_steps() {
        echo "Waiting for FreeCAD cleanup between steps..."
        wait_for_ports_free 30 || true
        wait_for_freecad_exit 30 || true
        echo ""
    }

    echo "============================================================"
    echo "  RELEASE TEST SUITE"
    echo "  All tests must pass before creating a release"
    echo "============================================================"
    echo ""

    # --- Upfront cleanup ---
    # Kill any existing FreeCAD / bridge before we start.  The user may have
    # FreeCAD running with auto-start preferences, or a previous test run may
    # have left a lingering process.  Without this, Step 2 immediately fails
    # with "A FreeCAD Robust MCP Bridge is already running on port 9875."
    if is_port_in_use 9875 || is_port_in_use 9876 || pgrep -i "freecad" > /dev/null 2>&1; then
        echo "Existing FreeCAD / bridge detected — stopping before release tests..."
        graceful_kill_bridge_ports
        wait_for_freecad_exit 30 || true
        echo ""
    fi

    # Track overall test results
    TESTS_PASSED=true
    # Arrays to track failures (name and command)
    declare -a FAILED_NAMES=()
    declare -a FAILED_COMMANDS=()

    # Helper function to record test failure
    record_failure() {
        TESTS_PASSED=false
        FAILED_NAMES+=("$1")
        FAILED_COMMANDS+=("$2")
    }

    # -------------------------------------------------------------------------
    # Step 1: Unit Tests with Coverage
    # -------------------------------------------------------------------------
    echo "============================================================"
    echo "  Step 1/5: Unit Tests with Coverage"
    echo "============================================================"
    echo ""

    if just testing::cov; then
        echo ""
        echo "✓ Unit tests passed"
    else
        echo ""
        echo "✗ Unit tests FAILED"
        record_failure "Unit tests with coverage" "just testing::cov"
    fi
    echo ""

    # -------------------------------------------------------------------------
    # Step 2: Headless Integration Tests
    # -------------------------------------------------------------------------
    echo "============================================================"
    echo "  Step 2/5: Headless Integration Tests"
    echo "============================================================"
    echo ""

    if just testing::integration-headless-release; then
        echo ""
        echo "✓ Headless integration tests passed"
    else
        echo ""
        echo "✗ Headless integration tests FAILED"
        record_failure "Headless integration tests" "just testing::integration-headless-release"
    fi
    echo ""

    wait_between_steps

    # -------------------------------------------------------------------------
    # Step 3: GUI Integration Tests
    # -------------------------------------------------------------------------
    echo "============================================================"
    echo "  Step 3/5: GUI Integration Tests"
    echo "============================================================"
    echo ""

    if just testing::integration-gui-release; then
        echo ""
        echo "✓ GUI integration tests passed"
    else
        echo ""
        echo "✗ GUI integration tests FAILED"
        record_failure "GUI integration tests" "just testing::integration-gui-release"
    fi
    echo ""

    wait_between_steps

    # -------------------------------------------------------------------------
    # Step 4: Docker Integration Test
    # -------------------------------------------------------------------------
    echo "============================================================"
    echo "  Step 4/5: Docker Integration Test"
    echo "============================================================"
    echo ""

    if just docker::test; then
        echo ""
        echo "✓ Docker integration test passed"
    else
        echo ""
        echo "✗ Docker integration test FAILED"
        record_failure "Docker integration test" "just docker::test"
    fi
    echo ""

    wait_between_steps

    # -------------------------------------------------------------------------
    # Step 5: Just Command Tests
    # -------------------------------------------------------------------------
    echo "============================================================"
    echo "  Step 5/5: Just Command Tests"
    echo "============================================================"
    echo ""

    if just testing::just-all; then
        echo ""
        echo "✓ Just command tests passed"
    else
        echo ""
        echo "✗ Just command tests FAILED"
        record_failure "Just command tests" "just testing::just-all"
    fi
    echo ""

    # -------------------------------------------------------------------------
    # Summary
    # -------------------------------------------------------------------------
    echo "============================================================"
    echo "  RELEASE TEST SUMMARY"
    echo "============================================================"
    echo ""

    if [ "$TESTS_PASSED" = true ]; then
        echo "✓ ALL TESTS PASSED - Ready for release!"
        echo ""
        echo "============================================================"
        echo "  NEXT STEPS FOR RELEASE"
        echo "============================================================"
        echo ""
        echo "1. UPDATE RELEASE NOTES (for each component you're releasing):"
        echo ""
        echo "   Edit the RELEASE_NOTES.md file for each component:"
        echo "     - MCP Server:  src/freecad_mcp/RELEASE_NOTES.md"
        echo "     - Workbench:   freecad/RobustMCPBridge/RELEASE_NOTES.md"
        echo ""
        echo "   Add a new version section at the top:"
        echo "     ## Version X.Y.Z (YYYY-MM-DD)"
        echo "     ### Added"
        echo "     - New feature description"
        echo "     ### Changed"
        echo "     - Change description"
        echo "     ### Fixed"
        echo "     - Bug fix description"
        echo ""
        echo "   Tip: Use 'just release::draft-notes <component>' to generate draft notes"
        echo "   from git commits since the last release."
        echo ""
        echo "2. BUMP VERSIONS (for workbench only - MCP server auto-bumps from tag):"
        echo ""
        echo "   just release::bump-workbench <version>"
        echo ""
        echo "3. COMMIT AND PUSH your RELEASE_NOTES.md and version bump changes"
        echo ""
        echo "⚠️  IMPORTANT: Manually verify that ALL version numbers in the repo have been"
        echo "   updated. Not all versions are automatically handled by the bump command."
        echo "   Search the repo for the old version number to find any that were missed."
        echo ""
        echo "4. CREATE RELEASE TAGS:"
        echo ""
        echo "   just release::tag-mcp-server <version>"
        echo "   just release::tag-workbench <version>"
        echo ""
        echo "NOTE: The MCP server version is determined by the git tag, so no bump needed."
        echo "NOTE: Release workflows extract notes from each component's RELEASE_NOTES.md."
    else
        echo "✗ SOME TESTS FAILED - Cannot proceed with release"
        echo ""
        echo "============================================================"
        echo "  FAILED TESTS"
        echo "============================================================"
        echo ""
        for i in "${!FAILED_NAMES[@]}"; do
            echo "  ✗ ${FAILED_NAMES[$i]}"
        done
        echo ""
        echo "============================================================"
        echo "  TO RECREATE FAILURES"
        echo "============================================================"
        echo ""
        echo "Run these commands to reproduce the failing tests:"
        echo ""
        for i in "${!FAILED_COMMANDS[@]}"; do
            echo "  ${FAILED_COMMANDS[$i]}"
        done
        echo ""
        echo "Please fix the failing tests before creating a release."
        exit 1
    fi

# Run headless integration tests for release (isolated, starts/stops FreeCAD)
integration-headless-release:
    #!/usr/bin/env bash
    set -euo pipefail

    # Source shared bridge helper functions
    . "{{project_root}}/scripts/bridge-helpers.sh"

    # Track whether we started FreeCAD (so cleanup knows to stop it)
    FREECAD_PID=""

    RELEASE_PROFILE=""

    # Cleanup function
    cleanup() {
        if [ -n "$FREECAD_PID" ]; then
            echo ""
            echo "Stopping FreeCAD headless..."
            stop_owned_freecad "$FREECAD_PID"
        fi
        if [[ -n "$RELEASE_PROFILE" ]]; then
            unset FREECAD_USER_HOME FREECAD_USER_DATA FREECAD_USER_TEMP
            rm -rf -- "$RELEASE_PROFILE"
            RELEASE_PROFILE=""
        fi
    }

    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM

    echo "Headless Integration Test (Release Mode)"
    echo "----------------------------------------"
    echo ""

    # Do not assume an unresponsive or authenticated listener is safe to stop.
    if is_port_in_use 9875 || is_port_in_use 9876; then
        echo "ERROR: A process is already using bridge port 9875 or 9876."
        echo ""
        echo "For release testing, we need to start FreeCAD fresh."
        echo "Free the occupied ports and try again."
        echo ""
        exit 1
    fi
    require_bridge_pairing

    RELEASE_PROFILE=$(mktemp -d "${TMPDIR:-/tmp}/freecad-release.XXXXXXXX")
    prepare_release_profile "$RELEASE_PROFILE"

    # Start FreeCAD headless
    echo "Starting FreeCAD headless..."

    FREECAD_LOG="{{project_root}}/freecad-headless-release.log"
    FREECAD_CMD=$(find_freecad_executable headless)
    "$FREECAD_CMD" --user-cfg "$RELEASE_PROFILE/user.cfg" \
        --system-cfg "$RELEASE_PROFILE/system.cfg" \
        "{{project_root}}/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py" 2>"$FREECAD_LOG" &
    FREECAD_PID=$!

    # Wait for bridge to be ready
    echo "Waiting for FreeCAD Robust MCP Bridge to start..."
    MAX_RETRIES=60
    RETRY_COUNT=0
    while ! is_bridge_running; do
        RETRY_COUNT=$((RETRY_COUNT + 1))
        if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
            echo "ERROR: The authenticated bridge readiness check timed out."
            echo "FreeCAD may have started, but the bridge did not pass the authenticated probe."
            echo "--- Authenticated readiness probe ---"
            if is_bridge_running 9875 verbose; then
                echo "The probe succeeded on the diagnostic retry."
            fi
            if [ -f "$FREECAD_LOG" ]; then
                echo "--- Last 20 lines of log ---"
                tail -20 "$FREECAD_LOG"
            fi
            exit 1
        fi
        if [ $((RETRY_COUNT % 10)) -eq 0 ]; then
            echo "  Waiting... ($RETRY_COUNT/$MAX_RETRIES)"
        fi
        sleep 1
    done

    echo "FreeCAD Robust MCP Bridge is ready! (headless mode)"
    echo ""

    # Run integration tests (excluding standalone tests that require GUI mode)
    TEST_EXIT_CODE=0
    uv run pytest "{{project_root}}/tests/integration" -v -m "not standalone_freecad" || TEST_EXIT_CODE=$?

    # Cleanup handled by trap
    rm -f "$FREECAD_LOG" 2>/dev/null || true
    exit $TEST_EXIT_CODE

# Run GUI integration tests for release (isolated, starts/stops FreeCAD)
integration-gui-release:
    #!/usr/bin/env bash
    set -euo pipefail

    # Source shared bridge helper functions
    . "{{project_root}}/scripts/bridge-helpers.sh"

    # Track whether we started FreeCAD (so cleanup knows to stop it)
    FREECAD_PID=""

    RELEASE_PROFILE=""

    # Cleanup function
    cleanup() {
        if [ -n "$FREECAD_PID" ]; then
            echo ""
            echo "Stopping FreeCAD GUI..."
            stop_owned_freecad "$FREECAD_PID"
        fi
        if [[ -n "$RELEASE_PROFILE" ]]; then
            unset FREECAD_USER_HOME FREECAD_USER_DATA FREECAD_USER_TEMP
            rm -rf -- "$RELEASE_PROFILE"
            RELEASE_PROFILE=""
        fi
    }

    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM

    echo "GUI Integration Test (Release Mode)"
    echo "------------------------------------"
    echo ""

    # Do not assume an unresponsive or authenticated listener is safe to stop.
    if is_port_in_use 9875 || is_port_in_use 9876; then
        echo "ERROR: A process is already using bridge port 9875 or 9876."
        echo ""
        echo "For release testing, we need to start FreeCAD fresh."
        echo "Free the occupied ports and try again."
        echo ""
        exit 1
    fi
    require_bridge_pairing

    RELEASE_PROFILE=$(mktemp -d "${TMPDIR:-/tmp}/freecad-release.XXXXXXXX")
    prepare_release_profile "$RELEASE_PROFILE"

    # Start FreeCAD GUI
    echo "Starting FreeCAD GUI..."

    FREECAD_LOG="{{project_root}}/freecad-gui-release.log"

    FREECAD_CMD=$(find_freecad_executable gui)
    "$FREECAD_CMD" --user-cfg "$RELEASE_PROFILE/user.cfg" \
        --system-cfg "$RELEASE_PROFILE/system.cfg" \
        "{{project_root}}/freecad/RobustMCPBridge/freecad_mcp_bridge/startup_bridge.py" 2>"$FREECAD_LOG" &
    FREECAD_PID=$!

    # Wait for bridge to be ready (GUI takes longer to start)
    echo "Waiting for FreeCAD Robust MCP Bridge to start (GUI mode, may take 30-60s)..."
    MAX_RETRIES=90
    RETRY_COUNT=0
    while ! is_bridge_running; do
        RETRY_COUNT=$((RETRY_COUNT + 1))
        if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
            echo "ERROR: The authenticated bridge readiness check timed out."
            echo "FreeCAD may have started, but the bridge did not pass the authenticated probe."
            echo "--- Authenticated readiness probe ---"
            if is_bridge_running 9875 verbose; then
                echo "The probe succeeded on the diagnostic retry."
            fi
            if [ -f "$FREECAD_LOG" ]; then
                echo "--- Last 20 lines of log ---"
                tail -20 "$FREECAD_LOG"
            fi
            exit 1
        fi
        if [ $((RETRY_COUNT % 10)) -eq 0 ]; then
            echo "  Waiting... ($RETRY_COUNT/$MAX_RETRIES)"
        fi
        sleep 1
    done

    echo "FreeCAD Robust MCP Bridge is ready! (GUI mode)"
    echo ""

    # Run integration tests (excluding standalone tests that need their own FreeCAD)
    TEST_EXIT_CODE=0
    echo "Running GUI integration tests..."
    uv run pytest "{{project_root}}/tests/integration" -v -m "not standalone_freecad" || TEST_EXIT_CODE=$?

    # Stop FreeCAD before running standalone tests
    echo ""
    echo "Stopping FreeCAD for standalone tests..."
    cleanup
    FREECAD_PID=""  # Prevent double cleanup

    # Wait until ports are actually free before starting standalone tests.
    # A fixed sleep is not enough — FreeCAD's GUI process can take 10+ seconds
    # to fully exit on macOS, and a lingering bridge causes the standalone test
    # to connect to the OLD instance instead of the NEW one it starts.
    wait_for_ports_free 30

    # Ports free doesn't mean the process exited — on macOS the GUI lingers
    # while saving preferences and tearing down the 3D viewer.  Starting a
    # second FreeCAD while the first is still alive causes:
    #   "Tried to run Gui::Application::initApplication() twice!" → SIGSEGV
    wait_for_freecad_exit 30

    # Run standalone tests (shutdown crash detection) - these manage their own FreeCAD
    if [ "$TEST_EXIT_CODE" -eq 0 ]; then
        echo ""
        echo "Running standalone FreeCAD tests (shutdown crash detection)..."
        uv run pytest "{{project_root}}/tests/integration/test_shutdown_crash.py" -v || TEST_EXIT_CODE=$?
    else
        echo ""
        echo "Skipping standalone tests due to earlier failures"
    fi

    # Cleanup handled by trap (but we already stopped FreeCAD)
    rm -f "$FREECAD_LOG" 2>/dev/null || true
    exit $TEST_EXIT_CODE

# =============================================================================
# Bridge Management
# =============================================================================

# Kill any zombie FreeCAD Robust MCP Bridge processes on the default ports
kill-bridge:
    #!/usr/bin/env bash
    set -euo pipefail

    # Source shared bridge helper functions
    . "{{project_root}}/scripts/bridge-helpers.sh"

    echo "Killing any processes on MCP bridge ports (9875, 9876)..."
    force_kill_bridge_ports
    echo "Done."
