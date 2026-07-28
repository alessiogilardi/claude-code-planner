#!/usr/bin/env python3
"""Bump the plugin's version across every file that pins it, in lockstep.

The version lives, and must stay identical, in three places:

* ``.claude-plugin/plugin.json``      -> ``version``            (source of truth)
* ``.claude-plugin/marketplace.json`` -> ``plugins[name].version``
* ``pyproject.toml``                  -> ``[project] version``

This script is the single deterministic way to move that number. It follows
Semantic Versioning (``MAJOR.MINOR.PATCH``); ``breaking`` is accepted as an
alias for ``major``.

Usage (run from the repository root)::

    # 1. Rewrite the three files + prepend a CHANGELOG entry. No commit, no tag.
    uv run --no-project python scripts/bump_version.py minor "Add versioning"

    # 2. Commit the bump with the /commit skill, then tag the committed bump.
    uv run --no-project python scripts/bump_version.py tag

    # Verify the three files agree (also enforced by the test suite).
    uv run --no-project python scripts/bump_version.py check

Tagging is a separate step on purpose: an annotated tag must point at the
commit that *contains* the bump, and this repository creates commits only
through the ``commit`` skill — so the script never commits on your behalf.
It also never pushes; ``git push --tags`` stays a deliberate manual act.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

PLUGIN_JSON = REPO_ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE_JSON = REPO_ROOT / ".claude-plugin" / "marketplace.json"
PYPROJECT_TOML = REPO_ROOT / "pyproject.toml"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"

PLUGIN_NAME = "claude-planner"

# CLI keyword -> SemVer component to increment. ``breaking`` mirrors ``major``.
LEVELS = {"major": "major", "breaking": "major", "minor": "minor", "patch": "patch"}

_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
# The [project] version line in pyproject.toml (there is exactly one).
_PYPROJECT_VERSION_RE = re.compile(r'(?m)^(version\s*=\s*")([^"]+)(")')
_UNRELEASED_RE = re.compile(r"## \[Unreleased\]\n")


class BumpError(Exception):
    """A recoverable, user-facing error (drift, bad level, dirty tree...)."""


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def next_version(current: str, level: str) -> str:
    """Return ``current`` incremented at the SemVer component for ``level``.

    Args:
        current: The current version as ``MAJOR.MINOR.PATCH``.
        level: One of the keys in :data:`LEVELS`.

    Raises:
        BumpError: If ``current`` is not valid SemVer or ``level`` is unknown.
    """
    match = _SEMVER_RE.match(current)
    if match is None:
        raise BumpError(f"current version is not MAJOR.MINOR.PATCH: {current!r}")
    if level not in LEVELS:
        raise BumpError(f"unknown level {level!r}; expected one of {sorted(LEVELS)}")

    major, minor, patch = (int(part) for part in match.groups())
    component = LEVELS[level]
    if component == "major":
        return f"{major + 1}.0.0"
    if component == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


# --------------------------------------------------------------------------- #
# Readers
# --------------------------------------------------------------------------- #
def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _plugin_version() -> str:
    return str(_read_json(PLUGIN_JSON)["version"])


def _marketplace_version() -> str:
    manifest = _read_json(MARKETPLACE_JSON)
    for plugin in manifest.get("plugins", []):
        if plugin.get("name") == PLUGIN_NAME:
            return str(plugin["version"])
    raise BumpError(f"plugin {PLUGIN_NAME!r} not found in {MARKETPLACE_JSON.name}")


def _pyproject_version() -> str:
    match = _PYPROJECT_VERSION_RE.search(PYPROJECT_TOML.read_text(encoding="utf-8"))
    if match is None:
        raise BumpError(f"no [project] version line found in {PYPROJECT_TOML.name}")
    return match.group(2)


def current_versions() -> dict[str, str]:
    """Return the version pinned in each file, keyed by a short label."""
    return {
        "plugin.json": _plugin_version(),
        "marketplace.json": _marketplace_version(),
        "pyproject.toml": _pyproject_version(),
    }


def synced_version() -> str:
    """Return the single version shared by all files, or raise on drift.

    Raises:
        BumpError: If the files do not all pin the same version.
    """
    versions = current_versions()
    distinct = set(versions.values())
    if len(distinct) != 1:
        detail = ", ".join(f"{name}={ver}" for name, ver in versions.items())
        raise BumpError(f"version drift across files: {detail}")
    return distinct.pop()


# --------------------------------------------------------------------------- #
# Writers
# --------------------------------------------------------------------------- #
def _write_json(path: Path, data: dict) -> None:
    """Serialise with the repo's 2-space, newline-terminated JSON style."""
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _set_plugin_version(new: str) -> None:
    data = _read_json(PLUGIN_JSON)
    data["version"] = new
    _write_json(PLUGIN_JSON, data)


def _set_marketplace_version(new: str) -> None:
    data = _read_json(MARKETPLACE_JSON)
    for plugin in data.get("plugins", []):
        if plugin.get("name") == PLUGIN_NAME:
            plugin["version"] = new
            _write_json(MARKETPLACE_JSON, data)
            return
    raise BumpError(f"plugin {PLUGIN_NAME!r} not found in {MARKETPLACE_JSON.name}")


def _set_pyproject_version(new: str) -> None:
    text = PYPROJECT_TOML.read_text(encoding="utf-8")
    updated, count = _PYPROJECT_VERSION_RE.subn(rf"\g<1>{new}\g<3>", text, count=1)
    if count != 1:
        raise BumpError(f"could not rewrite version line in {PYPROJECT_TOML.name}")
    PYPROJECT_TOML.write_text(updated, encoding="utf-8")


def _prepend_changelog(new: str, level: str, summary: str) -> None:
    """Insert a dated release section directly under the Unreleased heading."""
    text = CHANGELOG.read_text(encoding="utf-8")
    today = datetime.now(UTC).astimezone().date().isoformat()
    entry = f"## [Unreleased]\n\n## [{new}] - {today}\n- ({level}) {summary}\n"
    updated, count = _UNRELEASED_RE.subn(entry, text, count=1)
    if count != 1:
        raise BumpError(f"no '## [Unreleased]' heading found in {CHANGELOG.name}")
    CHANGELOG.write_text(updated, encoding="utf-8")


# --------------------------------------------------------------------------- #
# Git (tag phase only)
# --------------------------------------------------------------------------- #
def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )


def _tag_exists(tag: str) -> bool:
    return _git("rev-parse", "-q", "--verify", f"refs/tags/{tag}").returncode == 0


def _tracked_files_dirty() -> list[str]:
    """Return the version-bearing files that have uncommitted changes."""
    tracked = [PLUGIN_JSON, MARKETPLACE_JSON, PYPROJECT_TOML, CHANGELOG]
    rel = [str(p.relative_to(REPO_ROOT)) for p in tracked]
    result = _git("status", "--porcelain", "--", *rel)
    return [line[3:] for line in result.stdout.splitlines() if line.strip()]


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def cmd_bump(level: str, summary: str) -> int:
    current = synced_version()
    new = next_version(current, level)

    _set_plugin_version(new)
    _set_marketplace_version(new)
    _set_pyproject_version(new)
    _prepend_changelog(new, LEVELS[level], summary)

    print(f"Bumped {current} -> {new} ({level}) in:")
    print(f"  {PLUGIN_JSON.relative_to(REPO_ROOT)}")
    print(f"  {MARKETPLACE_JSON.relative_to(REPO_ROOT)}")
    print(f"  {PYPROJECT_TOML.relative_to(REPO_ROOT)}")
    print(f"  {CHANGELOG.relative_to(REPO_ROOT)}")
    print()
    print("Next: review, commit with the /commit skill, then run:")
    print("  uv run --no-project python scripts/bump_version.py tag")
    return 0


def cmd_tag() -> int:
    version = synced_version()
    tag = f"v{version}"

    if _tag_exists(tag):
        raise BumpError(f"tag {tag} already exists")
    dirty = _tracked_files_dirty()
    if dirty:
        listing = ", ".join(dirty)
        raise BumpError(
            f"commit the bump before tagging — uncommitted: {listing}. "
            "Use the /commit skill, then re-run this command."
        )

    result = _git("tag", "-a", tag, "-m", f"Release {version}")
    if result.returncode != 0:
        raise BumpError(f"git tag failed: {result.stderr.strip()}")

    print(f"Created annotated tag {tag} on HEAD.")
    print(f"Push it when ready:  git push origin {tag}")
    return 0


def cmd_check() -> int:
    version = synced_version()  # raises on drift
    print(f"OK: all files pin {version}")
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bump_version.py",
        description="Bump the claude-planner plugin version in lockstep.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for level in ("major", "minor", "patch", "breaking"):
        level_parser = sub.add_parser(level, help=f"bump the {level} component")
        level_parser.add_argument(
            "summary",
            nargs="*",
            help="one-line changelog summary of what changed",
        )

    sub.add_parser("tag", help="create the annotated vX.Y.Z tag on HEAD")
    sub.add_parser("check", help="verify the three files pin the same version")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "tag":
            return cmd_tag()
        if args.command == "check":
            return cmd_check()
        summary = " ".join(args.summary).strip() or "_No summary provided._"
        return cmd_bump(args.command, summary)
    except BumpError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
