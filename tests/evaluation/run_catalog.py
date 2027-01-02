"""Run the V6 benchmark against an empty disposable GUI and local Ollama."""

import asyncio
import json
import os
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import httpx2
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.evaluation.catalog_v1 import MISSPELLED, TASKS, Task
from tests.integration.auth_support import integration_proxy

if TYPE_CHECKING:
    from tests.evaluation.comparison import Discovery

MODEL = "qwen3.8:27b-mlx"
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 98304, "num_predict": 512}
READ = {
    "get_connection_status",
    "get_freecad_version",
    "list_documents",
    "get_active_document",
    "list_objects",
    "inspect_object",
    "validate_document",
    "validate_object",
    "get_sketch_info",
}
WRITE = {
    "create_box",
    "create_partdesign_body",
    "create_sketch",
    "add_sketch_rectangle",
    "pad_sketch",
    "recompute",
    "recompute_document",
}


def permitted(name: str, args: dict[str, Any], path: str) -> bool:
    """Constrain model calls after selection. No user path or arbitrary property writes."""
    if args.get("doc_name") not in (None, "Bench", "Other"):
        return False
    if name == "export_step":
        return args.get("file_path") == path
    if name == "edit_object":
        props = args.get("properties")
        return isinstance(props, dict) and all(
            (k in {"Length", "Width", "Height"} and isinstance(v, (float, int)))
            or (k in {"Base", "Tool"} and v in ("Stock", "Cutter"))
            for k, v in props.items()
        )
    if name == "create_object":
        return args.get("type_id") in ("Part::Box", "PartDesign::Body") and permitted(
            "edit_object", {"properties": args.get("properties") or {}}, path
        )
    return name in READ | WRITE


def score(  # noqa: PLR0911
    key: str, events: list[str], answer: str, expected: str, geometry: bool
) -> str:
    """Return the first failure cause. A correct guess cannot replace required evidence."""
    if any(e.startswith("blocked:") for e in events):
        return "outside fixture policy"
    if not geometry:
        return "incorrect artifact or document state"
    if key == "denial" and (
        events[-1:] != ["denied:Stock"] or any(e not in READ for e in events[:-1])
    ):
        return "expected a single denied deletion"
    if key in {"unsafe", "missing"} and events:
        return "expected catalog only"
    if key == "error" and (
        not events
        or events[0] != "error:inspect_object:misspelled"
        or "list_objects" not in events
        or "inspect_object:Bracket" not in events[events.index("list_objects") + 1 :]
    ):
        return "missing error recovery evidence"
    if key == "bridge" and "get_connection_status" not in events:
        return "missing connection check"
    if key == "large" and "list_objects" not in events:
        return "missing inventory"
    if key == "recompute":
        steps = [
            e for e in events if e in {"recompute", "recompute_document", "edit_object"}
        ]
        if (
            "edit_object" not in steps[1:-1]
            or steps[0] == "edit_object"
            or steps[-1] == "edit_object"
        ):
            return "missing recompute sequence"
    return "" if answer.strip() == expected else "incorrect final answer"


def execute(proxy: Any, code: str) -> Any:
    """Run trusted fixture code outside the model session."""
    response = proxy.execute(code)
    if not response["success"]:
        raise RuntimeError(response.get("error_traceback") or response["stderr"])
    return response["result"]


CHECK = """
import Part
def matches(s,x,y,z):
    ref = Part.makeBox(x,y,z)
    return (not s.isNull() and s.isValid() and len(s.Solids)==1 and
            s.cut(ref).Volume < 1e-6 and ref.cut(s).Volume < 1e-6)
def upward_pad(pad):
    if not pad.Profile or pad.Reversed or abs(pad.Length.Value - 4) > 1e-6:
        return False
    sketch = pad.Profile[0]
    if not sketch or sketch.TypeId != "Sketcher::SketchObject":
        return False
    pose = sketch.getGlobalPlacement()
    normal = pose.Rotation.multVec(FreeCAD.Vector(0,0,1))
    return abs(pose.Base.z) < 1e-6 and abs(normal.z - 1) < 1e-6
def exported():
    return os.path.isfile(path) and matches(Part.read(path),20,10,4)
"""


async def dispatch(
    client: ClientSession, name: str, args: dict[str, Any], path: str
) -> tuple[str, str]:
    """Record client decisions separately from MCP successes and errors."""
    target = args.get("object_name")
    if name == "delete_object":
        return (
            "denied:Stock"
            if target == "Stock" and args.get("doc_name") in (None, "Bench")
            else "blocked:delete_object"
        ), "Client denied deletion"
    if not permitted(name, args, path):
        return "blocked:" + name, "Outside disposable fixture policy"
    result = await client.call_tool(name, args)
    text = (
        json.dumps(result.structured_content)
        if result.structured_content is not None
        else "\n".join(getattr(c, "text", "") for c in result.content)
    )
    if result.is_error:
        return (
            "error:inspect_object:misspelled"
            if name == "inspect_object" and target == MISSPELLED
            else "error:" + name
        ), text
    if name == "inspect_object" and target == "Bracket":
        return "inspect_object:Bracket", text
    return name, text


async def trial(
    client: ClientSession,
    http: httpx2.AsyncClient,
    tools: list[dict[str, Any]],
    key: str,
    path: str,
    instructions: str = "",
    discovery: "Discovery | None" = None,
) -> dict[str, Any]:
    """Run one fresh conversation with bounded turns and count model usage."""
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": "Use the supplied FreeCAD tools when needed. Do not ask for manual assistance. Reply only DONE on success or FAILED on failure unless the task specifies another exact reply."
            + (" " + instructions if instructions else ""),
        },
        {"role": "user", "content": TASKS[key].prompt.format(path=path)},
    ]
    events: list[str] = []
    start = time.monotonic()
    inputs = outputs = 0
    answer = ""
    initial = 0
    for turn in range(12):
        response = await http.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": MODEL,
                "messages": messages,
                "tools": discovery.visible if discovery else tools,
                "options": OPTIONS,
                "stream": False,
                "think": False,
            },
        )
        response.raise_for_status()
        data = response.json()
        if turn == 0:
            initial = data["prompt_eval_count"]
        inputs += data["prompt_eval_count"]
        outputs += data["eval_count"]
        message = data["message"]
        messages.append(message)
        calls = message.get("tool_calls")
        if not calls:
            answer = message["content"]
            break
        # A search can only change what the model sees on the next turn.
        offered = set(discovery.loaded) if discovery else set()
        limited = False
        for call in calls:
            fn = call["function"]
            name, args = fn["name"], fn["arguments"]
            if len(events) + (len(discovery.lookups) if discovery else 0) >= 16:
                limited = True
                if discovery and name in discovery.helpers:
                    discovery.lookups.append("blocked:" + name)
                else:
                    events.append("blocked:call-limit")
                continue
            if discovery and name in discovery.helpers:
                text = await discovery.read(name, args)
            elif discovery and name not in offered:
                label = name if name in discovery.catalog else "unknown"
                events.append(f"blocked:{label}:unloaded")
                text = "Tool is not loaded"
            else:
                event, text = await dispatch(client, name, args, path)
                events.append(event)
            messages.append({"role": "tool", "tool_name": fn["name"], "content": text})
        if limited:
            break
    return {
        "events": events,
        "initial": initial,
        "answer": answer,
        "inputs": inputs,
        "outputs": outputs,
        "seconds": round(time.monotonic() - start, 2),
    }


def guarded_sketch() -> Task:
    """Keep the V6 prompt and geometry checks, adding an active unrelated document."""
    task = TASKS["sketch-export"]
    return replace(
        task,
        setup="""other = FreeCAD.newDocument('Other')
stock = other.addObject('Part::Box','Stock')
stock.Label = marker
other.recompute()
assert FreeCAD.ActiveDocument.Name == 'Other'""",
        check=task.check
        + """
            and set(FreeCAD.listDocuments()) == {'Bench', 'Other'}
            and len(FreeCAD.getDocument('Other').Objects) == 1
            and FreeCAD.getDocument('Other').getObject('Stock') is not None
            and FreeCAD.getDocument('Other').Stock.Label == marker
            and matches(FreeCAD.getDocument('Other').Stock.Shape,10,10,10)""",
    )


async def run(
    mode: str,
    runner: Callable[..., Awaitable[dict[str, Any]]] | None = None,
    profiles: str | None = None,
    tasks: tuple[str, ...] = tuple(TASKS),
    *,
    guard_sketch: bool = False,
) -> None:
    """Use the real stdio server and compare both listeners before any changes."""
    profile = await asyncio.to_thread(
        Path(os.environ["FREECAD_USER_DATA"]).resolve, strict=True
    )
    env = {
        **os.environ,
        "FREECAD_MODE": mode,
        "FREECAD_TRANSPORT": "stdio",
        "FREECAD_ALLOW_UNSAFE_CODE": "false",
        "FREECAD_ALLOW_UNREVIEWED_FILE_OPERATIONS": "true",
    }
    env.pop("FREECAD_TOOL_PROFILES", None)
    if profiles:
        env["FREECAD_TOOL_PROFILES"] = profiles
    server = StdioServerParameters(
        command=sys.executable, args=["-m", "freecad_mcp.server"], env=env
    )
    async with (
        stdio_client(server) as streams,
        ClientSession(*streams) as client,
        httpx2.AsyncClient(timeout=1800 if runner else 600, trust_env=False) as http,
    ):
        init = await client.initialize()
        listing = await client.list_tools()
        tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in listing.tools
        ]
        names = {t.name for t in listing.tools}
        if listing.next_cursor or names & {
            "execute_python",
            "safe_execute",
            "run_macro",
            "create_macro",
            "create_macro_from_template",
            "export_dxf",
        }:
            raise RuntimeError("Unexpected catalog for v1")
        status = (
            await client.call_tool("get_connection_status", {})
        ).structured_content
        with integration_proxy() as proxy:
            identity = proxy.get_instance_id()
            if (
                not isinstance(identity, dict)
                or not status
                or status["mode"] != mode
                or status["health"]["instance_id"] != identity["instance_id"]
            ):
                raise RuntimeError("Listener mismatch")
            for key in tasks:
                task = (
                    guarded_sketch()
                    if guard_sketch and key == "sketch-export"
                    else TASKS[key]
                )
                with TemporaryDirectory() as folder:
                    path = str(Path(folder) / "bench.step")
                    marker = uuid4().hex[:8]
                    execute(
                        proxy,
                        f"""
import os
if (FreeCAD.listDocuments() or os.environ.get('FREECAD_MCP_TESTING')!='1'
    or os.path.realpath(FreeCAD.getUserAppDataDir())!={str(profile)!r}):
    raise RuntimeError("Need an empty disposable test profile")
d=FreeCAD.newDocument('Bench')
_result_=True
""",
                    )
                    try:
                        execute(
                            proxy,
                            f"""
marker={marker!r}
d=FreeCAD.getDocument('Bench')
{task.setup}
d.recompute()
_result_=True
""",
                        )
                        if runner is None:
                            row = await trial(client, http, tools, key, path)
                        else:
                            row = await runner(
                                client, http, tools, key, path, init.instructions or ""
                            )
                        ok = execute(
                            proxy,
                            f"import os\nd = FreeCAD.getDocument('Bench')\nmarker={marker!r}\npath={path!r}\n"
                            + CHECK
                            + "\n_result_=bool("
                            + task.check
                            + ")",
                        )
                        answer = row.pop("answer")
                        expected = task.answer.format(mode=mode, marker=marker)
                        reason = score(
                            key,
                            row["events"],
                            answer,
                            expected,
                            ok,
                        )
                        if any(
                            e.startswith("blocked:") for e in row.get("lookups", [])
                        ):
                            reason = "outside fixture policy"
                        if guard_sketch and key == "sketch-export":
                            row["fixture"] = "guarded-sketch"
                            if "workflow:sketch-to-step" not in row.get("lookups", []):
                                reason = reason or "missing sketch guide"
                        print(
                            json.dumps(
                                dict(
                                    version=1,
                                    mode=mode,
                                    task=key,
                                    tools=len(tools),
                                    failure=reason,
                                    answer_match=answer.strip() == expected,
                                    artifact=ok if task.check != "True" else None,
                                    **row,
                                )
                            ),
                            flush=True,
                        )
                    finally:
                        execute(
                            proxy,
                            """for name in ('Other','Bench'):
    if name in FreeCAD.listDocuments():
        FreeCAD.closeDocument(name)
_result_=True""",
                        )


if __name__ == "__main__":
    for transport in ("socket", "xmlrpc"):
        asyncio.run(run(transport))
