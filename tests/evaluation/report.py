"""Summarize a complete catalog run from JSON lines on standard input."""

import json
import sys
from collections import Counter
from typing import Any

from tests.evaluation.catalog_v1 import TASKS


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Require the same denominator for comparisons, including unsuccessful trials."""
    expected = {(mode, name) for mode in ("socket", "xmlrpc") for name in TASKS}
    if (
        len(rows) != len(expected)
        or {(r["mode"], r["task"]) for r in rows} != expected
        or any(r["version"] != 1 for r in rows)
    ):
        raise ValueError("Expected every v1 task once per transport")
    events = [e for r in rows for e in r["events"]]
    failures = Counter(r["failure"] for r in rows if r["failure"])
    completed = len(rows) - failures.total()
    return {
        "trials": len(rows),
        "completed": completed,
        "percent": 100 * completed / len(rows),
        "failures": dict(failures),
        "requested": len(events),
        "dispatched": sum(not e.startswith(("blocked:", "denied:")) for e in events),
        "inputs": sum(r["inputs"] for r in rows),
        "outputs": sum(r["outputs"] for r in rows),
        "seconds": round(sum(r["seconds"] for r in rows), 2),
    }


if __name__ == "__main__":
    print(json.dumps(summarize([json.loads(line) for line in sys.stdin]), indent=2))
