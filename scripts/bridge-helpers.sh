#!/usr/bin/env bash
# Shared helper functions for FreeCAD MCP Bridge management
# Source this file in Just recipes: . ./scripts/bridge-helpers.sh

# Helper function to kill process on a port (with fallback for systems without lsof)
# Usage: kill_port PORT [SIGNAL]
# Examples: kill_port 9875      (sends SIGTERM)
#           kill_port 9875 -9   (sends SIGKILL)
kill_port() {
    local port=$1
    local signal=${2:--TERM}  # Default to SIGTERM if no signal specified
    local pids=""

    if command -v lsof &>/dev/null; then
        # Collect PIDs first, then kill only if non-empty
        pids=$(lsof -ti:"$port" 2>/dev/null || true)
        if [[ -n "$pids" ]]; then
            echo "$pids" | xargs kill "$signal" 2>/dev/null || true
        fi
    elif command -v fuser &>/dev/null; then
        # fuser -k sends SIGKILL by default; use --signal for others
        # Check if port is in use first
        if fuser "$port/tcp" 2>/dev/null; then
            if [ "$signal" = "-9" ] || [ "$signal" = "-KILL" ]; then
                fuser -k "$port/tcp" 2>/dev/null || true
            else
                fuser -k --signal "${signal#-}" "$port/tcp" 2>/dev/null || true
            fi
        fi
    else
        echo "Warning: Neither lsof nor fuser available, cannot kill port $port"
    fi
}

# Check if the MCP bridge is running and responsive
# Returns 0 (true) if bridge is running, 1 (false) otherwise
is_bridge_running() {
    local port=${1:-9875}  # Default to port 9875
    local diagnostic=${2:-quiet}
    local project_root
    project_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
    local probe='import sys; from tests.integration.auth_support import integration_proxy; result = integration_proxy(port=int(sys.argv[1])).ping(); sys.exit(0 if isinstance(result, dict) and result.get("pong") else 1)'
    if [[ "$diagnostic" == verbose ]]; then
        (cd "$project_root" && uv run python -c "$probe" "$port")
    else
        (cd "$project_root" && uv run python -c "$probe" "$port") >/dev/null 2>&1
    fi
}

# Fail before starting FreeCAD if the client cannot load its pairing.
require_bridge_pairing() {
    if ! uv run python -c 'from freecad_mcp.bridge.authentication import credentials_from_config; from freecad_mcp.config import get_config; credentials_from_config(get_config())' >/dev/null 2>&1; then
        echo "ERROR: Bridge credentials are unavailable; run freecad-mcp --pair-bridge first." >&2
        return 1
    fi
}

# Keep release-test workbench files separate from the user's FreeCAD profile.
# Leave HOME unchanged so the existing bridge pairing remains available.
prepare_release_profile() {
    local profile=${1:?missing temporary release profile}
    export FREECAD_USER_HOME="$profile"
    export FREECAD_USER_DATA="$profile"
    export FREECAD_USER_TEMP="$profile/temp"
    mkdir -p "$FREECAD_USER_TEMP"
    just install::mcp-bridge-workbench "$profile/Mod"
}

# Locate an executable that can be run directly and tracked by PID.
find_freecad_executable() {
    local mode=$1 candidate
    if [[ "$OSTYPE" == darwin* ]]; then
        if [[ "$mode" == gui ]]; then
            candidate="/Applications/FreeCAD.app/Contents/Resources/bin/freecad"
        else
            candidate="/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"
        fi
        if [[ -x "$candidate" ]]; then printf '%s\n' "$candidate"; return 0; fi
        candidate="$HOME/Applications${candidate#/Applications}"
        if [[ -x "$candidate" ]]; then printf '%s\n' "$candidate"; return 0; fi
    else
        if [[ "$mode" == gui ]]; then
            if command -v freecad || command -v FreeCAD; then return 0; fi
        else
            if command -v freecadcmd || command -v FreeCADCmd; then return 0; fi
        fi
        if [[ "$OSTYPE" == msys* || "$OSTYPE" == cygwin* || "$OSTYPE" == win32* ]]; then
            local executable="FreeCADCmd.exe"
            [[ "$mode" == gui ]] && executable="FreeCAD.exe"
            for candidate in \
                "${PROGRAMFILES:-}/FreeCAD 1.1/bin/$executable" \
                "${PROGRAMFILES:-}/FreeCAD 1.0/bin/$executable" \
                "${PROGRAMFILES:-}/FreeCAD/bin/$executable"; do
                if [[ -n "${PROGRAMFILES:-}" && -x "$candidate" ]]; then printf '%s\n' "$candidate"; return 0; fi
            done
        else
            if [[ "$mode" == gui ]]; then candidate="/opt/freecad/bin/FreeCAD"; else candidate="/opt/freecad/bin/FreeCADCmd"; fi
            if [[ -x "$candidate" ]]; then printf '%s\n' "$candidate"; return 0; fi
        fi
    fi
    echo "FreeCAD $mode executable not found" >&2
    return 1
}

# Stop only a child process launched by the test runner.
stop_owned_freecad() {
    local pid=${1:-}
    [[ -n "$pid" ]] || return 0
    if kill -0 "$pid" 2>/dev/null; then
        kill "$pid" 2>/dev/null || true
        for _ in {1..10}; do
            kill -0 "$pid" 2>/dev/null || break
            sleep 1
        done
        if kill -0 "$pid" 2>/dev/null; then kill -9 "$pid" 2>/dev/null || true; fi
        wait "$pid" 2>/dev/null || true
    fi
}

# Force kill any processes on the default MCP bridge ports
# Usage: force_kill_bridge_ports
force_kill_bridge_ports() {
    kill_port 9875 -9
    kill_port 9876 -9
}

# Graceful shutdown of bridge ports (SIGTERM first, then SIGKILL)
# Usage: graceful_kill_bridge_ports
graceful_kill_bridge_ports() {
    kill_port 9875
    kill_port 9876
    sleep 1
    kill_port 9875 -9
    kill_port 9876 -9
}

# Check if a port is in use (has a process listening on it)
# Returns 0 (true) if port is in use, 1 (false) otherwise
# Usage: is_port_in_use PORT
is_port_in_use() {
    local port=$1
    if command -v lsof &>/dev/null; then
        lsof -ti:"$port" &>/dev/null
    elif command -v fuser &>/dev/null; then
        fuser "$port/tcp" &>/dev/null
    elif command -v ss &>/dev/null; then
        ss -tlnp "sport = :${port}" 2>/dev/null | grep -q "$port"
    else
        # Fall back to attempting a connection
        (echo >/dev/tcp/localhost/"$port") 2>/dev/null
    fi
}

# Wait until the bridge ports are free (no process listening)
# Usage: wait_for_ports_free [TIMEOUT_SECONDS]
wait_for_ports_free() {
    local timeout=${1:-30}
    local elapsed=0
    while [ $elapsed -lt $timeout ]; do
        if ! is_port_in_use 9875 && ! is_port_in_use 9876; then
            return 0
        fi
        sleep 1
        elapsed=$((elapsed + 1))
        if [ $((elapsed % 5)) -eq 0 ]; then
            echo "  Waiting for bridge ports to be free... ($elapsed/${timeout}s)"
        fi
    done
    echo "WARNING: Bridge ports still in use after ${timeout}s timeout"
    return 1
}

# Wait until no FreeCAD processes are running.
# On macOS, FreeCAD's GUI process can linger after releasing ports
# (saving preferences, tearing down 3D viewer, deregistering from app services).
# Starting a new FreeCAD before the old one fully exits causes:
#   "Tried to run Gui::Application::initApplication() twice!" → SIGSEGV
# Return an error if any FreeCAD process remains; do not stop unrelated processes.
# Usage: wait_for_freecad_exit [TIMEOUT_SECONDS]
wait_for_freecad_exit() {
    local timeout=${1:-30}
    local elapsed=0

    # Match executable names exactly, excluding helpers such as the macOS
    # FreeCAD thumbnail extension. Avoid -f, which matches command arguments.
    # Linux may truncate freecadcmd-python3 to 15 characters in the process name.
    while [ $elapsed -lt $timeout ]; do
        if ! pgrep -ix 'freecad|freecadcmd|freecad-python3|freecadcmd-pyth(on3)?|freecad[.]exe|freecadcmd[.]exe' > /dev/null 2>&1; then
            return 0
        fi
        sleep 1
        elapsed=$((elapsed + 1))
        if [ $((elapsed % 5)) -eq 0 ]; then
            echo "  Waiting for FreeCAD process to exit... ($elapsed/${timeout}s)"
        fi
    done

    echo "ERROR: A FreeCAD process remains running after ${timeout}s"
    return 1
}
