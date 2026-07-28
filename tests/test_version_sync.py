"""Tests for scripts/bump_version.py and the version-sync invariant.

Two layers:

* Read-only checks against the real repository — the guard the pre-commit
  pytest gate exists to enforce: the three version files must never drift.
* Isolated behaviour tests that redirect the script's path constants to
  ``tmp_path`` copies, so a bump round-trip is exercised without ever
  mutating the real repository files.
"""

from __future__ import annotations

import json
from types import ModuleType

import pytest


# --------------------------------------------------------------------------- #
# Real-repo invariants (read-only)
# --------------------------------------------------------------------------- #
def test_repo_versions_are_in_sync(bump_version_module: ModuleType) -> None:
    # Raises BumpError on drift; a clean return is the assertion.
    version = bump_version_module.synced_version()
    assert bump_version_module._SEMVER_RE.match(version)


def test_changelog_documents_the_current_version(
    bump_version_module: ModuleType,
) -> None:
    version = bump_version_module.synced_version()
    changelog = bump_version_module.CHANGELOG.read_text(encoding="utf-8")
    assert f"## [{version}]" in changelog


# --------------------------------------------------------------------------- #
# next_version (pure)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("current", "level", "expected"),
    [
        ("0.1.0", "major", "1.0.0"),
        ("0.1.0", "breaking", "1.0.0"),
        ("0.1.0", "minor", "0.2.0"),
        ("0.1.0", "patch", "0.1.1"),
        ("1.4.9", "major", "2.0.0"),
        ("1.4.9", "minor", "1.5.0"),
        ("1.4.9", "patch", "1.4.10"),
    ],
)
def test_next_version(
    bump_version_module: ModuleType, current: str, level: str, expected: str
) -> None:
    assert bump_version_module.next_version(current, level) == expected


def test_next_version_rejects_bad_version(bump_version_module: ModuleType) -> None:
    with pytest.raises(bump_version_module.BumpError):
        bump_version_module.next_version("1.0", "minor")


def test_next_version_rejects_unknown_level(bump_version_module: ModuleType) -> None:
    with pytest.raises(bump_version_module.BumpError):
        bump_version_module.next_version("1.0.0", "mega")


# --------------------------------------------------------------------------- #
# Bump round-trip (isolated on tmp_path)
# --------------------------------------------------------------------------- #
@pytest.fixture
def isolated_repo(bump_version_module: ModuleType, tmp_path, monkeypatch):
    """Redirect the module's path constants at ``tmp_path`` copies.

    Returns the module with ``PLUGIN_JSON``/``MARKETPLACE_JSON``/
    ``PYPROJECT_TOML``/``CHANGELOG``/``REPO_ROOT`` pointing under ``tmp_path``,
    each seeded at version 0.1.0.
    """
    mod = bump_version_module
    plugin = tmp_path / "plugin.json"
    marketplace = tmp_path / "marketplace.json"
    pyproject = tmp_path / "pyproject.toml"
    changelog = tmp_path / "CHANGELOG.md"

    plugin.write_text(
        json.dumps({"name": "claude-planner", "version": "0.1.0"}, indent=2) + "\n",
        encoding="utf-8",
    )
    marketplace.write_text(
        json.dumps(
            {"plugins": [{"name": "claude-planner", "version": "0.1.0"}]}, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    pyproject.write_text(
        '[project]\nname = "claude-planner"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    changelog.write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n- (initial) x\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(mod, "PLUGIN_JSON", plugin)
    monkeypatch.setattr(mod, "MARKETPLACE_JSON", marketplace)
    monkeypatch.setattr(mod, "PYPROJECT_TOML", pyproject)
    monkeypatch.setattr(mod, "CHANGELOG", changelog)
    return mod


def test_bump_moves_every_file_in_lockstep(isolated_repo: ModuleType) -> None:
    mod = isolated_repo
    assert mod.cmd_bump("minor", "Add versioning") == 0

    assert mod.current_versions() == {
        "plugin.json": "0.2.0",
        "marketplace.json": "0.2.0",
        "pyproject.toml": "0.2.0",
    }
    changelog = mod.CHANGELOG.read_text(encoding="utf-8")
    assert "## [Unreleased]" in changelog
    assert "## [0.2.0] -" in changelog
    assert "- (minor) Add versioning" in changelog
    # The prior release entry is preserved, below the new one.
    assert changelog.index("## [0.2.0]") < changelog.index("## [0.1.0]")


def test_breaking_alias_bumps_major(isolated_repo: ModuleType) -> None:
    mod = isolated_repo
    assert mod.cmd_bump("breaking", "Drop legacy") == 0
    assert mod._plugin_version() == "1.0.0"
    # 'breaking' is normalised to the 'major' label in the changelog.
    assert "- (major) Drop legacy" in mod.CHANGELOG.read_text(encoding="utf-8")


def test_bump_refuses_when_files_drift(isolated_repo: ModuleType) -> None:
    mod = isolated_repo
    mod._set_pyproject_version("0.9.9")  # force drift
    with pytest.raises(mod.BumpError, match="drift"):
        mod.cmd_bump("minor", "whatever")


# --------------------------------------------------------------------------- #
# Auto-level from gitmoji commit subjects (pure)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("✨ Add a feature", "minor"),
        ("🏗️ Restructure the pipeline", "minor"),  # with variation selector
        ("🐛 Fix a bug", "patch"),
        ("🔥 Remove dead code", "patch"),  # removal is patch, never auto-major
        ("📝 Document the thing", "none"),
        ("✅ Add tests", "none"),
        ("🚀 Unknown emoji", "patch"),  # unmapped -> conservative default
    ],
)
def test_level_for_subject(
    bump_version_module: ModuleType, subject: str, expected: str
) -> None:
    assert bump_version_module.level_for_subject(subject) == expected


def test_aggregate_level_takes_the_highest(bump_version_module: ModuleType) -> None:
    mod = bump_version_module
    assert mod.aggregate_level(["🐛 fix", "✨ feat", "📝 docs"]) == "minor"
    assert mod.aggregate_level(["🐛 fix", "♻️ refactor"]) == "patch"
    assert mod.aggregate_level(["📝 docs", "✅ tests"]) == "none"
    assert mod.aggregate_level([]) == "none"


def test_aggregate_level_never_returns_major(bump_version_module: ModuleType) -> None:
    # Even a removal + architectural change tops out at minor for `auto`.
    assert bump_version_module.aggregate_level(["🔥 rm", "🏗️ rearchitect"]) == "minor"


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("0.1.0", "0.1.0", "none"),
        ("0.1.0", "0.1.1", "patch"),
        ("0.1.0", "0.2.0", "minor"),
        ("0.1.0", "1.0.0", "major"),
    ],
)
def test_actual_bump_level(
    bump_version_module: ModuleType, old: str, new: str, expected: str
) -> None:
    assert bump_version_module.actual_bump_level(old, new) == expected


def test_actual_bump_level_rejects_backwards(bump_version_module: ModuleType) -> None:
    with pytest.raises(bump_version_module.BumpError):
        bump_version_module.actual_bump_level("0.2.0", "0.1.0")


# --------------------------------------------------------------------------- #
# Release adequacy (pre-push gate brain, pure)
# --------------------------------------------------------------------------- #
def test_evaluate_release_blocks_missing_bump(bump_version_module: ModuleType) -> None:
    ok, message = bump_version_module.evaluate_release(
        "0.1.0", "0.1.0", ["✨ Add a feature"]
    )
    assert ok is False
    assert "minor" in message


def test_evaluate_release_accepts_sufficient_bump(
    bump_version_module: ModuleType,
) -> None:
    ok, _ = bump_version_module.evaluate_release("0.1.0", "0.2.0", ["✨ feat"])
    assert ok is True


def test_evaluate_release_allows_over_bump(bump_version_module: ModuleType) -> None:
    # A manual major satisfies a merely-patch requirement.
    ok, _ = bump_version_module.evaluate_release("0.1.0", "1.0.0", ["🐛 fix"])
    assert ok is True


def test_evaluate_release_ok_when_no_releasable_commits(
    bump_version_module: ModuleType,
) -> None:
    ok, message = bump_version_module.evaluate_release(
        "0.1.0", "0.1.0", ["📝 docs", "✅ tests"]
    )
    assert ok is True
    assert "No version-affecting commits" in message
