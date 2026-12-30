"""Select the newest eligible weekly Linux AppImage from GitHub release metadata."""

import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TextIO

MAX_AGE = timedelta(days=14)
DOWNLOAD = "https://github.com/FreeCAD/FreeCAD/releases/download"


def resolve(
    releases: list[dict[str, Any]], arch: str, now: datetime, output: TextIO
) -> None:
    """Write Actions outputs. Only a missing AppImage permits trying an older tag."""
    weeklies = sorted(
        (
            release
            for release in releases
            if release["prerelease"] is True
            and release["draft"] is False
            and release["tag_name"].startswith("weekly-")
        ),
        key=lambda release: release["published_at"],
        reverse=True,
    )
    if not weeklies:
        raise ValueError("No published FreeCAD weekly releases found")

    pattern = re.compile(rf"Linux-{re.escape(arch)}(?:[-.].+)?\.AppImage$")
    for index, release in enumerate(weeklies):
        tag = release["tag_name"]
        if not re.fullmatch(r"weekly-[0-9]{4}\.[0-9]{2}\.[0-9]{2}", tag):
            raise ValueError("Unexpected FreeCAD weekly tag")
        published = datetime.fromisoformat(release["published_at"])
        if published > now:
            raise ValueError(f"Future publication date for {tag}")
        if index == 0:
            print(f"requested={tag}", file=output)
        elif now - published > MAX_AGE:
            break

        assets = [a for a in release["assets"] if pattern.search(a["name"])]
        if not assets:
            print(
                f"::warning title=Incomplete FreeCAD weekly::{tag} has no Linux-{arch} AppImage. Checking earlier weeklies within 14 days."
            )
            continue
        if len(assets) != 1:
            raise ValueError(f"Ambiguous Linux-{arch} AppImages for {tag}")
        asset = assets[0]
        if not re.fullmatch(r"[\w.+-]+", asset["name"], re.ASCII):
            raise ValueError(f"Invalid AppImage name for {tag}")
        url = f"{DOWNLOAD}/{tag}/{asset['name']}"
        if asset.get("state") != "uploaded" or asset.get("browser_download_url") != url:
            raise ValueError(f"Invalid FreeCAD AppImage URL or upload state for {tag}")
        digest = asset.get("digest")
        if not isinstance(digest, str) or not re.fullmatch(
            r"sha256:[0-9a-f]{64}", digest
        ):
            raise ValueError(f"Missing or invalid AppImage SHA-256 for {tag}")

        print(f"tag={tag}\nurl={url}\nsha256={digest[7:]}", file=output)
        print(
            f"Requested {weeklies[0]['tag_name']}, selected {tag} ({published.isoformat()})"
        )
        return
    raise ValueError(f"No Linux-{arch} weekly AppImage available within 14 days")


if __name__ == "__main__":
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as outputs:
        try:
            resolve(
                json.load(sys.stdin),
                os.environ["TARGET_ARCH"],
                datetime.now(UTC),
                outputs,
            )
        except ValueError as error:
            sys.exit(str(error))
