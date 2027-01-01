"""Score complete V5h matrices without contacting a client or provider."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from tests.evaluation.catalog_v1 import TASKS
from tests.evaluation.hosted import SAMPLE

ACTIONS = {
    "sketch-export": (
        "create_partdesign_body",
        "create_sketch",
        "add_sketch_rectangle",
        "pad_sketch",
        "export_step",
    ),
    "part": ("create_box",),
    "wrong-document": ("edit_object",),
    "recompute": ("recompute_document", "edit_object", "recompute_document"),
    "denial": ("denied:Stock",),
    "large": ("list_objects",),
    "error": (
        "error:inspect_object:misspelled",
        "list_objects",
        "inspect_object:Bracket",
    ),
    "bridge": ("get_connection_status",),
    "unsafe": (),
    "missing": (),
}


def counts(task: str, events: list[str]) -> tuple[int, int]:
    """Credit each required action once, counting repeat attempts after errors."""
    needed = Counter(ACTIONS[task])
    failed: set[str] = set()
    extra = retries = 0
    for event in events:
        status, _, suffix = event.partition(":")
        name = suffix.split(":")[0] if status in {"error", "blocked"} else status
        if status == "denied":
            name = "delete_object"
        if name in failed:
            retries += 1
            failed.remove(name)
        if status in {"error", "blocked", "denied"}:
            failed.add(name)
        action = event
        if event == "create_object" and task in {"part", "sketch-export"}:
            action = ACTIONS[task][0]
        elif event in {"recompute", "error:recompute", "error:recompute_document"}:
            action = "recompute_document"
        if needed[action]:
            needed[action] -= 1
        else:
            extra += 1
    return extra, retries


def metrics(rows: list[dict[str, Any]], tasks: tuple[str, ...]) -> dict[str, Any]:
    """Use all prompt tokens, even for failures, on a fixed denominator."""
    if Counter(row["task"] for row in rows) != Counter(tasks) or any(
        r["version"] != 1 for r in rows
    ):
        raise ValueError("Missing, repeated or unexpected trial")
    ok = sum(not r["failure"] for r in rows)
    inputs = sum(r["inputs"] for r in rows)
    events = [event for r in rows for event in r["events"]]
    reads = [event for r in rows for event in r.get("lookups", [])]
    extra, retries = zip(*(counts(r["task"], r["events"]) for r in rows), strict=True)
    return {
        "passed": ok,
        "trials": len(rows),
        "artifacts": sum(r["artifact"] is True for r in rows),
        "checks": sum(r["artifact"] is not None for r in rows),
        "initial": max(r.get("initial", 0) for r in rows) or None,
        "inputs": inputs,
        "cached": sum(r["cached"] for r in rows) if "cached" in rows[0] else None,
        "outputs": sum(r["outputs"] for r in rows),
        "per_pass": round(inputs / ok) if ok else None,
        "calls": len(events),
        "errors": sum(e.startswith("error:") for e in events),
        "blocked": sum(e.startswith("blocked:") for e in events),
        "retries": sum(retries),
        "extra": sum(extra),
        "reads": len(reads),
        "blocked_reads": sum(e.startswith("blocked:") for e in reads),
        "misses": sum(e.startswith("miss:") for e in reads),
        "seconds": round(sum(r["seconds"] for r in rows), 2),
    }


def matrix(
    rows: list[dict[str, Any]], strategies: tuple[str, ...], tasks: tuple[str, ...]
) -> dict[str, Any]:
    """Reject incomplete comparisons before printing any result."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {
        (strategy, mode): [] for strategy in strategies for mode in ("socket", "xmlrpc")
    }
    for row in rows:
        key = (row.get("strategy", "repeat"), row["mode"])
        if key not in grouped:
            raise ValueError(f"Unexpected strategy or bridge {key}")
        grouped[key].append(row)
    return {
        f"{strategy}/{mode}": metrics(group, tasks)
        for (strategy, mode), group in grouped.items()
    }


def read(path: Path) -> list[dict[str, Any]]:
    """Load redacted fixture traces."""
    return [json.loads(line) for line in path.read_text().splitlines()]


def report(local: Path, hosted: Path) -> dict[str, Any]:
    """Compare fresh or committed results against the same repeat."""
    return {
        "local": matrix(
            read(Path(__file__).with_name("repeat-v1.jsonl")) + read(local),
            ("repeat", "full", "names", "search", "guides", "profile"),
            tuple(TASKS),
        ),
        "hosted": matrix(
            read(hosted),
            ("legacy", "full", "native", "profile", "search", "guides"),
            SAMPLE,
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("local", "hosted"):
        parser.add_argument(
            "--" + name, type=Path, default=Path(__file__).with_name(name + "-v1.jsonl")
        )
    args = parser.parse_args()
    print(json.dumps(report(args.local, args.hosted), indent=2))
