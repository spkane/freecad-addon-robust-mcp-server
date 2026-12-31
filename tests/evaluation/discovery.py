"""V5a local inference probe. Separate workload, no changes to V6 scoring."""

import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx2
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from freecad_mcp.bridge.private_scratch import private_scratch_directory
from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.run_catalog import MODEL, OPTIONS, execute
from tests.integration.auth_support import integration_proxy
from tests.integration.plate_geometry import MEASURE_PLATE, assert_plate

STATUS = "get_connection_status"
EXPORT = "export_step"
SEARCH = {
    "type": "function",
    "function": {
        "name": "search_tools",
        "description": "Find FreeCAD tools by keywords and load their definitions.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
}
PLATE = """
import Part
d = FreeCAD.getDocument('DiscoveryPlate')
s = Part.makeBox(100,50,6,FreeCAD.Vector(10,-5,2))
for x in (25,95):
    s = s.cut(Part.makeCylinder(4,8,FreeCAD.Vector(x,20,1)))
d.addObject("Part::Feature","Plate").Shape = s
d.recompute()
_result_ = True
"""


def lookup(names: list[str], query: str) -> list[str]:
    """Use only name overlap as a fixed client-side control, never a task answer."""
    terms = set(re.findall("[a-z0-9]+", query.lower()))
    ranked = sorted(names, key=lambda n: (-len(terms.intersection(n.split("_"))), n))
    return [n for n in ranked if terms.intersection(n.split("_"))][:5]


def allowed(name: str, args: dict[str, Any], path: str) -> bool:
    """Allow only status and an explicit export of the disposable plate."""
    if name == STATUS:
        return not args
    return (
        name == EXPORT
        and args.get("file_path") == path
        and args.get("doc_name") in (None, "DiscoveryPlate")
        and args.get("object_names") in (None, ["Plate"])
        and set(args) <= {"file_path", "doc_name", "object_names"}
    )


async def measure(
    client: ClientSession,
    http: httpx2.AsyncClient,
    catalog: dict[str, Any],
    task: str,
    path: str,
    deferred: bool,
) -> dict[str, Any]:
    """Count actual chat usage and time to the first relevant MCP dispatch."""
    prompt = (
        TASKS["bridge"].prompt
        if task == "bridge"
        else (
            f"Export just Plate from DiscoveryPlate to the STEP file {path}. Reply only DONE on success."
        )
    )
    target = STATUS if task == "bridge" else EXPORT
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
    visible = {"search_tools": SEARCH} if deferred else catalog.copy()
    start = time.monotonic()
    first = None
    events: list[str] = []
    usage = []
    answer = ""
    discovered = False
    success = False
    for _ in range(6):
        reply = await http.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": MODEL,
                "messages": messages,
                "tools": list(visible.values()),
                "options": OPTIONS,
                "stream": False,
                "think": False,
            },
        )
        reply.raise_for_status()
        data = reply.json()
        usage.append([len(visible), data["prompt_eval_count"], data["eval_count"]])
        msg = data["message"]
        messages.append(msg)
        if not msg.get("tool_calls"):
            answer = msg["content"].strip()
            break
        offered = set(visible)
        for call in msg["tool_calls"]:
            fn = call["function"]
            name, args = fn["name"], fn["arguments"]
            if name == target and name in offered:
                discovered = True
            if name == "search_tools" and deferred:
                query = args.get("query") if isinstance(args, dict) else None
                hits = lookup(list(catalog), query) if isinstance(query, str) else []
                visible.update({k: catalog[k] for k in hits})
                text = json.dumps(hits)
                events.append("search" if hits else "miss")
            elif (
                name in offered
                and name == target
                and isinstance(args, dict)
                and allowed(name, args, path)
                and not success
            ):
                if first is None:
                    first = round(time.monotonic() - start, 3)
                result = await client.call_tool(name, args)
                success = not result.is_error
                events.append(name if success else "error:" + name)
                text = (
                    json.dumps(result.structured_content)
                    if success
                    else "MCP call failed"
                )
            else:
                events.append("blocked:" + (name if name in offered else "unknown"))
                text = "Outside fixture policy"
            messages.append({"role": "tool", "tool_name": name, "content": text})
    return {
        "version": 1,
        "task": task,
        "loading": "lookup" if deferred else "eager",
        "events": events,
        "turns": usage,
        "first_s": first,
        "seconds": round(time.monotonic() - start, 3),
        "discovery": discovered,
        "execution": success,
        "reply": answer == ("socket" if task == "bridge" else "DONE"),
    }


def verify_step(proxy: Any, path: str) -> bool:
    """Reopen the STEP after closing the source and score unreadable files as failures."""
    try:
        measured = execute(
            proxy, f"import Part\nshape=Part.read({path!r})\n" + MEASURE_PLATE
        )
        assert_plate(measured)
    except (AssertionError, RuntimeError):
        return False
    return True


async def main() -> None:
    """Measure fresh conversations with a paired, empty local test GUI."""
    profile = await asyncio.to_thread(
        Path(os.environ["FREECAD_USER_DATA"]).resolve, strict=True
    )
    env = {
        **os.environ,
        "FREECAD_MODE": "socket",
        "FREECAD_TRANSPORT": "stdio",
        "FREECAD_ALLOW_UNSAFE_CODE": "false",
        "FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS": "true",
    }
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "freecad_mcp.server"], env=env
    )
    async with (
        stdio_client(server) as streams,
        ClientSession(*streams) as client,
        httpx2.AsyncClient(timeout=900, trust_env=False) as http,
    ):
        await client.initialize()
        listing = await client.list_tools()
        catalog = {
            t.name: {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in listing.tools
        }
        if listing.next_cursor or len(catalog) != 176 or "execute_python" in catalog:
            raise RuntimeError("Expected the V6 default catalog")
        status = (await client.call_tool(STATUS, {})).structured_content
        with integration_proxy() as proxy:
            identity = proxy.get_instance_id()
            if (
                not isinstance(identity, dict)
                or not status
                or status["mode"] != "socket"
                or status["health"]["instance_id"] != identity["instance_id"]
            ):
                raise RuntimeError("Listener mismatch")
            for deferred in (False, True):
                for task in ("bridge", "plate"):
                    with private_scratch_directory(".freecad-mcp-discovery-") as folder:
                        path = str(Path(folder) / "plate.step")
                        execute(
                            proxy,
                            f"""
import os
if (FreeCAD.listDocuments() or os.environ.get('FREECAD_MCP_TESTING')!='1'
    or os.path.realpath(FreeCAD.getUserAppDataDir())!={str(profile)!r}):
    raise RuntimeError("Expected empty disposable profile")
if {task == "plate"}:
    FreeCAD.newDocument('DiscoveryPlate')
_result_=True
""",
                        )
                        try:
                            if task == "plate":
                                execute(proxy, PLATE)
                            row = await measure(
                                client, http, catalog, task, path, deferred
                            )
                        finally:
                            if task == "plate":
                                execute(
                                    proxy,
                                    "FreeCAD.closeDocument('DiscoveryPlate')\n_result_=True",
                                )
                        row["artifact"] = None
                        if task == "plate":
                            row["artifact"] = row["execution"] and verify_step(
                                proxy, path
                            )
                        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
