"""Regenerate the tool tables from shared definitions and in-process MCP schemas."""

import asyncio
import json
import re
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from freecad_mcp.tools import register_all_tools
from freecad_mcp.tools.catalog import SECTION_PROFILE, TOOLS, catalog

GUIDE = Path(__file__).resolve().parents[1] / "docs/guide/tools.md"


def _type(schema: dict[str, Any]) -> str:
    if "anyOf" in schema:
        return "/".join(_type(s) for s in schema["anyOf"] if s.get("type") != "null")
    if schema["type"] == "array":
        return _type(schema["items"]) + "[]"
    return str(schema["type"])


def _arguments(schema: dict[str, Any]) -> str:
    result = []
    for key, field in schema["properties"].items():
        name = key
        value = _type(field)
        if name not in schema.get("required", []):
            if field["default"] is None:
                name += "?"
            else:
                value += "=" + json.dumps(field["default"])
        result.append(f"`{name}: {value}`")
    return ", ".join(result) or "—"


def _table(rows: list[list[str]], numeric: tuple[int, ...] = ()) -> str:
    widths = [max(map(len, col)) for col in zip(*rows, strict=True)]
    separator = [
        "-" * (width - 1) + (":" if i in numeric else "-")
        for i, width in enumerate(widths)
    ]
    return "\n".join(
        "| "
        + " | ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True))
        + " |"
        for row in (rows[0], separator, *rows[1:])
    )


def render(guide: str, schemas: dict[str, dict[str, Any]]) -> str:
    """Replace catalog tables only, preserving the guide's narrative and links."""
    if schemas.keys() != TOOLS.keys():
        raise ValueError("Catalog and registered tools differ")
    guide = re.sub(
        r"\*\*\d+ tools by default\*\* and \*\*\d+ with unsafe tools",
        f"**{len(catalog())} tools by default** and **{len(TOOLS)} with unsafe tools",
        guide,
    )
    counts = {}
    for section in SECTION_PROFILE:
        specs = [t for t in TOOLS.values() if t.section == section]
        default = sum(not t.unsafe for t in specs)
        counts[section] = [str(default), str(len(specs) - default)]
        rows = [["Tool", "Arguments", "Flags", "Purpose"]]
        rows.extend(
            [f"`{t.name}`", _arguments(schemas[t.name]), t.flags, t.purpose]
            for t in specs
        )
        heading = guide.index(f"## {section}\n")
        boundary = guide.index("\n## ", heading)
        start = guide.index("| Tool ", heading, boundary)
        end = guide.index("\n\n", start, boundary + 1)
        guide = guide[:start] + _table(rows) + guide[end:]
    start = guide.index("| Category ")
    end = guide.index("\n\n", start)
    summary = [["Category", "Default", "Additional", "Use"]]
    for line in guide[start:end].splitlines()[2:-1]:
        label, _, _, use = (cell.strip() for cell in line.strip("|").split("|"))
        summary.append([label, *counts.pop(label[1 : label.index("]")]), use])
    if counts:
        raise ValueError(f"Missing guide sections: {list(counts)}")
    summary.append(
        ["**Total**", f"**{len(catalog())}**", f"**{len(TOOLS) - len(catalog())}**", ""]
    )
    return guide[:start] + _table(summary, (1, 2)) + guide[end:]


async def main() -> None:
    """Generate documentation without connecting to FreeCAD or calling handlers."""

    async def offline() -> None:
        raise RuntimeError("Documentation must not access the bridge")

    server = MCPServer("reference")
    register_all_tools(server, offline, allow_unsafe_code=True)
    schemas = {tool.name: tool.input_schema for tool in await server.list_tools()}
    GUIDE.write_text(
        render(GUIDE.read_text(encoding="utf-8"), schemas), encoding="utf-8"
    )


if __name__ == "__main__":
    asyncio.run(main())
