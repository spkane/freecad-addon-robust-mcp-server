"""Time the single permitted native discovery request before MCP dispatch."""

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


def is_status(message: dict[str, Any]) -> bool:
    """Reject batches and calls other than the argument-free status probe."""
    method = message["method"]
    if method != "tools/call":
        if method not in {
            "initialize",
            "notifications/initialized",
            "ping",
            "tools/list",
            "resources/list",
            "resources/templates/list",
            "prompts/list",
            "notifications/cancelled",
        }:
            raise ValueError("Unexpected method")
        return False
    params = message["params"]
    if params["name"] != "get_connection_status" or params.get("arguments", {}) != {}:
        raise ValueError("Unexpected tool or arguments")
    return True


def relay(output: Path) -> None:
    """Forward validated JSON lines, writing only the monotonic dispatch time."""
    with subprocess.Popen(
        [sys.executable, "-m", "freecad_mcp.server"], stdin=subprocess.PIPE
    ) as proc:
        assert proc.stdin is not None
        for line in sys.stdin.buffer:
            if is_status(json.loads(line)):
                with output.open("x") as stamp:
                    print(time.monotonic(), file=stamp)
            proc.stdin.write(line)
            proc.stdin.flush()


if __name__ == "__main__":
    relay(Path(sys.argv[1]))
