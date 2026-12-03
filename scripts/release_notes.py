"""Check a release tag and print its notes from CHANGELOG.md.

Usage: python scripts/release_notes.py v1.2.3 > notes.md

The release workflow runs this before it publishes anything. It fails when:
- the tag is not `v` + a semantic version (`v1.2.3`, `v1.2.3-rc.1`);
- `pyproject.toml`, `frontend/package.json` or the Helm chart (`version` and
  `appVersion` in `deploy/helm/kramio/Chart.yaml`) has a different version;
- CHANGELOG.md has no dated section `## [1.2.3] — YYYY-MM-DD` with content.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG = re.compile(r"^v(?P<version>\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)$")
SECTION = re.compile(r"^## \[(?P<version>[^\]]+)\] [—-] (?P<date>\d{4}-\d{2}-\d{2})\s*$")


class ReleaseError(Exception):
    pass


def version_from_tag(tag: str) -> str:
    match = TAG.match(tag)
    if match is None:
        raise ReleaseError(f"Tag {tag!r} is not v<major>.<minor>.<patch>[-<pre-release>].")
    return match["version"]


CHART = "deploy/helm/kramio/Chart.yaml"


def chart_field(chart: str, field: str) -> str:
    """A top-level `field: value` of Chart.yaml (quotes removed); '' when missing."""
    match = re.search(rf"^{field}:\s*[\"']?([^\"'\s#]+)", chart, re.MULTILINE)
    return match[1] if match else ""


def project_versions(root: Path) -> dict[str, str]:
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    package = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))
    chart = (root / CHART).read_text(encoding="utf-8")
    return {
        "pyproject.toml": pyproject["project"]["version"],
        "frontend/package.json": package["version"],
        f"{CHART} version": chart_field(chart, "version"),
        f"{CHART} appVersion": chart_field(chart, "appVersion"),
    }


def changelog_section(changelog: str, version: str) -> str:
    """Return the body of the dated section for `version`, without its heading."""
    lines = changelog.splitlines()
    start = None
    for index, line in enumerate(lines):
        match = SECTION.match(line)
        if match and match["version"] == version:
            start = index + 1
            break
    if start is None:
        raise ReleaseError(
            f"CHANGELOG.md has no section '## [{version}] — YYYY-MM-DD'. "
            "Rename the [Unreleased] section before you tag."
        )
    end = next(
        (index for index in range(start, len(lines)) if lines[index].startswith("## ")),
        len(lines),
    )
    body = "\n".join(lines[start:end]).strip()
    if not body:
        raise ReleaseError(f"The CHANGELOG.md section for {version} is empty.")
    return body + "\n"


def release_notes(tag: str, root: Path = ROOT) -> str:
    version = version_from_tag(tag)
    wrong = {path: found for path, found in project_versions(root).items() if found != version}
    if wrong:
        details = ", ".join(f"{path} has {found}" for path, found in wrong.items())
        raise ReleaseError(f"Tag {tag} does not match the project version: {details}.")
    return changelog_section((root / "CHANGELOG.md").read_text(encoding="utf-8"), version)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python scripts/release_notes.py v1.2.3", file=sys.stderr)
        return 2
    try:
        sys.stdout.write(release_notes(argv[1]))
    except ReleaseError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
