"""Repeat V5i sketch-to-STEP in an isolated GUI with another document active."""

import argparse
import asyncio
from functools import partial

from tests.evaluation.comparison import compare
from tests.evaluation.hosted import hosted
from tests.evaluation.run_catalog import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", choices=["local", "hosted"])
    args = parser.parse_args()
    runner = (
        partial(hosted, strategy="guides", old={})
        if args.client == "hosted"
        else partial(compare, strategy="guides")
    )
    for mode in ("socket", "xmlrpc"):
        asyncio.run(run(mode, runner, tasks=("sketch-export",), guard_sketch=True))
