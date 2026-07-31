#!/usr/bin/env python3
"""PostToolUse hook: auto-validate a written spec or plan artifact.

Claude Code fires this after every Write/Edit/MultiEdit. It is a thin
dispatcher, not a validator: when the written file is a spec
(``<specs-dir>/NNNN-*.md``) or a plan (``<plans-dir>/*-plan.md``), it runs the
matching bundled validator with the target repository root as cwd and
surfaces any ERROR-level report back to Claude as additional context. For
every other file it is an instant no-op. ``<specs-dir>``/``<plans-dir>``
default to ``specs``/``plans`` but follow whatever a target repo's own
CLAUDE.md declares via the ``claude-planner:config`` line (see
`resolve_artifact_dirs`) — the same customization `bootstrap.py` supports.

Contract with the rest of the plugin (keep in sync — see CLAUDE.md):
    - validator locations under ``${CLAUDE_PLUGIN_ROOT}/skills/*/scripts/``,
    - their argv contract (``<spec>`` / ``<plan> <spec>``),
    - their exit-code semantics (0 = no ERROR, 1 = ERROR present),
    - the plan template's ``| **Source spec** | ... |`` header field,
    - the ``<!-- claude-planner:config specs-dir=... plans-dir=... -->`` line
      shared with ``bootstrap.py`` and ``templates/claude-md-section.md``: its
      format and the ``specs``/``plans`` fallback must be mirrored in all
      three if changed.

Design invariants:
    - Fail-open: any internal error exits 0 with no output. A bug here must
      never block an edit in any repository where the plugin is installed.
    - Non-blocking: PostToolUse cannot undo the write; findings are passed to
      Claude via ``hookSpecificOutput.additionalContext``, never a block
      decision.
    - cwd-correct: validators resolve evidence ``path:line`` references and run
      ``git diff`` against the target repo, so subprocesses inherit the hook's
      ``cwd`` field.

Invocation note: ``hooks.json`` launches this script itself via
``uv run --no-project python ...`` rather than a bare ``python`` — this avoids
Windows redirecting a store-stub ``python`` to nowhere, and ``--no-project``
is load-bearing because the hook's cwd is the *target* repository, not this
plugin: a plain ``uv run`` would try to sync that project's own environment.
``run_validator`` below still launches the bundled validators via
``sys.executable``, which is already the correct interpreter once this
script itself was started through ``uv run`` — no change needed there.

Reads the hook JSON payload on stdin; writes an optional hook JSON result on
stdout. Always exits 0.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

SPEC_NAME_RE = re.compile(r"^\d{4}-.*\.md$")
SOURCE_SPEC_RE = re.compile(
    r"\|\s*\*\*Source spec\*\*\s*\|\s*([^|]+?)\s*\|", re.IGNORECASE
)
PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}")
CONFIG_LINE_RE = re.compile(
    r"<!--\s*claude-planner:config\s+specs-dir=(\S+)\s+plans-dir=(\S+)\s*-->"
)

SPEC_VALIDATOR = ("skills", "write-spec", "scripts", "validate_spec.py")
PLAN_VALIDATOR = ("skills", "write-plan", "scripts", "validate_plan.py")

DEFAULT_SPECS_DIR = "specs"
DEFAULT_PLANS_DIR = "plans"


def emit_context(message: str) -> None:
    """Print a PostToolUse additionalContext payload for Claude to read."""
    payload = {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": message,
        }
    }
    print(json.dumps(payload))


def resolve_artifact_dirs(cwd: Path) -> tuple[str, str]:
    """Resolve the target repo's configured specs/plans directories.

    Reads ``<cwd>/CLAUDE.md`` for a ``claude-planner:config`` line written by
    ``bootstrap.py``; falls back to the defaults (``specs``/``plans``) on any
    absence or parse problem — fail-soft, same spirit as the hook's overall
    fail-open design.
    """
    claude_md = cwd / "CLAUDE.md"
    if not claude_md.is_file():
        return DEFAULT_SPECS_DIR, DEFAULT_PLANS_DIR
    try:
        content = claude_md.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return DEFAULT_SPECS_DIR, DEFAULT_PLANS_DIR
    match = CONFIG_LINE_RE.search(content)
    if not match:
        return DEFAULT_SPECS_DIR, DEFAULT_PLANS_DIR
    return match.group(1), match.group(2)


def classify(rel: Path, specs_dir: str, plans_dir: str) -> str | None:
    """Classify a repo-relative path as 'spec', 'plan', or None.

    Args:
        rel: The written file, relative to the target repository root.
        specs_dir: Repo-relative specs directory (e.g. ``specs`` or
            ``docs/specs``), resolved via `resolve_artifact_dirs`.
        plans_dir: Repo-relative plans directory, resolved the same way.

    Returns:
        'spec' for a file directly inside `specs_dir` named ``NNNN-*.md``
        (the dir's own ``discussions`` subtree sits one level deeper, so
        "directly inside" naturally excludes it), 'plan' for a file directly
        inside `plans_dir` ending in ``-plan.md``, otherwise None.
    """
    parent = PurePosixPath(rel.as_posix()).parent.as_posix()
    if parent == specs_dir.rstrip("/") and SPEC_NAME_RE.match(rel.name):
        return "spec"
    if parent == plans_dir.rstrip("/") and rel.name.endswith("-plan.md"):
        return "plan"
    return None


def run_validator(args: list[str], cwd: Path) -> tuple[int, str]:
    """Run a bundled validator, returning its exit code and combined output."""
    result = subprocess.run(
        [sys.executable, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=25,
    )
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def resolve_source_spec(plan_path: Path, cwd: Path) -> Path | None:
    """Read a plan's 'Source spec' header field and resolve it against cwd.

    Returns the resolved spec path, or None if the field is absent, an
    unfilled placeholder, or points at a file that does not exist.
    """
    match = SOURCE_SPEC_RE.search(
        plan_path.read_text(encoding="utf-8", errors="ignore")
    )
    if not match:
        return None
    raw = match.group(1).strip().strip("`")
    if not raw or PLACEHOLDER_RE.search(raw):
        return None
    spec_path = Path(raw)
    if not spec_path.is_absolute():
        spec_path = cwd / spec_path
    return spec_path if spec_path.is_file() else None


def main() -> int:
    """Dispatch validation for a written artifact. Always returns 0."""
    payload = json.loads(sys.stdin.read())
    file_path = payload.get("tool_input", {}).get("file_path")
    cwd_raw = payload.get("cwd")
    if not file_path or not cwd_raw:
        return 0

    cwd = Path(cwd_raw).resolve()
    written = Path(file_path)
    if not written.is_absolute():
        written = cwd / written
    written = written.resolve()

    try:
        rel = written.relative_to(cwd)
    except ValueError:
        return 0  # edit outside the target repo — not our artifact

    specs_dir, plans_dir = resolve_artifact_dirs(cwd)
    kind = classify(rel, specs_dir, plans_dir)
    if kind is None:
        return 0

    plugin_root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if not plugin_root:
        return 0
    root = Path(plugin_root)

    if kind == "spec":
        validator = root.joinpath(*SPEC_VALIDATOR)
        if not validator.is_file():
            return 0
        code, report = run_validator([str(validator), str(rel)], cwd)
    else:  # plan
        spec_path = resolve_source_spec(written, cwd)
        if spec_path is None:
            emit_context(
                f"claude-planner: could not validate the plan '{rel}' — its "
                "'Source spec' header field is missing, an unfilled placeholder, "
                "or points at a spec that does not exist. Fix the Source spec "
                "reference so the plan can be validated against it."
            )
            return 0
        validator = root.joinpath(*PLAN_VALIDATOR)
        if not validator.is_file():
            return 0
        spec_arg = (
            spec_path.relative_to(cwd) if spec_path.is_relative_to(cwd) else spec_path
        )
        code, report = run_validator([str(validator), str(rel), str(spec_arg)], cwd)

    if code != 0:
        emit_context(
            f"claude-planner: validation of '{rel}' found ERROR-level "
            f"contract violations. Fix them before presenting the artifact.\n\n"
            f"{report.strip()}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        # Fail-open: a dispatcher bug must never block an edit anywhere.
        raise SystemExit(0)
