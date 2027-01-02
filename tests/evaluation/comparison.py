"""Compare V5 discovery strategies under the V6 fixture policy."""

import argparse
import asyncio
import json
import re
from functools import partial
from typing import Any

import httpx2
from mcp import ClientSession

from freecad_mcp.resources.workflows import WORKFLOWS
from tests.evaluation.discovery import SEARCH, lookup
from tests.evaluation.run_catalog import run, trial

PROFILES = "core,parametric,modeling"
GUIDE = {
    "type": "function",
    "function": {
        "name": "workflow",
        "description": "Load a FreeCAD workflow and its typed tools.",
        "parameters": {
            "type": "object",
            "properties": {"task": {"type": "string", "enum": list(WORKFLOWS)}},
            "required": ["task"],
        },
    },
}


async def read_text(client: ClientSession, uri: str) -> str:
    """Require a single text resource so unexpected responses cannot score as misses."""
    result = await client.read_resource(uri)
    if len(result.contents) != 1 or not isinstance(
        text := getattr(result.contents[0], "text", None), str
    ):
        raise ValueError("Expected one text resource")
    return text


class Discovery:
    """Project only registered schemas, starting fresh on every task."""

    def __init__(
        self, client: ClientSession, tools: list[dict[str, Any]], strategy: str
    ):
        self.client = client
        self.catalog = {t["function"]["name"]: t for t in tools}
        self.strategy = strategy
        self.helpers = {"search_tools": SEARCH}
        if strategy == "guides":
            self.helpers["workflow"] = GUIDE
        self.loaded: dict[str, Any] = {}
        self.lookups: list[str] = []

    @property
    def visible(self) -> list[dict[str, Any]]:
        """Return the cumulative definitions for this conversation."""
        return [*self.helpers.values(), *self.loaded.values()]

    async def read(self, name: str, args: dict[str, Any]) -> str:
        """Resolve a client helper without giving the model arbitrary URI access."""
        guide = name == "workflow"
        value = args.get("task" if guide else "query")
        names: list[str] = []
        text = "No matches"
        if isinstance(value, str) and guide and value in WORKFLOWS:
            text = await self.resource("workflows/" + value)
            names = [s["tool"] for s in json.loads(text).get("steps", [])]
            if names:
                name = "workflow:" + value
        elif (
            not guide
            and isinstance(value, str)
            and (terms := re.findall("[a-zA-Z0-9]+", value))
        ):
            if self.strategy == "names":
                names = lookup(list(self.catalog), value)
                text = json.dumps(names)
            else:
                text = await self.resource("search/" + "-".join(terms))
                names = [m["name"] for m in json.loads(text).get("matches", [])]
        for tool in names:
            self.loaded[tool] = self.catalog[tool]
        self.lookups.append(name if names else "miss:" + name)
        return text

    async def resource(self, suffix: str) -> str:
        """Read the live session, including availability and guidance."""
        return await read_text(self.client, "freecad://discovery/" + suffix)


async def compare(
    client: ClientSession,
    http: httpx2.AsyncClient,
    tools: list[dict[str, Any]],
    key: str,
    path: str,
    instructions: str,
    *,
    strategy: str,
) -> dict[str, Any]:
    """Keep prompts and tool budgets fixed across local conditions."""
    discovery = (
        Discovery(client, tools, strategy)
        if strategy in {"names", "search", "guides"}
        else None
    )
    row = await trial(client, http, tools, key, path, instructions, discovery)
    return dict(row, strategy=strategy, lookups=discovery.lookups if discovery else [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "strategies",
        nargs="+",
        choices=["full", "profile", "names", "search", "guides"],
    )
    for strategy in parser.parse_args().strategies:
        for mode in ("socket", "xmlrpc"):
            asyncio.run(
                run(
                    mode,
                    partial(compare, strategy=strategy),
                    PROFILES if strategy == "profile" else None,
                )
            )
