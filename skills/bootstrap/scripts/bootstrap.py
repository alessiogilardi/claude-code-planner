#!/usr/bin/env python3
"""Write or refresh the claude-planner pipeline section in a target CLAUDE.md.

Deterministic, not LLM-driven: the skill invokes this script rather than
hand-editing the file, so the outcome does not depend on the model copying
the template faithfully.

Guarantees:
  * The block written is always the template's content, with only the
    ``{{specs_dir}}``/``{{plans_dir}}`` tokens substituted via plain
    ``str.replace`` — determinism is unchanged, just parameterized.
  * Content outside the marked block is never touched.
  * A file that doesn't exist yet is created containing only the block.
  * A re-run replaces the block in place (between its markers) and leaves
    the rest of the file untouched.
  * If only one of the two markers is present, the file was hand-edited
    inside the managed region: the script refuses to guess and exits
    non-zero instead of overwriting something it can't account for.
  * The written block always carries a machine-readable config line right
    after the start marker (``<!-- claude-planner:config specs-dir=...
    plans-dir=... -->``), even when both values are the defaults.
  * Re-running without ``--specs-dir``/``--plans-dir`` on an already-managed
    file preserves the paths found in that file's existing config line — a
    refresh never silently resets a customized project back to defaults.
    An explicitly passed flag always wins over a preserved value.

Helper functions are intentionally self-contained: skills in this plugin
share nothing but the artifact contracts.

Usage:
    python bootstrap.py [target_claude_md] [--specs-dir <path>] [--plans-dir <path>]

`target_claude_md` defaults to `CLAUDE.md` in the current working directory
(the target repository root). `--specs-dir`/`--plans-dir` default to
`specs`/`plans`, or to whatever was previously configured for this file, if
not explicitly passed. Exit code is 0 on success, 1 on error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path, PurePosixPath

START_PREFIX = "<!-- claude-planner:bootstrap:start"
END_MARKER = "<!-- claude-planner:bootstrap:end -->"
TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent / "templates" / "claude-md-section.md"
)

CONFIG_LINE_RE = re.compile(
    r"<!--\s*claude-planner:config\s+specs-dir=(\S+)\s+plans-dir=(\S+)\s*-->"
)


def find_marker_line(lines: list[str], predicate) -> int | None:
    """Return the index of the first line matching `predicate`, or None."""
    for i, line in enumerate(lines):
        if predicate(line):
            return i
    return None


def validate_dir_arg(raw: str) -> str:
    """Validate and normalize a --specs-dir/--plans-dir value.

    Args:
        raw: The raw flag value as passed on the command line.

    Returns:
        The normalized, forward-slashed, relative directory path.

    Raises:
        ValueError: if the path is empty, absolute (including a Windows
            drive-qualified path), or contains a '..' segment.
    """
    candidate = raw.strip().replace("\\", "/")
    if candidate.startswith("/") or re.match(r"^[A-Za-z]:", candidate):
        raise ValueError(f"directory path must be relative: {raw}")
    normalized = candidate.strip("/")
    if not normalized:
        raise ValueError("directory path must not be empty")
    if ".." in PurePosixPath(normalized).parts:
        raise ValueError(f"directory path must not contain '..': {raw}")
    return normalized


def parse_existing_config(block_text: str) -> tuple[str, str] | None:
    """Return (specs_dir, plans_dir) from a managed block's config line.

    Returns None if the block has no recognizable config line — e.g. a
    managed block written before this feature existed.
    """
    match = CONFIG_LINE_RE.search(block_text)
    return (match.group(1), match.group(2)) if match else None


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse CLI arguments. `--specs-dir`/`--plans-dir` default to None so
    'not explicitly passed' can be distinguished from 'explicitly set to the
    default value'."""
    parser = argparse.ArgumentParser(
        description="Write or refresh the claude-planner CLAUDE.md section."
    )
    parser.add_argument(
        "target",
        nargs="?",
        type=Path,
        default=Path("CLAUDE.md"),
        help="Target CLAUDE.md path (default: CLAUDE.md in the current directory)",
    )
    parser.add_argument(
        "--specs-dir",
        default=None,
        help="Specs directory (default: specs, or the previously configured value)",
    )
    parser.add_argument(
        "--plans-dir",
        default=None,
        help="Plans directory (default: plans, or the previously configured value)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns 0 on success, 1 on error."""
    args = parse_args(argv if argv is not None else sys.argv[1:])
    target: Path = args.target

    try:
        specs_explicit = (
            validate_dir_arg(args.specs_dir) if args.specs_dir is not None else None
        )
        plans_explicit = (
            validate_dir_arg(args.plans_dir) if args.plans_dir is not None else None
        )
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if not TEMPLATE_PATH.is_file():
        print(f"[ERROR] template not found: {TEMPLATE_PATH}", file=sys.stderr)
        return 1
    template_text = TEMPLATE_PATH.read_text(encoding="utf-8").rstrip("\n") + "\n"

    def render(specs_dir: str, plans_dir: str) -> str:
        return template_text.replace("{{specs_dir}}", specs_dir).replace(
            "{{plans_dir}}", plans_dir
        )

    if not target.exists():
        specs_dir = specs_explicit or "specs"
        plans_dir = plans_explicit or "plans"
        target.write_text(render(specs_dir, plans_dir), encoding="utf-8")
        print(f"[CREATE] {target}")
        return 0

    content = target.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)

    start_idx = find_marker_line(lines, lambda line: line.startswith(START_PREFIX))
    end_idx = find_marker_line(lines, lambda line: line.strip() == END_MARKER)

    existing_config: tuple[str, str] | None = None
    if start_idx is not None and end_idx is not None and start_idx <= end_idx:
        existing_config = parse_existing_config("".join(lines[start_idx : end_idx + 1]))

    specs_dir = (
        specs_explicit or (existing_config[0] if existing_config else None) or "specs"
    )
    plans_dir = (
        plans_explicit or (existing_config[1] if existing_config else None) or "plans"
    )
    block = render(specs_dir, plans_dir)

    if start_idx is None and end_idx is None:
        separator = (
            ""
            if content == "" or content.endswith("\n\n")
            else ("\n" if content.endswith("\n") else "\n\n")
        )
        new_content = content + separator + block
        target.write_text(new_content, encoding="utf-8")
        print(f"[APPEND] {target} (claude-planner block added)")
        return 0

    if start_idx is None or end_idx is None:
        found, missing = ("start", "end") if end_idx is None else ("end", "start")
        found_idx = start_idx if start_idx is not None else end_idx
        assert (
            found_idx is not None
        )  # exactly one marker present (both-None returned above)
        line_no = found_idx + 1
        print(
            f"[ERROR] {target} has the '{found}' marker (line {line_no}) but "
            f"not the '{missing}' marker. The managed block looks hand-edited "
            "— fix or remove the stray marker and re-run rather than risk "
            "overwriting content.",
            file=sys.stderr,
        )
        return 1

    if start_idx > end_idx:
        print(
            f"[ERROR] {target}: end marker (line {end_idx + 1}) appears before "
            f"start marker (line {start_idx + 1}) — refusing to guess intent.",
            file=sys.stderr,
        )
        return 1

    new_lines = lines[:start_idx] + [block] + lines[end_idx + 1 :]
    target.write_text("".join(new_lines), encoding="utf-8")
    print(f"[REPLACE] {target} (claude-planner block updated)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
