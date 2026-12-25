# Docker build and run commands
# Usage: just docker::build, just docker::build-all, etc.

# Default Docker image name (matches Docker Hub and PyPI package name)
image_name := "freecad-robust-mcp"
registry := "spkane"
gui_test_image := "freecad-gui-test"

# Project root directory (justfile_directory() returns the main justfile's directory)
project_root := justfile_directory()

# Build Docker image for local architecture only
build:
    docker build -t {{image_name}} {{project_root}}

# Build Docker image with specific tag
build-tag tag:
    docker build --load -t {{image_name}}:{{tag}} {{project_root}}

# Validate multi-architecture build (amd64 and arm64)
# This is a dry-run that verifies both architectures compile successfully.
# The build populates the builder cache but does NOT produce a usable image.
# Use cases:
#   - CI validation before pushing (verify PR doesn't break either arch)
#   - Local verification that changes build on both architectures
# To actually publish a multi-arch image, use: just docker::build-push
build-multi: setup-buildx
    docker buildx build --platform linux/amd64,linux/arm64 -t {{image_name}} {{project_root}}

# Build and push multi-architecture image to registry (produces usable multi-arch image)
build-push tag="latest": setup-buildx
    docker buildx build --platform linux/amd64,linux/arm64 \
        -t {{registry}}/{{image_name}}:{{tag}} \
        --push {{project_root}}

# Build and load image for current architecture using buildx
build-load: setup-buildx
    #!/usr/bin/env bash
    set -euo pipefail
    # Detect current architecture
    ARCH=$(uname -m)
    case "$ARCH" in
        x86_64)  PLATFORM="linux/amd64" ;;
        aarch64|arm64) PLATFORM="linux/arm64" ;;
        *)       echo "Unsupported architecture: $ARCH"; exit 1 ;;
    esac
    echo "Building for detected architecture: $PLATFORM"
    docker buildx build --platform "$PLATFORM" \
        -t {{image_name}} \
        --load {{project_root}}

# Run the Docker container (connects to FreeCAD on host)
run:
    docker run --rm -i \
        --add-host=host.docker.internal:host-gateway \
        -e FREECAD_MODE=socket \
        -e FREECAD_SOCKET_HOST=host.docker.internal \
        {{image_name}}

# Run with custom environment variables
run-env *args:
    docker run --rm -i \
        --add-host=host.docker.internal:host-gateway \
        {{args}} \
        {{image_name}}

# Run container interactively with shell
shell:
    docker run --rm -it \
        --add-host=host.docker.internal:host-gateway \
        -e FREECAD_MODE=socket \
        -e FREECAD_SOCKET_HOST=host.docker.internal \
        --entrypoint /bin/sh \
        {{image_name}}

# Show image size and layers
inspect:
    docker images {{image_name}}
    @echo ""
    docker history {{image_name}}

# Remove local Docker image
clean:
    docker rmi {{image_name}} 2>/dev/null || true
    docker rmi {{registry}}/{{image_name}} 2>/dev/null || true

# Remove Docker images and build cache
clean-all:
    docker rmi {{image_name}} 2>/dev/null || true
    docker rmi {{registry}}/{{image_name}} 2>/dev/null || true
    docker builder prune -f
    @echo "Docker images and build cache cleaned."

# Scan Docker image for vulnerabilities (warn on all severities)
# Uses .trivyignore file to skip CVEs without available fixes
scan:
    #!/usr/bin/env bash
    set -euo pipefail
    IGNOREFILE="{{project_root}}/.trivyignore"
    IGNORE_FLAG=""
    if [ -f "$IGNOREFILE" ]; then
        IGNORE_FLAG="--ignorefile $IGNOREFILE"
        echo "Using ignore file: $IGNOREFILE"
    fi
    echo "Scanning {{image_name}} for vulnerabilities..."
    echo ""
    trivy image --severity HIGH,CRITICAL $IGNORE_FLAG {{image_name}}
    echo ""
    echo "Scanning for MEDIUM/LOW (informational)..."
    trivy image --severity MEDIUM,LOW $IGNORE_FLAG {{image_name}} || true

# Scan Docker image with strict settings (fail on HIGH or CRITICAL)
# Uses .trivyignore file to skip CVEs without available fixes
scan-strict:
    #!/usr/bin/env bash
    set -euo pipefail
    IGNOREFILE="{{project_root}}/.trivyignore"
    IGNORE_FLAG=""
    if [ -f "$IGNOREFILE" ]; then
        IGNORE_FLAG="--ignorefile $IGNOREFILE"
        echo "Using ignore file: $IGNOREFILE"
    fi
    echo "Scanning {{image_name}} for HIGH/CRITICAL vulnerabilities..."
    echo "(Build will fail if any HIGH or CRITICAL CVEs are found)"
    echo ""
    trivy image --severity HIGH,CRITICAL --exit-code 1 $IGNORE_FLAG {{image_name}}
    echo ""
    echo "✓ No HIGH or CRITICAL vulnerabilities found!"
    echo ""
    echo "Scanning for MEDIUM/LOW (informational only)..."
    trivy image --severity MEDIUM,LOW --exit-code 0 $IGNORE_FLAG {{image_name}} || true

# Scan Docker image WITHOUT ignore file (shows all CVEs including unfixable)
scan-all:
    #!/usr/bin/env bash
    set -euo pipefail
    echo "Scanning {{image_name}} for ALL vulnerabilities (ignoring .trivyignore)..."
    echo ""
    trivy image --severity HIGH,CRITICAL {{image_name}}
    echo ""
    echo "Scanning for MEDIUM/LOW..."
    trivy image --severity MEDIUM,LOW {{image_name}} || true

# Scan Docker image and output SARIF report
scan-sarif output="trivy-results.sarif":
    #!/usr/bin/env bash
    set -euo pipefail
    IGNOREFILE="{{project_root}}/.trivyignore"
    IGNORE_FLAG=""
    if [ -f "$IGNOREFILE" ]; then
        IGNORE_FLAG="--ignorefile $IGNOREFILE"
    fi
    trivy image --format sarif --output {{project_root}}/{{output}} $IGNORE_FLAG {{image_name}}
    echo "SARIF report written to {{project_root}}/{{output}}"

# Create and configure buildx builder for multi-arch builds
setup-buildx:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! docker buildx inspect freecad-builder > /dev/null 2>&1; then
        echo "Creating buildx builder 'freecad-builder'..."
        docker buildx create --name freecad-builder --use --bootstrap
    else
        echo "Builder 'freecad-builder' already exists, using it..."
        docker buildx use freecad-builder
    fi
    docker buildx inspect --bootstrap

# Test Docker container integration with FreeCAD
# This builds the image, starts FreeCAD with the bridge, runs the container,
# and verifies communication is working correctly.
test:
    #!/usr/bin/env bash
    set -euo pipefail

    # Source shared bridge helper functions.
    . "{{project_root}}/scripts/bridge-helpers.sh"

    # Initialize variables for cleanup
    FREECAD_PID=""
    FREECAD_LOG=""

    # Comprehensive cleanup trap for all exit paths
    cleanup() {
        [ -n "${FREECAD_LOG:-}" ] && rm -f "$FREECAD_LOG" 2>/dev/null || true
        stop_owned_freecad "$FREECAD_PID"
    }
    trap cleanup EXIT INT TERM

    echo "=========================================="
    echo "Docker Integration Test"
    echo "=========================================="
    echo ""

    # Build the Docker image
    echo "Step 1: Building Docker image..."
    docker build -t {{image_name}}:test {{project_root}}
    echo "✓ Docker image built successfully"
    echo ""

    # Check if FreeCAD bridge is already running
    echo "Step 2: Checking for FreeCAD Robust MCP Bridge..."
    case "$OSTYPE" in
        darwin*|msys*|cygwin*|win32*) mode=--desktop; port=9876 ;;
        *) mode=--bridge; port=9875 ;;
    esac
    if is_port_in_use "$port"; then
        # Never copy a user's stored pairing into a test container.
        if [[ -z "${FREECAD_BRIDGE_CLIENT_ID:-}" || -z "${FREECAD_BRIDGE_SECRET:-}" ]]; then
            echo "Port $port is occupied. Stop the bridge or supply explicit test credentials." >&2
            exit 1
        fi
        echo "Testing the existing listener with the supplied test credentials."
    else
        export FREECAD_BRIDGE_CLIENT_ID=container-smoke
        FREECAD_BRIDGE_SECRET=$(uv run python -c 'import secrets; print(secrets.token_hex(32))')
        export FREECAD_BRIDGE_SECRET
        export FREECAD_SOCKET_PORT=9876 FREECAD_XMLRPC_PORT=9875 FREECAD_SOCKET_HOST=127.0.0.1
        echo "FreeCAD Robust MCP Bridge not detected. Starting FreeCAD headless..."
        echo "  (This may take 30-60 seconds for FreeCAD to initialize...)"

        # Start FreeCAD headless in background, capturing output
        FREECAD_LOG=$(mktemp)
        FREECAD_CMD=${FREECAD_AUTH_TEST_COMMAND:-$(find_freecad_executable headless)}
        "$FREECAD_CMD" "{{project_root}}/freecad/RobustMCPBridge/freecad_mcp_bridge/blocking_bridge.py" > "$FREECAD_LOG" 2>&1 &
        FREECAD_PID=$!

        # Wait for bridge to be ready (longer timeout for FreeCAD startup)
        MAX_RETRIES=60
        RETRY_COUNT=0
        while ! is_port_in_use "$port"; do
            if ! kill -0 "$FREECAD_PID" 2>/dev/null; then
                echo "FreeCAD exited before opening port $port." >&2
                tail -30 "$FREECAD_LOG" >&2
                exit 1
            fi
            RETRY_COUNT=$((RETRY_COUNT + 1))
            if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
                echo "✗ ERROR: FreeCAD Robust MCP Bridge did not start within ${MAX_RETRIES}s"
                echo ""
                echo "FreeCAD log output:"
                tail -30 "$FREECAD_LOG"
                exit 1
            fi
            # Show progress less frequently to reduce noise
            if [ $((RETRY_COUNT % 5)) -eq 0 ]; then
                echo "  Waiting for bridge... ($RETRY_COUNT/$MAX_RETRIES)"
            fi
            sleep 1
        done
        rm -f "$FREECAD_LOG"
        FREECAD_LOG=""  # Clear so cleanup doesn't try to delete again
        echo "✓ FreeCAD Robust MCP Bridge started (took ${RETRY_COUNT}s)"
    fi
    echo ""

    # Exercise the same MCP protocol checks as the release workflow.
    # Pass only credential names on the Docker command line.
    echo "Step 3: Testing the container with a real FreeCAD version query..."
    uv run python "{{project_root}}/scripts/smoke_container.py" "$mode" "{{image_name}}:test"
    echo "Docker integration test passed."

# ============================================================================
# GUI Test Container (for CI debugging)
# ============================================================================

# Build the GUI test container (replicates GitHub Actions CI environment)
# Supports both x86_64 and aarch64 architectures (downloads correct AppImage)
build-gui-test:
    docker build -f {{project_root}}/tests/ci-test/Dockerfile.gui-test \
        -t {{gui_test_image}} \
        {{project_root}}

# Run GUI test container interactively for debugging
gui-test-shell:
    docker run --rm -it \
        -v {{project_root}}:/workspace \
        {{gui_test_image}} \
        /bin/bash

# Run the automated GUI tests in the container
gui-test-run:
    docker run --rm -i \
        -v {{project_root}}:/workspace \
        {{gui_test_image}} \
        /usr/local/bin/run-gui-test.sh

# Run GUI test with custom command
gui-test-cmd *args:
    docker run --rm -it \
        -v {{project_root}}:/workspace \
        {{gui_test_image}} \
        {{args}}

# Quick rebuild and test cycle for GUI debugging
gui-test: build-gui-test gui-test-run
