"""Tests for skills/write-plan/scripts/validate_plan.py.

Mutates the shared `tests/fixtures/valid-plan.md` / `valid-spec.md` baseline
pair rather than maintaining one physical fixture per case (see
test_validate_spec.py for the same rationale).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest


def mutate(text: str, old: str, new: str) -> str:
    assert old in text, f"fixture drifted — expected to find: {old!r}"
    return text.replace(old, new, 1)


def has_issue(issues, level: str, substring: str) -> bool:
    return any(i.level == level and substring in i.message for i in issues)


@pytest.fixture
def valid_plan_text(fixtures_dir: Path) -> str:
    return (fixtures_dir / "valid-plan.md").read_text(encoding="utf-8")


@pytest.fixture
def valid_spec_text(fixtures_dir: Path) -> str:
    return (fixtures_dir / "valid-spec.md").read_text(encoding="utf-8")


@pytest.fixture
def valid_spec_path(fixtures_dir: Path) -> Path:
    return fixtures_dir / "valid-spec.md"


def test_valid_plan_has_no_errors(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    issues = validate_plan_module.validate(
        valid_plan_text, valid_spec_text, valid_spec_path
    )
    assert not any(i.level == "ERROR" for i in issues)


def test_valid_plan_cli_exits_zero(run_validate_plan, fixtures_dir):
    result = run_validate_plan(
        fixtures_dir / "valid-plan.md", fixtures_dir / "valid-spec.md"
    )
    assert result.returncode == 0


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("- **Implements:** FR-1\n", "", "missing 'Implements' reference"),
        (
            "- **Files:**\n  - `sample/module.py` — create\n  - `tests/test_sample.py` — create\n",
            "- **Files:**\n",
            "missing files-touched list",
        ),
        (
            "Add a function `run_sample_thing(input: str) -> str` in `sample/module.py`\n"
            "that validates `input` is non-empty and returns the produced outcome.",
            "{{exact change, with signatures}}",
            "missing or placeholder change description",
        ),
        (
            "- **Test:** `tests/test_sample.py::test_run_sample_thing_produces_outcome`\n"
            "- **Arrange:** a valid input string\n"
            "- **Act:** call `run_sample_thing(input)`\n"
            "- **Assert:** the returned value is the expected outcome\n"
            "- **Why it fails now:** `run_sample_thing` does not exist yet",
            "- **Test:** {{tests/path/test_file.py::test_name}}",
            "missing failing-test spec",
        ),
    ],
)
def test_task_missing_required_field(
    validate_plan_module,
    valid_plan_text,
    valid_spec_text,
    valid_spec_path,
    old,
    new,
    expected,
):
    text = mutate(valid_plan_text, old, new)
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", expected)


def test_has_meaningful_test_spec_inline(validate_plan_module):
    block = "- **Verification command:** `pytest tests/ -q`\n"
    assert validate_plan_module.has_meaningful_test_spec(block)


def test_has_meaningful_test_spec_fenced_block(validate_plan_module):
    block = (
        "**Verification command:**\n\n"
        "```\n"
        "uv run --no-project python scripts/bump_version.py check\n"
        "```\n"
    )
    assert validate_plan_module.has_meaningful_test_spec(block)


def test_has_meaningful_test_spec_empty_fenced_block_is_not_meaningful(
    validate_plan_module,
):
    block = "**Verification command:**\n\n```\n```\n"
    assert not validate_plan_module.has_meaningful_test_spec(block)


def test_has_meaningful_test_spec_no_marker(validate_plan_module):
    assert not validate_plan_module.has_meaningful_test_spec("no relevant markers here")


def test_parse_traceability_splits_grouped_ids(validate_plan_module):
    text = (
        "| FR | Tasks | Status |\n"
        "|---|---|---|\n"
        "| AD-3 / AD-5 | T-1, T-13 | planned |\n"
    )
    rows = validate_plan_module.parse_traceability(text)
    assert {row.fr_id for row in rows} == {"AD-3", "AD-5"}
    assert all(row.tasks == ["T-1", "T-13"] for row in rows)
    assert all(row.status == "planned" for row in rows)


def test_parse_file_actions(validate_plan_module):
    block = "- **Files:**\n  - `a/b.py` — create\n  - `c/d.py` — modify\n  - `e/f.py`\n"
    actions = validate_plan_module.parse_file_actions(block)
    assert actions == {"a/b.py": "create", "c/d.py": "modify"}


def test_check_file_paths_create_suppressed_modify_still_warns(validate_plan_module):
    task = validate_plan_module.Task(
        task_id="T-1",
        title="x",
        files=["missing_create.py", "missing_modify.py"],
        file_actions={"missing_create.py": "create", "missing_modify.py": "modify"},
    )
    issues = validate_plan_module.check_file_paths([task])
    messages = [i.message for i in issues]
    assert not any("missing_create.py" in m for m in messages)
    assert any("missing_modify.py" in m for m in messages)


def test_task_implements_nonexistent_fr(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(
        valid_plan_text, "- **Implements:** FR-1\n", "- **Implements:** FR-9\n"
    )
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "does not exist in the spec")


def test_traceability_row_references_nonexistent_task(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(
        valid_plan_text, "| FR-1 | T-1 | planned |", "| FR-1 | T-9 | planned |"
    )
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "no such task exists")


def test_planned_fr_with_no_tasks(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(valid_plan_text, "| FR-1 | T-1 | planned |", "| FR-1 |  | planned |")
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "marked planned but lists no tasks")


def test_empty_definition_of_done(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(
        valid_plan_text,
        """- [ ] All acceptance criteria of FR-1 verified by passing tests
- [ ] Every task's test spec implemented and green; full test suite passes
- [ ] No files touched outside the per-task Files lists (standard ancillary files excepted — see close-plan)
- [ ] Type hints on all new/modified signatures; docstrings in English (Google style)
- [ ] Lint and type-check commands pass
- [ ] Plan followed without ambiguity — any deviation was reported, not improvised""",
        "",
    )
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "Definition of Done is empty")


def test_design_decisions_section_missing(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(
        valid_plan_text,
        "## Design Decisions\n\n"
        "### PD-1: Name the new entry point `run_sample_thing`\n\n"
        "- **Constrained by:** FR-1\n"
        "- **Alternatives:** `execute_sample` — rejected, less consistent with existing naming\n\n",
        "",
    )
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "missing the 'Design Decisions' section")


def test_design_decisions_unfilled(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(
        valid_plan_text,
        "### PD-1: Name the new entry point `run_sample_thing`\n\n"
        "- **Constrained by:** FR-1\n"
        "- **Alternatives:** `execute_sample` — rejected, less consistent with existing naming\n",
        "{{None — no plan-level decision was needed}}",
    )
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "'Design Decisions' is unfilled")


def test_pd_without_constrained_by(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    text = mutate(valid_plan_text, "- **Constrained by:** FR-1\n", "")
    issues = validate_plan_module.validate(text, valid_spec_text, valid_spec_path)
    assert has_issue(issues, "ERROR", "missing 'Constrained by' anchor")


def test_spec_fr_absent_from_plan_is_error(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    spec_text = mutate(
        valid_spec_text,
        "## Constraints",
        "### FR-2: A second requirement\n\nAnother behavior.\n\n"
        "**Acceptance criteria:**\n- Given a, when b, then c\n\n## Constraints",
    )
    issues = validate_plan_module.validate(valid_plan_text, spec_text, valid_spec_path)
    assert has_issue(
        issues, "ERROR", "FR-2 exists in the spec but appears nowhere in the plan"
    )


def test_struck_fr_exempt_from_coverage_check(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path
):
    spec_text = mutate(
        valid_spec_text,
        "## Constraints",
        "### ~~FR-3: A removed requirement~~\n\nRemoved — superseded by FR-1.\n\n## Constraints",
    )
    issues = validate_plan_module.validate(valid_plan_text, spec_text, valid_spec_path)
    assert not has_issue(issues, "ERROR", "FR-3")


def test_staleness_no_git_history_warns_fail_soft(
    validate_plan_module, valid_plan_text, valid_spec_text, valid_spec_path, monkeypatch
):
    """When `git log` finds no history for the spec path (e.g. a fresh clone
    with a shallow checkout, or the path never having been committed), this
    exercises the fail-soft WARNING path rather than a genuine stale-vs-fresh
    comparison (see the monkeypatched tests below for the true stale case)."""

    def fake_run(args, **kwargs):
        class Result:
            returncode = 0
            stdout = ""

        return Result()

    monkeypatch.setattr(validate_plan_module.subprocess, "run", fake_run)
    issues = validate_plan_module.validate(
        valid_plan_text, valid_spec_text, valid_spec_path
    )
    assert has_issue(
        issues, "WARNING", "could not determine the spec's last commit date"
    )


def test_parse_extraction_date(validate_plan_module):
    assert validate_plan_module.parse_extraction_date(
        "| **Spec status/date at extraction** | ready, 2026-01-10 |"
    ) == date(2026, 1, 10)
    assert validate_plan_module.parse_extraction_date("no such field here") is None


def test_check_plan_staleness_missing_field_is_single_warning(
    validate_plan_module, valid_spec_path
):
    issues = validate_plan_module.check_plan_staleness(
        "no extraction field at all", valid_spec_path
    )
    assert len(issues) == 1
    assert issues[0].level == "WARNING"
    assert "could not parse" in issues[0].message


def test_check_plan_staleness_stale_plan_warns(
    validate_plan_module, valid_spec_path, monkeypatch
):
    def fake_run(args, **kwargs):
        class Result:
            returncode = 0
            stdout = "2026-03-01\n" if "log" in args else ""

        return Result()

    monkeypatch.setattr(validate_plan_module.subprocess, "run", fake_run)
    plan_text = "| **Spec status/date at extraction** | ready, 2026-01-10 |"
    issues = validate_plan_module.check_plan_staleness(plan_text, valid_spec_path)
    assert any("plan may be stale" in i.message for i in issues)


def test_check_plan_staleness_uncommitted_changes_warns(
    validate_plan_module, valid_spec_path, monkeypatch
):
    def fake_run(args, **kwargs):
        class Result:
            returncode = 0
            stdout = (
                "2026-01-05\n" if "log" in args else " M tests/fixtures/valid-spec.md\n"
            )

        return Result()

    monkeypatch.setattr(validate_plan_module.subprocess, "run", fake_run)
    plan_text = "| **Spec status/date at extraction** | ready, 2026-01-10 |"
    issues = validate_plan_module.check_plan_staleness(plan_text, valid_spec_path)
    assert any("uncommitted changes" in i.message for i in issues)
    assert not any("plan may be stale" in i.message for i in issues)
