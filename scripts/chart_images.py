"""Check that the Helm chart runs the same service versions as compose.yaml (plan U2.16).

Usage: python3 scripts/chart_images.py

Dependabot updates the images in compose.yaml. The chart's values.yaml must follow, or
the cluster runs other versions than development and CI. A variant suffix may differ
(`rabbitmq:4.4.1-management` in development, `rabbitmq:4.4.1-alpine` in the chart): only
the version before the first `-` is compared.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE = re.compile(r"^\s*image:\s*[\"']?(?P<repo>[^\s:\"']+):(?P<tag>[^\s\"']+)", re.MULTILINE)


def images(text: str) -> dict[str, str]:
    """Repository → version for every `image: repo:tag` line."""
    return {m["repo"]: m["tag"].split("-", 1)[0] for m in IMAGE.finditer(text)}


def differences(compose: str, values: str) -> list[str]:
    dev = images(compose)
    chart = images(values)
    problems = []
    for repo, version in sorted(chart.items()):
        if repo not in dev:
            problems.append(f"{repo}: in the chart, not in compose.yaml")
        elif dev[repo] != version:
            problems.append(f"{repo}: chart {version}, compose.yaml {dev[repo]}")
    return problems


def main() -> int:
    problems = differences(
        (ROOT / "compose.yaml").read_text(encoding="utf-8"),
        (ROOT / "deploy" / "helm" / "kramio" / "values.yaml").read_text(encoding="utf-8"),
    )
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(
            "Update deploy/helm/kramio/values.yaml to the versions in compose.yaml.",
            file=sys.stderr,
        )
        return 1
    print("The chart's images match compose.yaml.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
