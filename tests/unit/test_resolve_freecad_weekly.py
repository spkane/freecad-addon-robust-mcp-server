"""Weekly GUI release selection and GitHub Actions output contract."""

from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any

import pytest
from scripts.resolve_freecad_weekly import resolve

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)


def weekly(age: int, arch: str = "x86_64") -> dict[str, Any]:
    """Create an uploaded AppImage in GitHub release API format."""
    published = NOW - timedelta(days=age)
    tag = f"weekly-{published:%Y.%m.%d}"
    name = f"FreeCAD_{tag}-Linux-{arch}.AppImage"
    return {
        "tag_name": tag,
        "published_at": published.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prerelease": True,
        "draft": False,
        "assets": [
            {
                "name": name,
                "browser_download_url": f"https://github.com/FreeCAD/FreeCAD/releases/download/{tag}/{name}",
                "state": "uploaded",
                "digest": "sha256:" + "a" * 64,
            }
        ],
    }


@pytest.mark.parametrize("fallback", [True, False])
def test_latest_or_most_recent_available(
    fallback: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ignore drafts, stable, unrelated prereleases, sidecars and other architectures."""
    latest = weekly(1, "aarch64" if fallback else "x86_64")
    latest["assets"].append({"name": "FreeCAD-Linux-x86_64.AppImage.zsync"})
    previous = weekly(7)
    releases = [
        {**weekly(0), "draft": True},
        {**weekly(0), "prerelease": False},
        {**weekly(0), "tag_name": "27.0rc1"},
        weekly(10),
        previous,
        latest,
    ]
    output = StringIO()
    resolve(releases, "x86_64", NOW, output)
    selected = previous if fallback else latest
    assert output.getvalue().splitlines() == [
        f"requested={latest['tag_name']}",
        f"tag={selected['tag_name']}",
        "url=" + selected["assets"][0]["browser_download_url"],
        "sha256=" + "a" * 64,
    ]
    log = capsys.readouterr().out
    assert ("::warning" in log) == fallback
    assert latest["tag_name"] in log and selected["tag_name"] in log


def test_inclusive_age_limit() -> None:
    """Use elapsed UTC time even when multiple consecutive weeklies are incomplete."""
    releases = [weekly(2, "aarch64"), weekly(8, "aarch64"), weekly(14)]
    output = StringIO()
    resolve(releases, "x86_64", NOW, output)
    assert "tag=weekly-2026.12.16" in output.getvalue()
    output = StringIO()
    with pytest.raises(ValueError, match="14 days"):
        resolve(releases, "x86_64", NOW + timedelta(seconds=1), output)
    assert output.getvalue() == "requested=weekly-2026.12.28\n"


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize(
    "field,value",
    [
        ("digest", None),
        ("digest", "sha256:bad"),
        ("state", "starter"),
        ("browser_download_url", "https://example.org/swap.AppImage"),
    ],
)
def test_invalid_asset_never_falls_through(
    field: str, value: str | None, fallback: bool
) -> None:
    """Invalid release metadata must stop selection even with older valid assets."""
    candidate = weekly(6)
    candidate["assets"][0][field] = value
    releases = [candidate, weekly(10)]
    if fallback:
        releases.insert(0, weekly(0, "aarch64"))
    output = StringIO()
    with pytest.raises(ValueError, match="AppImage"):
        resolve(releases, "x86_64", NOW, output)
    assert "tag=" not in output.getvalue()


def test_no_weeklies_or_duplicate_assets() -> None:
    """Fail closed when the API cannot identify a unique release or download."""
    with pytest.raises(ValueError, match="No published"):
        resolve([], "x86_64", NOW, StringIO())
    release = weekly(0)
    release["assets"] *= 2
    with pytest.raises(ValueError, match="Ambiguous"):
        resolve([release, weekly(7)], "x86_64", NOW, StringIO())
