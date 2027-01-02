"""Read-only discovery over the current MCP registrations and bridge status."""

import json
import re
from collections import Counter
from typing import Any, NamedTuple
from urllib.parse import unquote

from mcp_types import Tool

from freecad_mcp.bridge.base import ConnectionStatus
from freecad_mcp.config import get_config
from freecad_mcp.resources.workflows import WORKFLOWS
from freecad_mcp.tools.catalog import TOOLS, ToolSpec

_LIMIT = 8
_MAX_CHARS = 96
_MAX_WORDS = 8
_SEARCH = "freecad://discovery/search/{query}"
_SCHEMA = "freecad://discovery/schema/{name}"
_INDEX = "freecad://discovery/workflows"
_GUIDE = _INDEX + "/{task}"
RESOURCES = {
    _INDEX: "List workflow guide URIs without loading the steps",
    _GUIDE: "Read one workflow checked against the current session",
    "freecad://discovery": "Session tool counts, environment and search limits",
    _SEARCH: "Find registered tools by keywords or aliases",
    _SCHEMA: "Read one registered tool and its full MCP schema",
}


def _words(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[^\W_]+", text.casefold()))


_FILLER = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "to",
        "from",
        "in",
        "into",
        "by",
        "for",
        "as",
        "with",
        "and",
    ]
)
_NORMAL = {
    "features": "feature",
    "objects": "object",
    "documents": "document",
    "properties": "property",
    "edges": "edge",
    "sketches": "sketch",
    "dimensions": "dimension",
    "modify": "edit",
    "set": "edit",
    "change": "edit",
    "update": "edit",
    "remove": "delete",
    "deletion": "delete",
    "extrusion": "extrude",
    "rebuild": "recompute",
    "recomputation": "recompute",
}


def _terms(words: tuple[str, ...]) -> set[str]:
    # Removing material is a cut. It does not delete the sketch or Body.
    keywords = tuple(w for w in words if w not in _FILLER)
    terms = {
        "cut"
        if w == "remove" and keywords[i + 1 : i + 2] == ("material",)
        else _NORMAL.get(w, w)
        for i, w in enumerate(keywords)
    }
    # In "zoom out in view" the direction is already explicit.
    if "zoom" in terms and "in" in words and terms.isdisjoint({"out", "fit"}):
        terms.add("in")
    return terms


def _matches_prefix(query: set[str], index: set[str], primary: set[str]) -> bool:
    """Complete a name or title prefix without conflating Part and PartDesign."""
    return all(
        q in index
        or (len(q) >= 4 and q != "part" and any(t.startswith(q) for t in primary))
        for q in query
    )


def _ordered_terms(text: str) -> tuple[str, ...]:
    """Normalize both sides of a command comparison without losing word order."""
    return tuple(_NORMAL.get(w, w) for w in _words(text))


_COMMANDS = frozenset(_ordered_terms(name) for name in TOOLS)


def _contains_action(tail: str) -> bool:
    """Distinguish complete commands from common names like Part and Pad."""
    tokens = _ordered_terms(tail)
    # An unsupported format or disabled execution is still a request.
    if {"export", "import", "run", "execute"}.intersection(tokens[:-1]):
        return True
    return any(
        tokens[start:end] in _COMMANDS
        for start in range(len(tokens))
        for end in range(start + 1, len(tokens) + 1)
    )


def _object_target(names: list[str], text: str) -> str | None:
    # Only interpret trailing identifiers as object/document context after
    # trying complete operations. Avoid treating another verb as an identifier.
    syntax = [
        (_NORMAL.get(m[0], m[0]), m.end())
        for m in re.finditer(r"[^\W_]+", text.casefold())
        if m[0] not in _FILLER
    ]
    if len(syntax) < 3 or syntax[1][0] != "object":
        return None
    verb = syntax[0][0]
    target = f"{verb}_object"
    if verb not in {"delete", "edit", "inspect"} or target not in names:
        return None
    # Preserve underscores within FreeCAD identifiers, but still check
    # their components for additional actions such as export_DXF.
    tail = text.casefold()[syntax[1][1] :].lstrip("_")
    identifiers = [w for w in re.findall(r"\w+", tail) if w not in _FILLER]
    # Excluded actions must not silently turn into object identifiers.
    if len(identifiers) > 2 or _contains_action(tail):
        return None
    return target


def _score(
    words: tuple[str, ...],
    query: set[str],
    canonical: tuple[str, ...],
    aliases: list[tuple[str, ...]],
    primary: set[str],
    index: set[str],
) -> int:
    """Prefer precise spelling over broader normalized and prefix matches."""
    if words == canonical:
        return 5
    if words in aliases:
        return 4
    if query <= primary:
        return 3
    if query <= index:
        return 2
    return int(_matches_prefix(query, index, primary))


class _Ranking(NamedTuple):
    """Keep required operations ahead of equally ranked alternatives."""

    matches: list[str]
    refinements: list[str]
    required: int = 1


def _clauses(names: list[str], words: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Keep the longest complete registered label at each clause boundary."""
    labels = {
        tokens
        for name in names
        for label in (name, TOOLS[name].title, *TOOLS[name].aliases)
        if "and" in (tokens := _words(label))
    }
    clauses = []
    start = 0
    ends = [i for i, word in enumerate((*words, "and")) if word == "and"]
    while start <= len(words):
        candidates = [end for end in ends if end >= start]
        stop = next(
            (end for end in reversed(candidates) if words[start:end] in labels),
            candidates[0],
        )
        clauses.append(words[start:stop])
        start = stop + 1
    return clauses


def _search(
    names: list[str], text: str, words: tuple[str, ...]
) -> tuple[list[str], list[str]]:
    """Rank each explicit operation separately. Never return a partial request."""
    if "and" not in words:
        result = _rank(names, words, text)
        return result.matches, result.refinements

    matches: list[str] = []
    alternatives: list[str] = []
    for clause in _clauses(names, words):
        result = _rank(names, clause)
        if not result.matches:
            return [], result.refinements
        matches.extend(result.matches[: result.required])
        alternatives.extend(result.matches[result.required :])
    return list(dict.fromkeys(matches + alternatives)), []


def _coverage(
    ordered: list[str], parts: dict[str, set[str]], query: set[str]
) -> _Ranking:
    """Reserve all operations needed by one clause before adding alternatives."""
    # Each required operation contributes at least one new term. With
    # eight query words and eight slots the required set always fits.
    missing = query.copy()
    required = []
    for name in ordered:
        if missing.intersection(parts[name]):
            required.append(name)
            missing -= parts[name]
    rest = [name for name in ordered if name not in required]
    return _Ranking(required + rest, [], len(required))


def _rank(
    names: list[str], words: tuple[str, ...], context: str | None = None
) -> _Ranking:
    """Rank one clause. Only standalone queries allow implicit object context."""
    query = _terms(words)
    if not query:
        return _Ranking([], [])
    if query == {"delete", "sketch"}:
        # A sketch is a document object. Element deletion cannot substitute
        # for removing it, even when only sketch tools are registered.
        return _Ranking(["delete_object"] if "delete_object" in names else [], [])
    ranked: list[tuple[int, int, str]] = []
    parts: dict[str, set[str]] = {}
    related: list[tuple[int, str]] = []
    for name in names:
        spec = TOOLS[name]
        canonical = _words(name)
        aliases = [_words(a) for a in spec.aliases]
        title = _words(spec.title)
        primary = _terms(canonical + title)
        index = _terms(_words(" ".join((*spec.search_terms, spec.title))))
        score = _score(words, query, canonical, aliases, primary, index)
        if words == title:
            score = max(score, 4)
        if not score:
            # Only combine whole operation names or aliases, never an isolated
            # verb such as "export" in an unsupported format request.
            labels = [_terms(label) for label in [canonical, *aliases]]
            covered = {word for x in labels if len(x) >= 2 and x <= query for word in x}
            if covered:
                parts[name] = covered
            if overlap := (primary & query) - {
                "export",
                "import",
                "create",
                "delete",
                "edit",
                "get",
            }:
                related.append((-len(overlap), name))
            continue
        ranked.append((-score, -len(query & primary), name))
    if ranked:
        ranked.sort()
        if context is None:
            # Keep equally strong alternatives (e.g. STP) but avoid diluting
            # an explicit operation with weaker metadata matches.
            ranked = [item for item in ranked if item[:2] == ranked[0][:2]]
        return _Ranking([name for _, _, name in ranked], [])
    if len(parts) > 1 and set().union(*parts.values()) == query:
        ordered = sorted(parts, key=lambda n: (-len(parts[n]), n))
        return _Ranking(ordered, []) if context else _coverage(ordered, parts, query)
    if context and (target := _object_target(names, context)):
        return _Ranking([target], [])
    return _Ranking([], [name for _, name in sorted(related)[:3]])


def _review(tool: Tool, spec: ToolSpec) -> str:
    """Separate required review from argument-dependent file access."""
    if spec.approval == "code":
        return "code"
    if spec.approval == "none" or get_config().allow_unreviewed_file_operations:
        return "none"
    if spec.file_target:
        field = spec.file_target[0]
        if (
            field in tool.input_schema.get("required", [])
            or spec.name == "save_document"
        ):
            return "file"
    return "conditional"


def _runtime_requirement(name: str, status: ConnectionStatus) -> dict[str, str]:
    """Mirror network bridge flags and the CAM wizard's minimum version."""
    if status.mode == "embedded" and name in {"get_console_log", "get_console_output"}:
        return {"availability": "blocked", "reason": "no_console_history"}
    if name in {"prepare_operation", "get_operation_result"}:
        health = status.health or {}
        if not health.get("operation_tracking"):
            return {"availability": "blocked", "reason": "requires_operation_tracking"}
        if name == "get_operation_result" and not health.get("operation_results"):
            return {"availability": "blocked", "reason": "requires_operation_results"}
    if name == "cam_feeds_speeds":
        version = re.match(r"(\d{1,4})\.(\d{1,4})\b", status.freecad_version or "")
        if not version or tuple(map(int, version.groups())) < (26, 3):
            return {
                "availability": "blocked" if version else "unknown",
                "reason": "requires_freecad_26.3",
            }
    return {}


def _availability(tool: Tool, status: ConnectionStatus | None) -> dict[str, str]:
    """Report known prerequisites only. Never authorize or invoke a tool."""
    spec = TOOLS[tool.name]
    review = _review(tool, spec)
    result = {"availability": "ready", "review": review}
    if status is None:
        return {**result, "availability": "unknown", "reason": "status_unavailable"}
    if not status.connected and tool.name not in {
        "get_connection_status",
        "get_mcp_server_environment",
    }:
        return {**result, "availability": "blocked", "reason": "disconnected"}
    if review in {"code", "file"} and status.mode != "socket":
        return {**result, "availability": "blocked", "reason": "review_needs_socket"}
    if (spec.gui or review in {"code", "file"}) and not status.gui_available:
        return {
            **result,
            "availability": "unknown" if status.gui_available is None else "blocked",
            "reason": "gui_required",
        }
    if extra := _runtime_requirement(tool.name, status):
        return {**result, **extra}
    if review != "none" or spec.category == "cam":
        result["availability"] = "conditional"
    return result


def register_discovery(
    mcp: Any, get_bridge: Any, *, profiles: frozenset[str] | None = None
) -> None:
    """Register bounded search and schema lookup without adding callable tools."""

    async def registered() -> dict[str, Tool]:
        return {t.name: t for t in await mcp.list_tools() if t.name in TOOLS}

    async def snapshot() -> ConnectionStatus | None:
        try:
            bridge = await get_bridge()
            return await bridge.get_status()
        except Exception:
            # Keep registrations visible without exposing bridge errors.
            return None

    @mcp.resource("freecad://discovery")
    async def summary() -> str:
        """Find registered FreeCAD tools and schema URIs for this session."""
        tools = await registered()
        status = await snapshot()
        return json.dumps(
            {
                "registered": len(tools),
                **({"profiles": sorted(profiles)} if profiles else {}),
                "categories": Counter(TOOLS[name].category for name in sorted(tools)),
                "connected": status.connected if status else None,
                "mode": status.mode if status else None,
                "gui_available": status.gui_available if status else None,
                "freecad_version": status.freecad_version if status else None,
                "search": _SEARCH,
                "schema": _SCHEMA,
                "workflows": _INDEX,
                "limit": _LIMIT,
                "max_chars": _MAX_CHARS,
                "max_words": _MAX_WORDS,
            }
        )

    @mcp.resource(_INDEX)
    async def workflow_index() -> str:
        """List task names and URIs without loading any workflow steps."""
        return json.dumps({task: _GUIDE.format(task=task) for task in WORKFLOWS})

    @mcp.resource(_GUIDE)
    async def workflow(task: str) -> str:
        """Read one guide only if its required tools pass session checks."""
        guide = WORKFLOWS.get(task)
        if guide is None:
            return json.dumps({"error": "unknown_workflow", "workflows": _INDEX})

        tools = await registered()
        names = dict.fromkeys(spec.name for spec, _ in guide)
        missing = [name for name in names if name not in tools]
        if missing:
            return json.dumps({"error": "missing_tools", "missing": missing})

        status = await snapshot()
        checks = {name: _availability(tools[name], status) for name in names}
        blockers = {
            name: check
            for name, check in checks.items()
            if check["availability"] in {"blocked", "unknown"}
        }
        if blockers:
            return json.dumps({"error": "workflow_unavailable", "blockers": blockers})

        return json.dumps(
            {
                "task": task,
                "steps": [
                    {"tool": spec.name, "guidance": guidance, **checks[spec.name]}
                    for spec, guidance in guide
                ],
            }
        )

    @mcp.resource(_SEARCH)
    async def search(query: str) -> str:
        """Find registered operations, e.g. freecad://discovery/search/round-edges."""
        query = unquote(query)
        if len(query) > _MAX_CHARS or len(words := _words(query)) > _MAX_WORDS:
            return json.dumps(
                {
                    "error": "query_too_long",
                    "max_chars": _MAX_CHARS,
                    "max_words": _MAX_WORDS,
                }
            )
        tools = await registered()
        ranked, refinements = _search(list(tools), query, words)
        recovery: dict[str, Any] = {}
        if not ranked and len(words) > 1:
            if (
                {"python", "macro", "script"}.intersection(words)
                and {"execute", "execution", "run"}.intersection(words)
                and not {"execute_python", "safe_execute", "run_macro"}.intersection(
                    tools
                )
            ):
                recovery["hint"] = (
                    "No direct Python or macro execution is registered in this session."
                )
            else:
                recovery["refinements"] = refinements
                recovery["hint"] = (
                    "No registered match. Try fewer keywords once. "
                    "Do not substitute a different operation."
                )
        status = await snapshot() if ranked else None
        matches = [
            {
                "name": name,
                "description": TOOLS[name].description,
                **_availability(tools[name], status),
            }
            for name in ranked[:_LIMIT]
        ]
        return json.dumps(
            {
                "total": len(ranked),
                "truncated": len(ranked) > _LIMIT,
                "matches": matches,
                **recovery,
            }
        )

    @mcp.resource(_SCHEMA)
    async def schema(name: str) -> str:
        """Read a full tools/list entry by exact registered name."""
        tool = (await registered()).get(name)
        if tool is None:
            return json.dumps({"registered": False})
        return json.dumps(
            {
                "registered": True,
                **_availability(tool, await snapshot()),
                "tool": tool.model_dump(mode="json", by_alias=True, exclude_none=True),
            }
        )
