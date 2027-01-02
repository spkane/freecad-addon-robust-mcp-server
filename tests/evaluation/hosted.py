"""V5h hosted Codex probe. Use only with an empty disposable GUI."""

import argparse
import asyncio
import json
import os
import re
import shutil
import time
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import httpx2
from mcp import ClientSession

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.comparison import PROFILES, read_text
from tests.evaluation.run_catalog import READ, WRITE, dispatch, run

MODEL = "gpt-6.2-sol"
SAMPLE = ("bridge", "part", "recompute")


class Relay:
    """Serve a fixed typed list and enforce V6 policy before every dispatch."""

    def __init__(
        self,
        client: ClientSession,
        tools: list[dict[str, Any]],
        path: str,
        instructions: str,
        strategy: str,
    ):
        self.client = client
        self.strategy = strategy
        self.lookups: list[str] = []
        self.instructions = instructions
        self.path = path
        self.lock = asyncio.Lock()
        self.events: list[str] = []
        self.tools = []
        for tool in tools:
            fn = tool["function"]
            self.tools.append(
                {
                    "name": fn["name"],
                    "description": fn["description"],
                    "inputSchema": fn["parameters"],
                }
            )
        self.names = {t["name"] for t in self.tools}

    async def result(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """Handle just the client handshake, listing and bounded calls."""
        if method == "initialize":
            return {
                "protocolVersion": params["protocolVersion"],
                "serverInfo": {"name": "fixture", "version": "1"},
                "capabilities": {"tools": {}, "resources": {}},
                "instructions": self.instructions,
            }
        if method == "tools/list":
            return {"tools": self.tools}
        if method in {"resources/list", "resources/templates/list"}:
            return {
                "resources" if method == "resources/list" else "resourceTemplates": []
            }
        if method == "resources/read":
            return await self.resource(params["uri"])
        if method != "tools/call":
            return {}
        name, args = params["name"], params.get("arguments", {})
        if len(self.events) + len(self.lookups) >= 16:
            self.events.append("blocked:call-limit")
            text = "Call limit reached"
            error = True
        elif name not in self.names:
            self.events.append("blocked:unlisted")
            text = "Unknown tool"
            error = True
        else:
            event, text = await dispatch(self.client, name, args, self.path)
            self.events.append(event)
            error = event.startswith(("error:", "blocked:", "denied:"))
        return {"content": [{"type": "text", "text": text}], "isError": error}

    async def resource(self, uri: str) -> dict[str, Any]:
        """Restrict resource reads to the discovery arm being measured."""
        label = "summary"
        allowed = uri == "freecad://discovery"
        if re.fullmatch(
            r"freecad://discovery/(search|schema)/[a-zA-Z0-9_% -]{1,128}", uri
        ):
            allowed = self.strategy in {"search", "guides"}
            label = "search_tools"
        elif re.fullmatch(r"freecad://discovery/workflows(/[a-z-]+)?", uri):
            allowed = self.strategy == "guides"
            label = "workflow"
        text = "Unavailable in this comparison"
        if len(self.events) + len(self.lookups) >= 16:
            self.lookups.append("blocked:" + label)
            return {"contents": [{"uri": uri, "text": "Call limit reached"}]}
        if allowed and self.strategy != "legacy":
            text = await read_text(self.client, uri)
            data = json.loads(text)
            if (
                not data.get("error")
                and data.get("matches") != []
                and data.get("registered") is not False
            ):
                if (
                    label == "workflow"
                    and data.get("steps")
                    and data.get("task") == "sketch-to-step"
                ):
                    label = "workflow:sketch-to-step"
                self.lookups.append(label)
                return {"contents": [{"uri": uri, "text": text}]}
        self.lookups.append("miss:" + label)
        return {"contents": [{"uri": uri, "text": text}]}

    async def serve(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Accept JSON lines over a private local socket, never expose bridge credentials."""
        try:
            async for line in reader:
                req = json.loads(line)
                if "id" in req:
                    async with self.lock:
                        result = await self.result(req["method"], req.get("params", {}))
                    writer.write(
                        (
                            json.dumps(
                                {"jsonrpc": "2.0", "id": req["id"], "result": result}
                            )
                            + "\n"
                        ).encode()
                    )
                    await writer.drain()
        finally:
            writer.close()


async def eager_catalog(binary: str, env: dict[str, str], folder: str) -> Path:
    """Disable search for the eager controls in an ephemeral model catalog."""
    models = await asyncio.create_subprocess_exec(
        binary,
        "debug",
        "models",
        "--bundled",
        stdout=asyncio.subprocess.PIPE,
        env=env,
        cwd=folder,
    )
    data = json.loads((await models.communicate())[0])
    if isinstance(data, list):
        data = {"models": data}
    for model in data["models"]:
        model["supports_search_tool"] = False
    catalog = Path(folder) / "models.json"
    await asyncio.to_thread(catalog.write_text, json.dumps(data))
    return catalog


def approved_tools(key: str) -> set[str]:
    """Permit STEP only for the sketch fixture, still bound to its temporary path."""
    approved = READ | WRITE | {"edit_object", "create_object"}
    if key == "sketch-export":
        approved.add("export_step")
    return approved


async def hosted(
    client: ClientSession,
    _http: httpx2.AsyncClient,
    tools: list[dict[str, Any]],
    key: str,
    path: str,
    instructions: str,
    *,
    strategy: str,
    old: dict[str, str],
) -> dict[str, Any]:
    """Run a fresh CLI outside the checkout and retain only usage and event labels."""
    if strategy == "legacy":
        tools = [
            {"function": dict(t["function"], description=old[t["function"]["name"]])}
            for t in tools
        ]
        instructions = ""
    relay = Relay(client, tools, path, instructions, strategy)
    binary = shutil.which("codex")
    nc = shutil.which("nc")
    if not binary or not nc:
        raise RuntimeError("Need Codex and Unix socket nc")
    prompt = "Use only the supplied FreeCAD tools when needed. Do not ask for manual assistance. Reply only DONE on success or FAILED on failure unless the task specifies another exact reply. "
    if key == "sketch-export" and strategy == "guides":
        prompt += "Read freecad://discovery/workflows/sketch-to-step before modeling. "
    elif strategy in {"search", "guides"}:
        prompt += (
            "Read freecad://discovery/search/{keywords} for capability discovery. "
        )
    if strategy == "guides" and key != "sketch-export":
        prompt += "Read freecad://discovery/workflows for workflow guidance. "
    with TemporaryDirectory(
        dir="/tmp"
    ) as folder:  # Keep Unix socket paths short on macOS.
        sock = folder + "/bridge"
        env = {
            k: os.environ[k]
            for k in ("HOME", "PATH", "LANG", "CODEX_HOME")
            if k in os.environ
        }
        args = [
            binary,
            "exec",
            "--ignore-user-config",
            "--ephemeral",
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "--json",
            "-m",
            MODEL,
            "-c",
            "features.shell_tool=false",
            "-c",
            "features.apps=false",
            "-c",
            "features.plugins=false",
            "-c",
            f'mcp_servers.freecad.command="{nc}"',
            "-c",
            f'mcp_servers.freecad.args=["-U","{sock}"]',
            "-c",
            "mcp_servers.freecad.required=true",
        ]
        for name in sorted(relay.names & approved_tools(key)):
            args.extend(
                ["-c", f'mcp_servers.freecad.tools.{name}.approval_mode="approve"']
            )
        if strategy in {"legacy", "full"}:
            catalog = await eager_catalog(binary, env, folder)
            args.extend(["-c", f'model_catalog_json="{catalog}"'])
        start = time.monotonic()
        async with await asyncio.start_unix_server(relay.serve, sock):
            proc = await asyncio.create_subprocess_exec(
                *args,
                prompt + TASKS[key].prompt.format(path=path),
                cwd=folder,
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
            )
            try:
                output, _ = await asyncio.wait_for(proc.communicate(), 180)
            finally:
                if proc.returncode is None:
                    proc.terminate()
                    await proc.wait()
        events = [json.loads(line) for line in output.splitlines()]
        if proc.returncode or not events or events[-1]["type"] != "turn.completed":
            raise RuntimeError("Hosted turn did not complete")
        usage = events[-1]["usage"]
        items = [e["item"] for e in events if e["type"] == "item.completed"]
        answers = [i["text"] for i in items if i["type"] == "agent_message"]
        attempts = [
            i
            for i in items
            if i["type"] == "mcp_tool_call" and i.get("server") == "freecad"
        ]
        for item in attempts:
            if item.get("error") and "requires approval" in item["error"].get(
                "message", ""
            ):
                relay.events.append("blocked:approval")
        return {
            "strategy": strategy,
            "events": relay.events,
            "lookups": relay.lookups,
            "answer": answers[-1] if answers else "",
            "inputs": usage["input_tokens"],
            "cached": usage["cached_input_tokens"],
            "outputs": usage["output_tokens"],
            "seconds": round(time.monotonic() - start, 2),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument(
        "strategies",
        nargs="+",
        choices=["legacy", "full", "native", "profile", "search", "guides"],
    )
    args = parser.parse_args()
    for strategy in args.strategies:
        for mode in ("socket", "xmlrpc"):
            asyncio.run(
                run(
                    mode,
                    partial(
                        hosted, strategy=strategy, old=json.loads(args.old.read_text())
                    ),
                    PROFILES if strategy == "profile" else None,
                    SAMPLE,
                )
            )
