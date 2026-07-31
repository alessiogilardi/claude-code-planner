#!/usr/bin/env python3
"""Validate a compiled spec against its template contract.

Mechanically enforces what can be enforced of the spec-template contract:
required sections, testable Given/When/Then acceptance criteria, one
feasibility-evidence entry per architectural decision, evidence `path:line`
references that point at code which actually exists on disk, verification
stamps (`verified YYYY-MM-DD @ <short-hash>`) whose date is not in the
future and whose git anchor is diffed against HEAD to detect staleness,
status lifecycle values, and sign-off consistency with the status. It cannot judge whether the content is
faithful to the discussion log — that remains the compiling skill's burden —
but it makes fabricated evidence and silently skipped sections detectable.

Run it from the target repository root so evidence paths resolve.

Helper functions are intentionally duplicated from write-plan's
validate_plan.py: skills in this plugin are self-contained and share nothing
but the artifact contracts.

Usage:
    python validate_spec.py <spec.md>

Exit code is 0 when no ERROR-level issue was found, 1 otherwise. WARNING and
INFO issues never affect the exit code; they are reported for the caller to
judge.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}", re.DOTALL)
GWT_RE = re.compile(r"\bgiven\b.+\bwhen\b.+\bthen\b", re.IGNORECASE)
GIVEN_WHEN_RE = re.compile(r"\bgiven\b.+\bwhen\b", re.IGNORECASE)
EVIDENCE_REF_RE = re.compile(r"`([^`\s]+?):(\d+)(?:-\d+)?`")
VERIFIED_ANCHOR_RE = re.compile(
    r"verified\s+(\d{4})-(\d{2})-(\d{2})\s*@\s*([0-9a-fA-F]{6,40})\b", re.IGNORECASE
)
VERIFIED_DATE_RE = re.compile(r"verified\s+(\d{4})-(\d{2})-(\d{2})", re.IGNORECASE)

VALID_STATUSES = ("draft", "ready", "in-progress", "implemented", "superseded")
REQUIRED_SECTIONS = (
    "Problem & Motivation",
    "Functional Requirements",
    "Non-Goals",
    "Architectural Decisions",
    "Constraints",
    "Feasibility Evidence",
    "Open Questions",
    "Sign-off",
)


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
class IdBlock:
    """A parsed FR-n / AD-n block: heading id, strike-through flag, body text."""

    block_id: str
    struck: bool
    body: str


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


def extract_bullet_field(block: str, label: str) -> str | None:
    """Extract the single-line value of a `- **Label:** value` bullet."""
    pattern = re.compile(
        rf"^-\s*\*\*{re.escape(label)}:?\*\*\s*(.+)$", re.IGNORECASE | re.MULTILINE
    )
    match = pattern.search(block)
    return match.group(1).strip() if match else None


def snippet(text: str, limit: int = 60) -> str:
    """Trim a line for inclusion in an issue message."""
    stripped = text.strip()
    return stripped if len(stripped) <= limit else stripped[: limit - 3] + "..."


def parse_id_blocks(section: str, prefix: str) -> list[IdBlock]:
    """Split a section into FR-n / AD-n blocks, honoring ~~struck~~ headings."""
    heading_re = re.compile(
        rf"^#{{1,6}}\s*(~~\s*)?{prefix}-(\d+)\b.*$", re.IGNORECASE | re.MULTILINE
    )
    matches = list(heading_re.finditer(section))
    blocks: list[IdBlock] = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(section)
        blocks.append(
            IdBlock(
                block_id=f"{prefix}-{match.group(2)}",
                struck=match.group(1) is not None,
                body=section[start:end],
            )
        )
    return blocks


def check_numbering(blocks: list[IdBlock], prefix: str) -> list[Issue]:
    """ERROR on duplicate ids; WARN on gaps (ids are never renumbered, only struck)."""
    issues: list[Issue] = []
    numbers = [int(block.block_id.split("-")[1]) for block in blocks]
    seen: set[int] = set()
    for num in numbers:
        if num in seen:
            issues.append(Issue("ERROR", f"duplicate id {prefix}-{num}"))
        seen.add(num)
    missing = [n for n in range(1, max(seen, default=0) + 1) if n not in seen]
    if missing:
        gaps = ", ".join(f"{prefix}-{n}" for n in missing)
        issues.append(
            Issue(
                "WARNING",
                f"{prefix} numbering has gaps ({gaps}) — ids must never be renumbered, only struck through",
            )
        )
    return issues


def extract_logical_bullets(body: str) -> list[str]:
    """Join each markdown bullet's wrapped continuation lines into one logical
    line, so a Given/When/Then criterion wrapped across physical lines (as
    the templates and existing specs do at ~90 columns) is matched as a
    whole instead of being missed line-by-line."""
    bullets: list[str] = []
    current: list[str] | None = None
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("-"):
            if current is not None:
                bullets.append(" ".join(current))
            current = [stripped]
        elif stripped and current is not None:
            current.append(stripped)
        else:
            if current is not None:
                bullets.append(" ".join(current))
                current = None
    if current is not None:
        bullets.append(" ".join(current))
    return bullets


def check_functional_requirements(section: str) -> list[Issue]:
    """Every active FR needs at least one filled-in Given/When/Then criterion."""
    blocks = parse_id_blocks(section, "FR")
    if not blocks:
        return [Issue("ERROR", "no functional requirements (FR-n headings) found")]
    issues = check_numbering(blocks, "FR")
    for block in blocks:
        if block.struck:
            continue
        bullets = extract_logical_bullets(block.body)
        if not any(
            GWT_RE.search(line) and not PLACEHOLDER_RE.search(line) for line in bullets
        ):
            if any(
                GIVEN_WHEN_RE.search(line) and not PLACEHOLDER_RE.search(line)
                for line in bullets
            ):
                message = (
                    f"{block.block_id}: found Given/When but no Then in the same "
                    "acceptance criterion"
                )
            else:
                message = (
                    f"{block.block_id}: no filled Given/When/Then acceptance criterion"
                )
            issues.append(Issue("ERROR", message))
    return issues


def check_architectural_decisions(section: str) -> tuple[list[Issue], list[str]]:
    """Each active AD needs a filled Rationale and Rejected alternatives.

    Returns the issues plus the list of active AD ids, which the
    feasibility-evidence check consumes.
    """
    blocks = parse_id_blocks(section, "AD")
    if not blocks:
        return (
            [
                Issue(
                    "WARNING",
                    "no architectural decisions (AD-n headings) found — Feasibility Evidence has nothing to anchor",
                )
            ],
            [],
        )
    issues = check_numbering(blocks, "AD")
    active_ids: list[str] = []
    for block in blocks:
        if block.struck:
            continue
        active_ids.append(block.block_id)
        for label in ("Rationale", "Rejected alternatives"):
            value = extract_bullet_field(block.body, label)
            if value is None or is_placeholder_only(value):
                issues.append(
                    Issue(
                        "ERROR", f"{block.block_id}: missing or placeholder '{label}'"
                    )
                )
    return issues, active_ids


def check_data_model(spec_text: str) -> list[Issue]:
    """The Data Model section is optional but must never be present-and-empty."""
    section = find_section(spec_text, "Data Model")
    if section is None:
        return []
    if is_placeholder_only(section):
        return [
            Issue(
                "ERROR",
                "'Data Model' is present but unfilled — fill it or delete the section entirely",
            )
        ]
    return []


def check_anchor_staleness(anchor: str, path_str: str) -> Issue | None:
    """WARN when a file changed since its anchor commit, or the anchor is unresolvable.

    Uses ``git diff --quiet <anchor>..HEAD -- <path>``: exit 0 means the file
    is unchanged since verification, exit 1 means it changed (the evidence may
    be stale and needs a real re-verification). Any git failure — not a repo,
    unknown hash, git missing — degrades to a WARNING about the anchor, never
    an ERROR: staleness detection is procedural; the existence checks are the
    hard contract.
    """
    try:
        result = subprocess.run(
            ["git", "diff", "--quiet", f"{anchor}..HEAD", "--", path_str],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return Issue(
            "WARNING",
            f"could not run git to check evidence anchor {anchor} for {path_str}",
        )
    if result.returncode == 0:
        return None
    if result.returncode == 1:
        return Issue(
            "WARNING",
            f"evidence anchor is stale: {path_str} changed since {anchor} — re-verify",
        )
    return Issue(
        "WARNING", f"could not resolve evidence anchor {anchor} for {path_str}"
    )


def check_feasibility_evidence(section: str, ad_ids: list[str]) -> list[Issue]:
    """Every AD must be evidenced; every evidence line must point at real code.

    An evidence line needs a backtick `path:line` reference whose file exists
    on disk (relative to cwd) with the line inside the file, and a
    'verified YYYY-MM-DD @ <short-hash>' stamp whose date is not in the
    future. This is the anti-fabrication check: a reference that cannot be
    resolved is an error, not a formality. The git anchor additionally lets
    staleness be detected mechanically (see check_anchor_staleness).
    """
    issues: list[Issue] = []
    for ad_id in ad_ids:
        if not re.search(rf"\b{re.escape(ad_id)}\b", section):
            issues.append(Issue("ERROR", f"{ad_id}: no entry in Feasibility Evidence"))

    for line in section.splitlines():
        stripped = line.strip()
        if not stripped.startswith("-") or PLACEHOLDER_RE.search(stripped):
            continue  # unfilled template lines are caught by the placeholder check
        refs = EVIDENCE_REF_RE.findall(stripped)
        if not refs:
            issues.append(
                Issue(
                    "ERROR",
                    f"evidence entry has no `path:line` reference: {snippet(stripped)}",
                )
            )
        anchor_match = VERIFIED_ANCHOR_RE.search(stripped)
        if not anchor_match:
            if VERIFIED_DATE_RE.search(stripped):
                issues.append(
                    Issue(
                        "ERROR",
                        f"evidence entry has no git anchor ('verified YYYY-MM-DD @ <short-hash>'): {snippet(stripped)}",
                    )
                )
            else:
                issues.append(
                    Issue(
                        "ERROR",
                        f"evidence entry has no 'verified YYYY-MM-DD @ <short-hash>' stamp: {snippet(stripped)}",
                    )
                )
        else:
            try:
                verified = date(*(int(g) for g in anchor_match.groups()[:3]))
            except ValueError:
                issues.append(
                    Issue(
                        "ERROR",
                        f"evidence entry has a malformed verification date: {snippet(stripped)}",
                    )
                )
            else:
                if verified > date.today():
                    issues.append(
                        Issue(
                            "ERROR",
                            f"evidence verification date is in the future: {snippet(stripped)}",
                        )
                    )
        anchor = anchor_match.group(4) if anchor_match else None
        for path_str, line_no in refs:
            path = Path(path_str)
            if not path.is_file():
                issues.append(
                    Issue(
                        "ERROR",
                        f"evidence references a file that does not exist: {path_str} (run from the target repo root)",
                    )
                )
                continue
            try:
                line_count = len(
                    path.read_text(encoding="utf-8", errors="ignore").splitlines()
                )
            except OSError:
                continue
            if int(line_no) > line_count:
                issues.append(
                    Issue(
                        "ERROR",
                        f"evidence reference {path_str}:{line_no} is beyond end of file ({line_count} lines)",
                    )
                )
                continue
            if anchor:
                stale_issue = check_anchor_staleness(anchor, path_str)
                if stale_issue:
                    issues.append(stale_issue)
    return issues


def parse_blocking_questions(open_questions_text: str) -> list[str]:
    """Extract unresolved, blocking open questions from the Open Questions section."""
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


def check_open_questions(section: str, status: str | None) -> list[Issue]:
    """Blocking questions are fatal in any status past draft; unclassified ones warned."""
    issues: list[Issue] = []
    classified_re = re.compile(r"\*\*\s*(blocking|non-blocking)\s*\*\*", re.IGNORECASE)
    for line in section.splitlines():
        if (
            re.match(r"\s*-\s*\[[ xX]?\]", line)
            and not classified_re.search(line)
            and not is_placeholder_only(line.split("]", 1)[-1])
        ):
            issues.append(
                Issue(
                    "WARNING",
                    f"open question not classified blocking/non-blocking: {snippet(line)}",
                )
            )
    blocking = parse_blocking_questions(section)
    if status in ("ready", "in-progress", "implemented"):
        issues += [
            Issue("ERROR", f"blocking open question in a '{status}' spec: {q}")
            for q in blocking
        ]
    else:
        issues += [
            Issue("INFO", f"blocking open question (prevents promotion to ready): {q}")
            for q in blocking
        ]
    return issues


def check_sign_off(section: str, status: str | None) -> list[Issue]:
    """Both sign-off lines must exist; past draft, neither may still be pending."""
    issues: list[Issue] = []
    for label in ("Scope approved by user", "Feasibility asserted"):
        value = extract_bullet_field(section, label)
        if value is None:
            issues.append(Issue("ERROR", f"Sign-off is missing the '{label}' line"))
            continue
        unfilled = is_placeholder_only(value) or value.strip().lower() == "pending"
        if unfilled and status in ("ready", "in-progress", "implemented"):
            issues.append(
                Issue(
                    "ERROR", f"spec status is '{status}' but '{label}' is still pending"
                )
            )
    return issues


def check_status(spec_text: str) -> tuple[list[Issue], str | None]:
    """Validate the header-table Status against the lifecycle values."""
    raw = extract_table_field(spec_text, "Status")
    if raw is None:
        return [
            Issue("ERROR", "could not determine spec status from its header table")
        ], None
    if is_placeholder_only(raw):
        return [Issue("ERROR", "spec status is an unfilled placeholder")], None
    normalized = raw.strip().lower()
    if normalized not in VALID_STATUSES:
        return [
            Issue(
                "ERROR",
                f"invalid status '{raw}' — expected one of: {', '.join(VALID_STATUSES)}",
            )
        ], None
    return [], normalized


def check_discussion_log(spec_text: str, status: str | None) -> list[Issue]:
    """WARN when the referenced discussion log does not exist on disk.

    Only warns while the spec is in `draft` or `ready`: the log is an
    ephemeral working document, and a spec in `in-progress`, `implemented`,
    or `superseded` legitimately outlives it (it may have been deleted per
    the ephemerality rule) — that is not a defect worth flagging.
    """
    if status not in ("draft", "ready"):
        return []
    value = extract_table_field(spec_text, "Discussion log")
    if value is None or PLACEHOLDER_RE.search(value) or not value.endswith(".md"):
        return []
    if not Path(value).is_file():
        return [Issue("WARNING", f"discussion log not found on disk: {value}")]
    return []


def check_placeholders_left(spec_text: str) -> list[Issue]:
    """WARN on any unfilled `{{...}}` placeholder remaining in the spec."""
    issues = []
    for match in PLACEHOLDER_RE.findall(spec_text):
        issues.append(
            Issue("WARNING", f"unfilled placeholder left in spec: {snippet(match)}")
        )
    return issues


def validate(spec_text: str) -> list[Issue]:
    """Run all validation checks and return the combined list of issues."""
    spec_text = strip_comments(spec_text)
    issues: list[Issue] = []

    issues += [
        Issue("ERROR", f"spec is missing the '{name}' section")
        for name in REQUIRED_SECTIONS
        if find_section(spec_text, name) is None
    ]

    status_issues, status = check_status(spec_text)
    issues += status_issues

    problem = find_section(spec_text, "Problem & Motivation")
    if problem is not None and is_placeholder_only(problem):
        issues.append(Issue("ERROR", "'Problem & Motivation' is unfilled"))

    for name in ("Non-Goals", "Constraints"):
        body = find_section(spec_text, name)
        if body is not None and is_placeholder_only(body):
            issues.append(
                Issue(
                    "WARNING",
                    f"'{name}' is empty — confirm the discussion log genuinely states none",
                )
            )

    fr_section = find_section(spec_text, "Functional Requirements")
    if fr_section is not None:
        issues += check_functional_requirements(fr_section)

    ad_ids: list[str] = []
    ad_section = find_section(spec_text, "Architectural Decisions")
    if ad_section is not None:
        ad_issues, ad_ids = check_architectural_decisions(ad_section)
        issues += ad_issues

    issues += check_data_model(spec_text)

    evidence_section = find_section(spec_text, "Feasibility Evidence")
    if evidence_section is not None:
        issues += check_feasibility_evidence(evidence_section, ad_ids)

    oq_section = find_section(spec_text, "Open Questions")
    if oq_section is not None:
        issues += check_open_questions(oq_section, status)

    sign_off_section = find_section(spec_text, "Sign-off")
    if sign_off_section is not None:
        issues += check_sign_off(sign_off_section, status)

    issues += check_discussion_log(spec_text, status)
    issues += check_placeholders_left(spec_text)

    return issues


def print_report(issues: list[Issue], spec_path: Path) -> None:
    """Print a human-readable report grouped by severity."""
    order = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    issues = sorted(issues, key=lambda i: order.get(i.level, 3))
    print(f"Validating spec: {spec_path}\n")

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
        description="Validate a spec against its template contract."
    )
    parser.add_argument("spec", type=Path, help="Path to the spec markdown file")
    args = parser.parse_args(argv)

    try:
        spec_text = args.spec.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ERROR: cannot read spec file '{args.spec}': {exc}", file=sys.stderr)
        return 1

    issues = validate(spec_text)
    print_report(issues, args.spec)
    return 1 if any(issue.level == "ERROR" for issue in issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
