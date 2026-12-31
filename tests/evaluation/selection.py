"""V5c first-tool selection on local Ollama. Never execute model proposals."""

import argparse
import asyncio
import json
from typing import Any

import httpx2

from freecad_mcp.server import mcp
from tests.evaluation.run_catalog import MODEL, OPTIONS

CASES = {
    "extrude_shape": (
        "Extrude the standalone Part face Face along vector [0,0,6]. Keep it "
        "outside a Body."
    ),
    "pad_sketch": (
        "In PartDesign Body, add 6 mm of material from its closed Sketch "
        "along the sketch normal."
    ),
    "revolve_shape": (
        "Rotate standalone Part wire Wire around the Z axis at the origin "
        "through 180 degrees to form a surface."
    ),
    "revolution_sketch": (
        "In PartDesign Body, add material by turning Sketch around its "
        "vertical axis through 180 degrees."
    ),
    "part_loft": (
        "Make a standalone Part transition surface between wires Wire and "
        "Wire001 outside a Body."
    ),
    "loft_sketches": (
        "Inside PartDesign Body add material by blending the sections Sketch "
        "and Sketch001."
    ),
    "part_sweep": (
        "Carry standalone Part profile Wire along path Path without creating a Body."
    ),
    "sweep_sketch": (
        "In PartDesign Body add a pipe from profile Sketch along spine Sketch001."
    ),
    "pocket_sketch": (
        "Remove 4 mm of material in PartDesign Body using the attached closed "
        "profile Sketch."
    ),
    "create_box": (
        "Make a standalone Part rectangular solid 12 by 10 by 5 mm at the origin."
    ),
    "validate_document": (
        "Inspect the health of every object in the active document without changing it."
    ),
    "export_step": "Write just Body to /tmp/plate.stp as a STEP solid.",
}


# Unseen wording for the final comparison after tuning the instructions.
HOLDOUT = {
    "pad_sketch": (
        "The active document has Body001 with Sketch002, a closed triangle. "
        "Build up that Body by 8 mm perpendicular to the triangle."
    ),
    "pocket_sketch": (
        "In the active document, Sketch003 on the top of Body001 outlines "
        "a rectangular recess. Sink it 2 mm into the existing solid."
    ),
    "extrude_shape": (
        "Turn the planar face named PlateFace into a solid by extending it "
        "along [0,0,9]. This is a Part operation without a Body."
    ),
    "subtractive_loft": (
        "Cut a tapered passage through Body using its circular sections "
        "Sketch004 and Sketch005 in that order."
    ),
    "part_loft": (
        "Join the standalone Part profiles RimA and RimB in order with a "
        "smooth shell. There is no spine or Body."
    ),
    "export_step": (
        "Send only the existing solid Bracket to /tmp/bracket.step for "
        "CAD interchange. The document is already open."
    ),
}


def proposal(message: dict[str, Any], names: set[str]) -> str:
    """Count only a single known proposal. Never log arguments or model prose."""
    calls = message.get("tool_calls", [])
    if len(calls) != 1:
        return "multiple" if calls else "none"
    name = calls[0]["function"]["name"]
    return name if isinstance(name, str) and name in names else "unknown"


async def measure(cases: dict[str, str]) -> None:
    """Submit one fresh prompt per case against the current default tool list."""
    listing = await mcp.list_tools()
    names = {tool.name for tool in listing}
    if len(names) != 176 or "execute_python" in names or not cases.keys() <= names:
        raise RuntimeError("Use the default 176 tools")
    tools = [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.input_schema,
            },
        }
        for t in listing
    ]
    async with httpx2.AsyncClient(timeout=900, trust_env=False) as http:
        for expected, task in cases.items():
            messages = []
            if mcp.instructions:
                messages.append({"role": "system", "content": mcp.instructions})
            messages.append(
                {"role": "user", "content": "Propose one tool call. " + task}
            )
            response = await http.post(
                "http://127.0.0.1:11434/api/chat",
                json={
                    "model": MODEL,
                    "messages": messages,
                    "tools": tools,
                    "options": OPTIONS,
                    "stream": False,
                    "think": False,
                },
            )
            response.raise_for_status()
            data = response.json()
            selected = proposal(data["message"], names)
            print(
                json.dumps(
                    {
                        "version": 1,
                        "expected": expected,
                        "selected": selected,
                        "prompt": data["prompt_eval_count"],
                        "generated": data["eval_count"],
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--holdout",
        action="store_true",
        help="Use the separate six confirmation prompts",
    )
    asyncio.run(measure(HOLDOUT if parser.parse_args().holdout else CASES))
