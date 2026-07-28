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

    # ...or let gitmoji commits since the last v-tag decide the level (never
    # major — a breaking change stays the manual `major` command above):
    uv run --no-project python scripts/bump_version.py auto

    # 2. Commit the bump with the /commit skill, then tag the committed bump.
    uv run --no-project python scripts/bump_version.py tag

    # Verify the three files agree (also enforced by the test suite).
    uv run --no-project python scripts/bump_version.py check

    # Pre-push gate for main: fail if a release is due but was not applied.
    uv run --no-project python scripts/bump_version.py verify-release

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

# Severity ranking, shared by the auto-level and release-adequacy logic.
RANK = {"none": 0, "patch": 1, "minor": 2, "major": 3}

# Gitmoji prefix -> the auto-bump level it implies. The `auto` command never
# emits `major`: a breaking change is a deliberate, human-confirmed act via
# `bump_version.py major` (gitmoji carries no reliable breaking marker).
# Anything unmapped defaults to `patch` (a shipped change of unknown weight);
# entries below that are release-irrelevant map to `none`.
GITMOJI_LEVEL = {
    "✨": "minor",  # new feature
    "🎉": "minor",  # initial / notable capability
    "🌱": "minor",  # seed data
    "🏗️": "minor",  # architectural change
    "🏷️": "minor",  # new/updated public types
    "🐛": "patch",  # bug fix
    "🩹": "patch",  # simple fix
    "🚑️": "patch",  # critical hotfix
    "♻️": "patch",  # refactor
    "⚡️": "patch",  # performance
    "🔒️": "patch",  # security fix
    "🔥": "patch",  # removal (breaking removals need a manual major)
    "⏪️": "patch",  # revert
    "📦": "patch",  # dependency change
    "📝": "none",  # docs only
    "✅": "none",  # tests only
    "🔧": "none",  # config / tooling
    "💄": "none",  # formatting
    "💡": "none",  # comments
    "🚚": "none",  # move / rename
}
_DEFAULT_SUBJECT_LEVEL = "patch"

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


def level_for_subject(subject: str) -> str:
    """Map a gitmoji commit subject to its auto-bump level.

    Matching ignores the U+FE0F variation selector so ``♻️`` and ``♻`` are
    treated identically. Unrecognised prefixes fall back to
    :data:`_DEFAULT_SUBJECT_LEVEL`.
    """
    normalized = subject.strip().replace("️", "")
    for emoji, level in GITMOJI_LEVEL.items():
        if normalized.startswith(emoji.replace("️", "")):
            return level
    return _DEFAULT_SUBJECT_LEVEL


def aggregate_level(subjects: list[str]) -> str:
    """Return the highest-severity level implied by ``subjects``.

    ``none`` when the list is empty or every subject is release-irrelevant.
    Never returns ``major`` — auto-bumping stops at ``minor`` by design.
    """
    best = "none"
    for subject in subjects:
        level = level_for_subject(subject)
        if RANK[level] > RANK[best]:
            best = level
    return best


def actual_bump_level(old: str, new: str) -> str:
    """Classify the SemVer distance from ``old`` to ``new``.

    Returns ``none`` if equal, else the highest component that increased, or
    raises if ``new`` is not strictly ahead of ``old``.
    """
    old_parts = _SEMVER_RE.match(old)
    new_parts = _SEMVER_RE.match(new)
    if old_parts is None or new_parts is None:
        raise BumpError(f"invalid version comparison: {old!r} -> {new!r}")
    o = tuple(int(p) for p in old_parts.groups())
    n = tuple(int(p) for p in new_parts.groups())
    if n == o:
        return "none"
    if n < o:
        raise BumpError(f"version went backwards: {old} -> {new}")
    if n[0] != o[0]:
        return "major"
    if n[1] != o[1]:
        return "minor"
    return "patch"


def evaluate_release(base: str, current: str, subjects: list[str]) -> tuple[bool, str]:
    """Decide whether ``current`` bumps enough for the commits since a release.

    Args:
        base: The version at the last release tag.
        current: The version pinned in the working tree now.
        subjects: Commit subjects added since ``base``.

    Returns:
        ``(ok, message)``. ``ok`` is False when the required level exceeds the
        bump actually applied — i.e. a release is due but was not performed.
    """
    required = aggregate_level(subjects)
    applied = actual_bump_level(base, current)
    if RANK[applied] >= RANK[required]:
        if required == "none":
            return True, f"No version-affecting commits since {base}."
        return True, f"OK: {applied} bump covers the required {required}."
    return False, (
        f"{len(subjects)} commit(s) since {base} require a {required} bump, "
        f"but the version is still {current} ({applied or 'unchanged'}). "
        f'Run: bump_version.py auto   (or bump_version.py major "..." if breaking).'
    )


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
    # Force UTF-8: git subjects carry gitmoji, and the Windows default
    # (cp1252) cannot decode them — decoding must not depend on the locale.
    return subprocess.run(
        ["git", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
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


def _last_release_tag() -> str | None:
    """Return the most recent ``v*`` tag reachable from HEAD, or None."""
    result = _git("describe", "--tags", "--abbrev=0", "--match", "v*")
    return result.stdout.strip() if result.returncode == 0 else None


def commits_since_last_release() -> tuple[str | None, list[str]]:
    """Return ``(base_version, subjects)`` for commits since the last v-tag.

    ``base_version`` is None when no ``v*`` tag exists yet (the baseline is
    not established); ``subjects`` is then the full reachable history.
    """
    tag = _last_release_tag()
    revision_range = f"{tag}..HEAD" if tag else "HEAD"
    result = _git("log", "--no-merges", "--format=%s", revision_range)
    subjects = [line for line in result.stdout.splitlines() if line.strip()]
    base = tag[1:] if tag else None
    return base, subjects


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def _apply_bump(level: str, summary: str) -> str:
    """Write ``level``'s bump across the version files + CHANGELOG.

    Returns the new version string. Raises on drift (via ``synced_version``).
    """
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
    return new


def cmd_bump(level: str, summary: str) -> int:
    _apply_bump(level, summary)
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


def cmd_auto(summary: str) -> int:
    """Compute the level from commits since the last release and apply it.

    Never selects ``major`` — a breaking change stays a manual
    ``bump_version.py major``.
    """
    base, subjects = commits_since_last_release()
    origin = f"v{base}" if base else "the start of history"
    level = aggregate_level(subjects)

    print(f"Scanned {len(subjects)} commit(s) since {origin}: detected {level}.")
    driving = [s for s in subjects if level_for_subject(s) == level]
    for subject in driving:
        print(f"  {subject}")

    if level == "none":
        print("No version-affecting commits. Nothing to bump.")
        return 0

    if not summary:
        summary = f"Release aggregating {len(subjects)} commit(s) since {origin}."
    _apply_bump(level, summary)
    print()
    print("Review CHANGELOG.md, commit with the /commit skill, then run:")
    print("  uv run --no-project python scripts/bump_version.py tag")
    return 0


def cmd_verify_release() -> int:
    """Pre-push gate: fail if a release is due for `main` but was not applied.

    Fail-open when no baseline tag exists yet (the versioning baseline is not
    established) — it never blocks the very first release.
    """
    base, subjects = commits_since_last_release()
    if base is None:
        print("verify-release: no v* tag yet — skipping (tag v0.1.0 to start).")
        return 0

    current = synced_version()
    ok, message = evaluate_release(base, current, subjects)
    print(f"verify-release: {message}")
    return 0 if ok else 1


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

    auto_parser = sub.add_parser(
        "auto", help="bump minor/patch from gitmoji commits since the last v-tag"
    )
    auto_parser.add_argument(
        "summary", nargs="*", help="one-line changelog summary (default: synthesised)"
    )

    sub.add_parser("tag", help="create the annotated vX.Y.Z tag on HEAD")
    sub.add_parser("check", help="verify the three files pin the same version")
    sub.add_parser(
        "verify-release",
        help="pre-push gate: fail if a release is due for main but not applied",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "tag":
            return cmd_tag()
        if args.command == "check":
            return cmd_check()
        if args.command == "verify-release":
            return cmd_verify_release()
        if args.command == "auto":
            return cmd_auto(" ".join(args.summary).strip())
        summary = " ".join(args.summary).strip() or "_No summary provided._"
        return cmd_bump(args.command, summary)
    except BumpError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _force_utf8_streams() -> None:
    """Make stdout/stderr UTF-8 so gitmoji subjects print on any locale.

    Kept out of ``main`` so importing the module (tests) never mutates the
    interpreter's global streams.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


if __name__ == "__main__":
    _force_utf8_streams()
    raise SystemExit(main())
