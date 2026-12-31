"""Run six isolated CLI probes against a local scripted streaming endpoint."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.native_requests import request_metrics

CASES = (
    "codex",
    "codexeager",
    "codexfallback",
    "claude",
    "claudeeager",
    "claudefallback",
)
RELAY = str(Path(__file__).with_name("status_relay.py"))


def stream(label: str, turn: int, model: str) -> bytes:
    """Emit search, status or final answer in the selected client protocol."""
    events = bytearray()

    def send(typ: str, **data: Any) -> None:
        events.extend(
            (
                f"event: {typ}\ndata: " + json.dumps({"type": typ, **data}) + "\n\n"
            ).encode()
        )

    item: dict[str, Any]
    block: dict[str, Any]
    want_search = label in ("codex", "claude") and turn == 1
    done = turn > ({"claudefallback": 4, "claude": 2, "codex": 2}.get(label, 1))
    if label.startswith("codex"):
        if want_search:
            item = {
                "type": "tool_search_call",
                "execution": "client",
                "call_id": "discover",
                "arguments": {"query": "freecad connection status", "limit": 3},
                "status": "completed",
            }
        elif not done:
            item = {
                "type": "function_call",
                "namespace": "mcp__freecad",
                "name": "get_connection_status",
                "arguments": "{}",
                "call_id": "status",
                "status": "completed",
            }
        else:
            item = {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": "socket"}],
            }
        rid = f"resp_{turn}"
        send(
            "response.created",
            response={"id": rid, "object": "response", "status": "in_progress"},
        )
        send("response.output_item.done", output_index=0, item=item)
        send(
            "response.completed",
            response={"id": rid, "status": "completed", "output": [item]},
        )
    else:
        send(
            "message_start",
            message={
                "id": f"msg_{turn}",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "usage": {"input_tokens": 0, "output_tokens": 0},
            },
        )
        if done:
            block = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": "socket"}
        else:
            block = {
                "type": "tool_use",
                "id": f"toolu_{turn}",
                "name": "ToolSearch"
                if want_search
                else "mcp__freecad__get_connection_status",
                "input": {},
            }
            delta = {
                "type": "input_json_delta",
                "partial_json": json.dumps(
                    {"query": "freecad connection status", "max_results": 3}
                    if want_search
                    else {}
                ),
            }
        send("content_block_start", index=0, content_block=block)
        send("content_block_delta", index=0, delta=delta)
        send("content_block_stop", index=0)
        send(
            "message_delta",
            delta={
                "stop_reason": "end_turn" if done else "tool_use",
                "stop_sequence": None,
            },
            usage={"output_tokens": 0},
        )
        send("message_stop")

    return bytes(events)


def socket_result(message: dict[str, Any]) -> bool:
    """Recognize the status payload only in an actual tool response."""
    if message.get("type") == "function_call_output":
        text = message["output"].split("Output:\n")[-1]
    else:
        text = next(
            (
                item["content"]
                for item in message.get("content", [])
                if isinstance(item, dict) and item.get("type") == "tool_result"
            ),
            None,
        )
    if not isinstance(text, str):
        return False
    try:
        data = json.loads(text.partition("\n\n<system-reminder>")[0])
    except ValueError:
        return False
    return (
        isinstance(data, dict)
        and data.get("connected") is True
        and data.get("mode") == "socket"
        and bool(data.get("freecad_version"))
    )


def endpoint(
    label: str, log: list[dict[str, Any]], verified: list[bool]
) -> type[BaseHTTPRequestHandler]:
    """Keep only per-request counters and whether the live result arrived."""

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            """Suppress request logging."""

        def do_POST(self) -> None:
            """Serve one scripted response without forwarding any client data."""
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 5_000_000 or self.headers.get("Content-Encoding"):
                self.send_error(413)
                return
            body = self.rfile.read(size)
            request = json.loads(body)
            if not request.get("tools"):
                self.send_error(404)
                return
            last = request.get("input", request.get("messages"))[-1]
            verified.append(socket_result(last))
            log.append(request_metrics(body))
            if label == "claudefallback" and len(log) <= 3:
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(stream(label, len(log), request["model"]))

    return Endpoint


def run_client(label: str, home: Path, url: str) -> tuple[float, float]:
    """Use a fresh CLI profile with only test credentials and the local provider."""
    folder = str(home)
    env = {
        "HOME": folder,
        "PATH": os.environ["PATH"],
        "CODEX_HOME": folder,
        "CLAUDE_CONFIG_DIR": folder,
        "LANG": "en_US.UTF-8",
        "DISABLE_TELEMETRY": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }
    free = {
        k: os.environ[k]
        for k in [
            "FREECAD_BRIDGE_CLIENT_ID",
            "FREECAD_BRIDGE_SECRET",
            "FREECAD_SOCKET_HOST",
            "FREECAD_SOCKET_PORT",
            "FREECAD_XMLRPC_PORT",
        ]
    }
    if free["FREECAD_SOCKET_HOST"] != "127.0.0.1":
        raise ValueError("Expected a loopback test bridge")
    free.update(
        FREECAD_MODE="socket",
        FREECAD_ALLOW_UNSAFE_CODE="false",
        FREECAD_TRANSPORT="stdio",
    )
    binary = shutil.which("codex" if label.startswith("codex") else "claude")
    if not binary:
        raise RuntimeError(f"Missing CLI for {label}")
    prompt = TASKS["bridge"].prompt
    if label.startswith("codex"):
        model = "gpt-5.5" if label != "codexfallback" else "discovery-probe"
        (home / "config.toml").write_text(
            f'''model_provider = "fixture"
model = "{model}"
[model_providers.fixture]
name = "Fixture"
base_url = "{url}/v1"
wire_api = "responses"
[mcp_servers.freecad]
command = {json.dumps(sys.executable)}
args = {json.dumps([RELAY, str(home / "times")])}
required = true
[mcp_servers.freecad.tools.get_connection_status]
approval_mode = "approve"
[mcp_servers.freecad.env]
'''
            + "".join(f"{k} = {json.dumps(v)}\n" for k, v in free.items())
        )
        if label == "codexeager":
            models = json.loads(
                subprocess.check_output(  # noqa: S603 - installed Codex only
                    [binary, "debug", "models", "--bundled"],
                    env=env,
                    cwd=folder,
                    timeout=15,
                )
            )
            if isinstance(models, list):
                models = {"models": models}
            for m in models["models"]:
                m["supports_search_tool"] = False
            (home / "custom.json").write_text(json.dumps(models))
            cfg = home / "config.toml"
            cfg.write_text(
                "model_catalog_json = "
                + json.dumps(str(home / "custom.json"))
                + "\n"
                + cfg.read_text()
            )
        args = [
            binary,
            "exec",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--ephemeral",
            "--json",
            prompt,
        ]
    else:
        env.update(
            ANTHROPIC_BASE_URL=url,
            ANTHROPIC_API_KEY="local-test-only",  # pragma: allowlist secret - loopback placeholder
            ENABLE_TOOL_SEARCH="false" if label == "claudeeager" else "true",
        )
        config = home / "mcp.json"
        config.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "freecad": {
                            "command": sys.executable,
                            "args": [RELAY, str(home / "times")],
                            "env": free,
                        }
                    }
                }
            )
        )
        args = [
            binary,
            "-p",
            "--model",
            "claude-sonnet-4-6",
            "--no-session-persistence",
            "--setting-sources",
            "",
            "--strict-mcp-config",
            "--mcp-config",
            str(config),
            "--allowedTools",
            "mcp__freecad__get_connection_status",
            "--output-format",
            "json",
            "--",
            prompt,
        ]
    start = time.monotonic()
    out = subprocess.run(  # noqa: S603 - fixed CLI and fixture arguments
        args,
        env=env,
        cwd=folder,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=65,
    )
    stamp = home / "times"
    lines = stamp.read_text().splitlines() if stamp.exists() else []
    if out.returncode or len(lines) != 1:
        raise RuntimeError(
            f"{label} exited {out.returncode} with {len(lines)} status calls"
        )
    return round(float(lines[0]) - start, 3), round(time.monotonic() - start, 3)


def main() -> None:
    """Print sanitized measurements, discarding the temporary CLI home each time."""
    for label in CASES:
        log: list[dict[str, Any]] = []
        verified: list[bool] = []
        with (
            tempfile.TemporaryDirectory() as folder,
            ThreadingHTTPServer(
                ("127.0.0.1", 0), endpoint(label, log, verified)
            ) as server,
        ):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                first, seconds = run_client(
                    label, Path(folder), f"http://127.0.0.1:{server.server_port}"
                )
            finally:
                server.shutdown()
                thread.join()
        if len(log) < 2 or not verified[-1] or not log[-2]["status_visible"]:
            raise RuntimeError(f"{label} missing status schema or socket result")
        print(
            json.dumps(
                {
                    "version": 1,
                    "client": label,
                    "requests": log,
                    "first_s": first,
                    "seconds": seconds,
                    "execution": True,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
