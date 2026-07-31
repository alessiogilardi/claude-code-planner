#!/usr/bin/env python3
"""Validate a generated implementation plan against its source spec.

This validator is intentionally template-driven and tolerant of heading-level
variance (the plan and spec templates use ``##``/``###`` inconsistently
across sections) and of section-name casing. It never modifies either file.

Usage:
    python validate_plan.py <plan.md> <spec.md>

Exit code is 0 when no ERROR-level issue was found, 1 otherwise. WARNING and
INFO issues never affect the exit code; they are reported for the caller to
judge.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}", re.DOTALL)
FR_AD_REF_RE = re.compile(r"\b(FR|AD)-(\d+)\b", re.IGNORECASE)


@dataclass
class Issue:
    """A single validation finding.

    Attributes:
        level: One of "ERROR", "WARNING", "INFO".
        message: Human-readable description of the finding.
    """

    level: str
    message: str


@dataclass
class Task:
    """A parsed task block from the plan's Tasks section."""

    task_id: str
    title: str
    implements: list[str] = field(default_factory=list)
    task_type: str | None = None
    files: list[str] = field(default_factory=list)
    file_actions: dict[str, str] = field(default_factory=dict)
    has_change_description: bool = False
    has_test_spec: bool = False


@dataclass
class TraceRow:
    """A single row of the plan's Traceability table."""

    fr_id: str
    tasks: list[str]
    status: str


def strip_comments(text: str) -> str:
    """Remove HTML comments (template guidance) from markdown text."""
    return COMMENT_RE.sub("", text)


def is_placeholder_only(text: str) -> bool:
    """Return True if text is empty, or has no alphanumeric content once
    every ``{{...}}`` token is removed (surrounding markdown punctuation
    such as backticks left over from a stripped placeholder does not count
    as real content).
    """
    stripped = text.strip()
    if not stripped:
        return True
    remainder = PLACEHOLDER_RE.sub("", stripped)
    return re.search(r"[A-Za-z0-9]", remainder) is None


def find_section(text: str, name: str) -> str | None:
    """Return the body of a heading-delimited section, or None if absent.

    Tolerant of heading level (``#`` to ``######``) and case. The section
    ends at the next heading whose level is less than or equal to the found
    heading's level, or at end of document.
    """
    heading_re = re.compile(
        rf"^(#{{1,6}})\s*{re.escape(name)}\s*$", re.IGNORECASE | re.MULTILINE
    )
    match = heading_re.search(text)
    if not match:
        return None
    level = len(match.group(1))
    start = match.end()
    next_heading_re = re.compile(rf"^#{{1,{level}}}\s+", re.MULTILINE)
    next_match = next_heading_re.search(text, start)
    end = next_match.start() if next_match else len(text)
    return text[start:end].strip()


def extract_table_field(text: str, field_name: str) -> str | None:
    """Extract a value from a two-column markdown table row like `| **Name** | value |`."""
    pattern = re.compile(
        rf"\|\s*\*\*{re.escape(field_name)}\*\*\s*\|\s*([^|]+?)\s*\|", re.IGNORECASE
    )
    match = pattern.search(text)
    return match.group(1).strip() if match else None


def extract_ids(text: str, prefix: str) -> set[str]:
    """Collect all `<prefix>-N` ids declared as headings (e.g. FR-1, AD-2)."""
    pattern = re.compile(rf"^#{{1,6}}\s*{prefix}-(\d+)\b", re.IGNORECASE | re.MULTILINE)
    return {f"{prefix}-{num}" for num in pattern.findall(text)}


def extract_bullet_field(block: str, label: str) -> str | None:
    """Extract the single-line value of a `- **Label:** value` bullet."""
    pattern = re.compile(
        rf"^-\s*\*\*{re.escape(label)}:?\*\*\s*(.+)$", re.IGNORECASE | re.MULTILINE
    )
    match = pattern.search(block)
    return match.group(1).strip() if match else None


def extract_bare_field(block: str, label: str) -> str:
    """Extract the multi-line body of a standalone `**Label:**` marker.

    Bounded by the next standalone (non-bulleted) `**...**` marker line, or
    end of block. Bulleted sub-fields (e.g. `- **Test:** ...`) are not
    treated as boundaries, so they remain part of the captured body.
    """
    pattern = re.compile(
        rf"^\*\*{re.escape(label)}:?\*\*\s*\n?(.*?)(?=^\*\*[A-Za-z]|\Z)",
        re.IGNORECASE | re.DOTALL | re.MULTILINE,
    )
    match = pattern.search(block)
    return match.group(1).strip() if match else ""


def parse_implements(block: str) -> list[str]:
    """Parse the `Implements` bullet into a normalized list of FR-x/AD-x ids."""
    raw = extract_bullet_field(block, "Implements") or ""
    return [f"{kind.upper()}-{num}" for kind, num in FR_AD_REF_RE.findall(raw)]


def parse_task_type(block: str) -> str | None:
    """Parse the `Type` bullet into one of feature/refactor/infra, if present."""
    raw = (extract_bullet_field(block, "Type") or "").lower()
    for candidate in ("feature", "refactor", "infra"):
        if candidate in raw:
            return candidate
    return None


def parse_files(block: str) -> list[str]:
    """Parse the indented backtick-quoted paths under the `Files` bullet."""
    match = re.search(
        r"^-\s*\*\*Files:?\*\*\s*\n((?:^[ \t]*-.*\n?)*)",
        block,
        re.IGNORECASE | re.MULTILINE,
    )
    if not match:
        return []
    return re.findall(r"`([^`]+)`", match.group(1))


def parse_file_actions(block: str) -> dict[str, str]:
    """Map each Files-bullet path to its declared `create`/`modify` action.

    Per the template each path is followed by ``— create`` or ``— modify``;
    a path with no recognizable action is simply absent from the mapping.
    """
    match = re.search(
        r"^-\s*\*\*Files:?\*\*\s*\n((?:^[ \t]*-.*\n?)*)",
        block,
        re.IGNORECASE | re.MULTILINE,
    )
    if not match:
        return {}
    actions: dict[str, str] = {}
    for line in match.group(1).splitlines():
        line_match = re.search(r"`([^`]+)`.*?\b(create|modify)\b", line, re.IGNORECASE)
        if line_match:
            actions[line_match.group(1)] = line_match.group(2).lower()
    return actions


def has_meaningful_test_spec(block: str) -> bool:
    """Detect a filled-in failing-test spec / characterization test / verification command.

    Matches the `- **Test:** ...` sub-bullet from a Failing test spec block,
    or the alternate markers used by refactor/infra tasks per the template —
    either with the value inline on the same line, or (for a long shell
    command) in a fenced code block on the line(s) immediately following the
    marker.
    """
    label_re = re.compile(
        r"\*\*\s*(?:Test|Verification command|Characterization tests?)\s*:?\*\*[ \t]*(.*)",
        re.IGNORECASE,
    )
    lines = block.splitlines()
    for i, line in enumerate(lines):
        match = label_re.search(line)
        if not match:
            continue
        inline_value = match.group(1).strip()
        if inline_value:
            if not is_placeholder_only(inline_value):
                return True
            continue  # placeholder-only inline value; no fenced block to fall back to
        rest = lines[i + 1 :]
        j = 0
        while j < len(rest) and not rest[j].strip():
            j += 1
        if j < len(rest) and rest[j].strip().startswith("```"):
            fence_body = []
            for fenced_line in rest[j + 1 :]:
                if fenced_line.strip().startswith("```"):
                    break
                fence_body.append(fenced_line)
            if not is_placeholder_only("\n".join(fence_body)):
                return True
    return False


def parse_task_block(task_id: str, title: str, block: str) -> Task:
    """Build a Task from the raw text between one T-n heading and the next."""
    change_description = extract_bare_field(block, "Change description")
    return Task(
        task_id=task_id,
        title=title,
        implements=parse_implements(block),
        task_type=parse_task_type(block),
        files=parse_files(block),
        file_actions=parse_file_actions(block),
        has_change_description=not is_placeholder_only(change_description),
        has_test_spec=has_meaningful_test_spec(block),
    )


def parse_tasks(tasks_text: str) -> list[Task]:
    """Split the Tasks section body into individual Task records."""
    heading_re = re.compile(r"^#{1,6}\s*(T-\d+)\s*:?\s*(.*)$", re.MULTILINE)
    matches = list(heading_re.finditer(tasks_text))
    tasks: list[Task] = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(tasks_text)
        block = tasks_text[start:end]
        tasks.append(parse_task_block(match.group(1), match.group(2).strip(), block))
    return tasks


def parse_checklist(text: str) -> list[str]:
    """Parse `- [ ]` / `- [x]` checklist items into their label text, skipping placeholders."""
    items = []
    for line in text.splitlines():
        match = re.match(r"\s*-\s*\[[ xX]?\]\s*(.+)", line)
        if match and not is_placeholder_only(match.group(1)):
            items.append(match.group(1).strip())
    return items


def parse_traceability(text: str) -> list[TraceRow]:
    """Parse the FR | Tasks | Status markdown table, skipping header/separator rows.

    The first cell may group several ids that share the same tasks/status
    (e.g. ``AD-3 / AD-5``) — each id becomes its own row rather than being
    compared to the cell's raw text. A cell with no recognizable id (the
    header row, or a ``---`` separator row) is skipped.
    """
    rows: list[TraceRow] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        fr_cell, tasks_cell, status = cells[0], cells[1], cells[2]
        ids_in_cell = FR_AD_REF_RE.findall(fr_cell)
        if not ids_in_cell:
            continue  # header or separator row
        tasks = re.findall(r"T-\d+", tasks_cell)
        for kind, num in ids_in_cell:
            rows.append(
                TraceRow(fr_id=f"{kind.upper()}-{num}", tasks=tasks, status=status)
            )
    return rows


def parse_blocking_questions(open_questions_text: str) -> list[str]:
    """Extract unresolved, blocking open questions from a spec's Open Questions section."""
    pattern = re.compile(
        r"^\s*-\s*\[([ xX]?)\]\s*\*\*\s*(blocking|non-blocking)\s*\*\*\s*(?:[—–\-:]\s*)?(.*)",
        re.IGNORECASE,
    )
    results = []
    for line in open_questions_text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        checkbox, kind, rest = match.groups()
        if checkbox.strip().lower() == "x" or kind.lower() != "blocking":
            continue
        if not is_placeholder_only(rest):
            results.append(rest.strip())
    return results


def check_task_fields(tasks: list[Task]) -> list[Issue]:
    """ERROR on any task missing implements, files, change description, or test spec."""
    issues = []
    for task in tasks:
        if not task.implements:
            issues.append(
                Issue("ERROR", f"{task.task_id}: missing 'Implements' reference")
            )
        if not task.files:
            issues.append(Issue("ERROR", f"{task.task_id}: missing files-touched list"))
        if not task.has_change_description:
            issues.append(
                Issue(
                    "ERROR",
                    f"{task.task_id}: missing or placeholder change description",
                )
            )
        if not task.has_test_spec:
            issues.append(
                Issue(
                    "ERROR",
                    f"{task.task_id}: missing failing-test spec / characterization test / verification command",
                )
            )
    return issues


def check_fr_ad_references(
    tasks: list[Task], fr_ids: set[str], ad_ids: set[str]
) -> list[Issue]:
    """ERROR when a task implements an FR/AD id absent from the spec, or none at all."""
    issues = []
    for task in tasks:
        if not task.implements:
            continue
        valid_found = False
        for ref in task.implements:
            known_ids = fr_ids if ref.startswith("FR-") else ad_ids
            if ref in known_ids:
                valid_found = True
            else:
                issues.append(
                    Issue(
                        "ERROR",
                        f"{task.task_id}: implements '{ref}', which does not exist in the spec",
                    )
                )
        if not valid_found:
            issues.append(
                Issue(
                    "ERROR",
                    f"{task.task_id}: does not map to any existing FR/AD in the spec",
                )
            )
    return issues


def check_traceability(trace_rows: list[TraceRow], tasks: list[Task]) -> list[Issue]:
    """Bidirectional traceability between the plan's table and its actual tasks."""
    issues = []
    task_by_id = {task.task_id: task for task in tasks}
    frs_covered_by_tasks = {
        ref for task in tasks for ref in task.implements if ref.startswith("FR-")
    }
    frs_in_table = set()

    for row in trace_rows:
        frs_in_table.add(row.fr_id)
        status_normalized = row.status.strip().lower()
        if status_normalized.startswith("unplanned"):
            issues.append(
                Issue("INFO", f"{row.fr_id} is unplanned: {row.status.strip()}")
            )
            continue
        if status_normalized.startswith("already satisfied"):
            issues.append(
                Issue("INFO", f"{row.fr_id} is already satisfied: {row.status.strip()}")
            )
            continue
        if not row.tasks:
            issues.append(
                Issue(
                    "ERROR",
                    f"{row.fr_id}: marked planned but lists no tasks in the traceability table",
                )
            )
            continue
        for task_id in row.tasks:
            if task_id not in task_by_id:
                issues.append(
                    Issue(
                        "ERROR",
                        f"traceability table references {task_id} for {row.fr_id}, but no such task exists",
                    )
                )
        if not any(
            row.fr_id in task_by_id[t].implements for t in row.tasks if t in task_by_id
        ):
            issues.append(
                Issue(
                    "ERROR",
                    f"{row.fr_id}: none of its listed tasks ({', '.join(row.tasks)}) declare 'Implements: {row.fr_id}'",
                )
            )

    for fr_id in frs_covered_by_tasks:
        if fr_id not in frs_in_table:
            issues.append(
                Issue(
                    "ERROR",
                    f"{fr_id} is implemented by a task but missing from the Traceability table",
                )
            )

    return issues


def check_spec_fr_coverage(
    fr_ids: set[str], tasks: list[Task], trace_rows: list[TraceRow]
) -> list[Issue]:
    """ERROR when an active spec FR appears in neither a task nor the table.

    ``fr_ids`` (from ``extract_ids``) already excludes struck-through FRs,
    since the heading regex requires ``FR-`` immediately after the leading
    ``#``s, which a ``~~`` strike-through marker breaks. An FR that is
    neither referenced by any task's ``Implements`` nor present as a row in
    the Traceability table has silently fallen out of the plan.
    """
    implemented = {ref for task in tasks for ref in task.implements}
    traced = {row.fr_id for row in trace_rows}
    covered = implemented | traced
    missing = sorted(fr_ids - covered, key=lambda fr: int(fr.split("-")[1]))
    return [
        Issue(
            "ERROR",
            f"{fr_id} exists in the spec but appears nowhere in the plan (task or traceability row)",
        )
        for fr_id in missing
    ]


def check_design_decisions(section: str | None) -> list[Issue]:
    """Validate the plan's Design Decisions section.

    The section must exist (it is part of the template contract) and either
    contain PD-n entries — each anchored by a filled-in 'Constrained by'
    field — or explicitly state that no plan-level decision was needed
    (e.g. "None.").
    """
    if section is None:
        return [Issue("ERROR", "plan is missing the 'Design Decisions' section")]
    heading_re = re.compile(r"^#{1,6}\s*(PD-\d+)\b.*$", re.MULTILINE)
    matches = list(heading_re.finditer(section))
    if not matches:
        if is_placeholder_only(section):
            return [
                Issue(
                    "ERROR",
                    "'Design Decisions' is unfilled — record the plan-level decisions as PD-n entries or state 'None.'",
                )
            ]
        return []
    issues: list[Issue] = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(section)
        block = section[match.end() : end]
        constrained_by = extract_bullet_field(block, "Constrained by")
        if constrained_by is None or is_placeholder_only(constrained_by):
            issues.append(
                Issue(
                    "ERROR",
                    f"{match.group(1)}: missing 'Constrained by' anchor (FR/AD id or repo convention with path:line)",
                )
            )
    return issues


def check_file_paths(tasks: list[Task]) -> list[Issue]:
    """WARN on files-touched paths that do not exist on disk (relative to cwd).

    A path declared `create` is expected to be absent — the task is the one
    that will bring it into existence — so it is exempt from this warning.
    """
    issues = []
    for task in tasks:
        for path_str in task.files:
            if "{{" in path_str or not path_str.strip():
                continue
            if task.file_actions.get(path_str) == "create":
                continue
            if not Path(path_str).exists():
                issues.append(
                    Issue(
                        "WARNING", f"{task.task_id}: file not found on disk: {path_str}"
                    )
                )
    return issues


def check_placeholders_left(plan_text: str) -> list[Issue]:
    """WARN on any unfilled `{{...}}` placeholder remaining in the plan."""
    issues = []
    for match in PLACEHOLDER_RE.findall(plan_text):
        snippet = match if len(match) <= 60 else match[:57] + "..."
        issues.append(Issue("WARNING", f"unfilled placeholder left in plan: {snippet}"))
    return issues


def check_spec_status(spec_text: str) -> list[Issue]:
    """WARN when the spec's status is neither 'ready' nor 'in-progress'."""
    status = extract_table_field(spec_text, "Status")
    if status is None:
        return [
            Issue("WARNING", "could not determine spec status from its header table")
        ]
    if status.strip().lower() not in ("ready", "in-progress"):
        return [
            Issue(
                "WARNING",
                f"spec status is '{status.strip()}', expected 'ready' or 'in-progress'",
            )
        ]
    return []


def check_spec_blocking_questions(spec_text: str) -> list[Issue]:
    """WARN for each unresolved blocking open question found in the spec."""
    section = find_section(spec_text, "Open Questions")
    if not section:
        return []
    return [
        Issue("WARNING", f"blocking open question in spec: {q}")
        for q in parse_blocking_questions(section)
    ]


def parse_extraction_date(plan_text: str) -> date | None:
    """Extract the date from the 'Spec status/date at extraction' header field.

    The field's value looks like "ready, YYYY-MM-DD"; tolerate wording
    variations by searching for the first ``YYYY-MM-DD`` substring rather
    than anchoring to a fixed format. Returns None if the field is absent or
    contains no parseable date.
    """
    raw = extract_table_field(plan_text, "Spec status/date at extraction")
    if raw is None:
        return None
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if not match:
        return None
    try:
        return date(*(int(g) for g in match.groups()))
    except ValueError:
        return None


def spec_last_commit_date(spec_path: Path) -> date | None:
    """Return the spec's last commit date via git, or None on any failure.

    Fail-soft: a missing repo, an untracked file, git being unavailable, or a
    timeout all degrade to None rather than raising.
    """
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", str(spec_path)],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    try:
        return date.fromisoformat(result.stdout.strip())
    except ValueError:
        return None


def spec_has_uncommitted_changes(spec_path: Path) -> bool:
    """True if `git status --porcelain` reports changes to the spec file.

    Fail-soft: returns False on any git problem, never raises.
    """
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--", str(spec_path)],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def check_plan_staleness(plan_text: str, spec_path: Path) -> list[Issue]:
    """WARN when the plan's extraction date predates the spec's last commit.

    Also WARNs when the spec has uncommitted changes. Fail-soft, mirroring
    validate_spec.py's check_anchor_staleness in spirit: any git failure,
    missing field, or unparseable date degrades to a single WARNING, never a
    crash or an ERROR — staleness detection is advisory.
    """
    extraction_date = parse_extraction_date(plan_text)
    if extraction_date is None:
        return [
            Issue(
                "WARNING",
                "could not parse the 'Spec status/date at extraction' date — cannot check plan staleness",
            )
        ]

    issues: list[Issue] = []
    commit_date = spec_last_commit_date(spec_path)
    if commit_date is None:
        issues.append(
            Issue(
                "WARNING",
                f"could not determine the spec's last commit date via git for {spec_path} — cannot check plan staleness",
            )
        )
    elif commit_date > extraction_date:
        issues.append(
            Issue(
                "WARNING",
                f"plan may be stale: spec last committed {commit_date.isoformat()}, after extraction date {extraction_date.isoformat()} — consider re-extracting",
            )
        )

    if spec_has_uncommitted_changes(spec_path):
        issues.append(
            Issue(
                "WARNING",
                f"spec has uncommitted changes ({spec_path}) — plan may be extracted from a stale version",
            )
        )

    return issues


def validate(plan_text: str, spec_text: str, spec_path: Path) -> list[Issue]:
    """Run all validation checks and return the combined list of issues.

    Args:
        plan_text: Raw content of the plan markdown file.
        spec_text: Raw content of the spec markdown file.
        spec_path: Path to the spec file, used for the git-based staleness
            checks (last commit date, uncommitted changes).
    """
    plan_text = strip_comments(plan_text)
    spec_text = strip_comments(spec_text)
    issues: list[Issue] = []

    tasks_section = find_section(plan_text, "Tasks")
    dod_section = find_section(plan_text, "Definition of Done")
    trace_section = find_section(plan_text, "Traceability")
    design_section = find_section(plan_text, "Design Decisions")

    if tasks_section is None:
        issues.append(Issue("ERROR", "plan is missing the 'Tasks' section"))
    if dod_section is None:
        issues.append(
            Issue("ERROR", "plan is missing the 'Definition of Done' section")
        )
    if trace_section is None:
        issues.append(Issue("ERROR", "plan is missing the 'Traceability' section"))

    fr_ids = extract_ids(spec_text, "FR")
    ad_ids = extract_ids(spec_text, "AD")

    tasks = parse_tasks(tasks_section) if tasks_section else []
    if tasks_section is not None and not tasks:
        issues.append(
            Issue(
                "ERROR", "'Tasks' section exists but no tasks (T-n headings) were found"
            )
        )

    issues += check_task_fields(tasks)
    issues += check_fr_ad_references(tasks, fr_ids, ad_ids)

    if dod_section is not None and not parse_checklist(dod_section):
        issues.append(Issue("ERROR", "Definition of Done is empty"))

    trace_rows = parse_traceability(trace_section) if trace_section else []
    if trace_section is not None:
        issues += check_traceability(trace_rows, tasks)

    issues += check_spec_fr_coverage(fr_ids, tasks, trace_rows)
    issues += check_design_decisions(design_section)
    issues += check_file_paths(tasks)
    issues += check_placeholders_left(plan_text)
    issues += check_spec_status(spec_text)
    issues += check_spec_blocking_questions(spec_text)
    issues += check_plan_staleness(plan_text, spec_path)

    return issues


def print_report(issues: list[Issue], plan_path: Path, spec_path: Path) -> None:
    """Print a human-readable report grouped by severity."""
    order = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    issues = sorted(issues, key=lambda i: order.get(i.level, 3))
    print(f"Validating plan: {plan_path}")
    print(f"Against spec:    {spec_path}\n")

    if not issues:
        print("No issues found.")
        return

    for level in ("ERROR", "WARNING", "INFO"):
        level_issues = [i for i in issues if i.level == level]
        if not level_issues:
            continue
        print(f"{level} ({len(level_issues)}):")
        for issue in level_issues:
            print(f"  - {issue.message}")
        print()

    errors = sum(1 for i in issues if i.level == "ERROR")
    warnings = sum(1 for i in issues if i.level == "WARNING")
    infos = sum(1 for i in issues if i.level == "INFO")
    print(f"Summary: {errors} error(s), {warnings} warning(s), {infos} info.")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns 0 if no ERROR-level issue was found, else 1."""
    parser = argparse.ArgumentParser(
        description="Validate a plan against its source spec."
    )
    parser.add_argument("plan", type=Path, help="Path to the plan markdown file")
    parser.add_argument("spec", type=Path, help="Path to the spec markdown file")
    args = parser.parse_args(argv)

    try:
        plan_text = args.plan.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ERROR: cannot read plan file '{args.plan}': {exc}", file=sys.stderr)
        return 1
    try:
        spec_text = args.spec.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ERROR: cannot read spec file '{args.spec}': {exc}", file=sys.stderr)
        return 1

    issues = validate(plan_text, spec_text, args.spec)
    print_report(issues, args.plan, args.spec)
    return 1 if any(issue.level == "ERROR" for issue in issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
