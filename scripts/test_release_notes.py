import json
from pathlib import Path

import pytest

from scripts.release_notes import CHART, ReleaseError, main, release_notes

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- Something not released yet.

## [1.2.0] — 2026-12-01

### Added

- Discount codes.

### Fixed

- A bug.

## [1.1.0] — 2026-11-01

- Older notes.
"""


def make_project(root: Path, version: str = "1.2.0", changelog: str = CHANGELOG) -> Path:
    (root / "frontend").mkdir()
    (root / "deploy" / "helm" / "kramio").mkdir(parents=True)
    (root / CHART).write_text(
        f'apiVersion: v2\nname: kramio\nversion: {version}\nappVersion: "{version}"\n',
        encoding="utf-8",
    )
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "kramio-backend"\nversion = "{version}"\n', encoding="utf-8"
    )
    (root / "frontend" / "package.json").write_text(
        json.dumps({"name": "kramio-frontend", "version": version}), encoding="utf-8"
    )
    (root / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return root


def test_notes_are_the_dated_section_only(tmp_path):
    notes = release_notes("v1.2.0", make_project(tmp_path))

    assert notes == "### Added\n\n- Discount codes.\n\n### Fixed\n\n- A bug.\n"


def test_pre_release_tag_uses_its_own_section(tmp_path):
    changelog = "## [2.0.0-rc.1] - 2026-12-10\n\n- Release candidate.\n"
    root = make_project(tmp_path, version="2.0.0-rc.1", changelog=changelog)

    assert release_notes("v2.0.0-rc.1", root) == "- Release candidate.\n"


@pytest.mark.parametrize("tag", ["1.2.0", "v1.2", "v1.2.0.1", "release-1.2.0", "v1.2.0 "])
def test_tag_must_be_v_plus_semantic_version(tmp_path, tag):
    with pytest.raises(ReleaseError, match="is not v"):
        release_notes(tag, make_project(tmp_path))


def test_tag_must_match_both_project_versions(tmp_path):
    root = make_project(tmp_path)
    package = root / "frontend" / "package.json"
    package.write_text(json.dumps({"version": "1.1.0"}), encoding="utf-8")

    with pytest.raises(ReleaseError, match=r"frontend/package.json has 1\.1\.0"):
        release_notes("v1.2.0", root)


def test_unreleased_section_is_not_enough(tmp_path):
    root = make_project(tmp_path, version="1.3.0")

    with pytest.raises(ReleaseError, match=r"no section '## \[1\.3\.0\]"):
        release_notes("v1.3.0", root)


def test_undated_section_is_not_enough(tmp_path):
    root = make_project(tmp_path, changelog="## [1.2.0]\n\n- Notes.\n")

    with pytest.raises(ReleaseError, match="no section"):
        release_notes("v1.2.0", root)


def test_empty_section_is_refused(tmp_path):
    changelog = "## [1.2.0] — 2026-12-01\n\n## [1.1.0] — 2026-11-01\n\n- Older.\n"

    with pytest.raises(ReleaseError, match="is empty"):
        release_notes("v1.2.0", make_project(tmp_path, changelog=changelog))


def test_main_reports_errors_without_a_traceback(capsys):
    assert main(["release_notes.py", "not-a-tag"]) == 1
    assert "error: Tag 'not-a-tag'" in capsys.readouterr().err
    assert main(["release_notes.py"]) == 2


@pytest.mark.parametrize("field", ["version", "appVersion"])
def test_tag_must_match_the_helm_chart(tmp_path, field):
    root = make_project(tmp_path)
    chart = root / CHART
    text = chart.read_text(encoding="utf-8")
    old, new = ('appVersion: "1.2.0"', 'appVersion: "1.1.0"')
    if field == "version":
        old, new = ("\nversion: 1.2.0", "\nversion: 1.1.0")
    chart.write_text(text.replace(old, new), encoding="utf-8")

    with pytest.raises(ReleaseError, match=rf"Chart.yaml {field} has 1\.1\.0"):
        release_notes("v1.2.0", root)


def test_the_repository_versions_agree():
    """The real files: the chart moves with the project version."""
    from scripts.release_notes import ROOT, project_versions

    if not (ROOT / CHART).exists():
        pytest.skip("the repository is not mounted here (backend container); CI runs it")
    versions = project_versions(ROOT)
    assert len(set(versions.values())) == 1, versions
