#!/usr/bin/env python3
"""Write or refresh the feature-planner pipeline section in a target CLAUDE.md.

Deterministic, not LLM-driven: the skill invokes this script rather than
hand-editing the file, so the outcome does not depend on the model copying
the template faithfully.

Guarantees:
  * The block written is always the template's content, verbatim.
  * Content outside the marked block is never touched.
  * A file that doesn't exist yet is created containing only the block.
  * A re-run replaces the block in place (between its markers) and leaves
    the rest of the file untouched.
  * If only one of the two markers is present, the file was hand-edited
    inside the managed region: the script refuses to guess and exits
    non-zero instead of overwriting something it can't account for.

Helper functions are intentionally self-contained: skills in this plugin
share nothing but the artifact contracts.

Usage:
    python bootstrap.py [target_claude_md]

`target_claude_md` defaults to `CLAUDE.md` in the current working directory
(the target repository root). Exit code is 0 on success, 1 on error.
"""

from __future__ import annotations

import sys
from pathlib import Path

START_PREFIX = "<!-- feature-planner:bootstrap:start"
END_MARKER = "<!-- feature-planner:bootstrap:end -->"
TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent / "templates" / "claude-md-section.md"
)


def find_marker_line(lines: list[str], predicate) -> int | None:
    for i, line in enumerate(lines):
        if predicate(line):
            return i
    return None


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("CLAUDE.md")

    if not TEMPLATE_PATH.is_file():
        print(f"[ERROR] template not found: {TEMPLATE_PATH}", file=sys.stderr)
        return 1
    block = TEMPLATE_PATH.read_text(encoding="utf-8").rstrip("\n") + "\n"

    if not target.exists():
        target.write_text(block, encoding="utf-8")
        print(f"[CREATE] {target}")
        return 0

    content = target.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)

    start_idx = find_marker_line(lines, lambda l: l.startswith(START_PREFIX))
    end_idx = find_marker_line(lines, lambda l: l.strip() == END_MARKER)

    if start_idx is None and end_idx is None:
        separator = (
            ""
            if content == "" or content.endswith("\n\n")
            else ("\n" if content.endswith("\n") else "\n\n")
        )
        new_content = content + separator + block
        target.write_text(new_content, encoding="utf-8")
        print(f"[APPEND] {target} (feature-planner block added)")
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
    print(f"[REPLACE] {target} (feature-planner block updated)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
