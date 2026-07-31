"""Tests for skills/write-spec/scripts/validate_spec.py.

Most cases mutate the shared `tests/fixtures/valid-spec.md` baseline in
memory (via `mutate`) rather than maintaining one physical fixture file per
case — this keeps the many near-identical invalid variants in one place and
guarantees each mutation targets exactly the field it claims to.
"""

from __future__ import annotations

from pathlib import Path

import pytest


def mutate(text: str, old: str, new: str) -> str:
    """Replace the first occurrence of `old` with `new`; fail loudly if the
    fixture drifted and no longer contains the expected substring."""
    assert old in text, f"fixture drifted — expected to find: {old!r}"
    return text.replace(old, new, 1)


def has_issue(issues, level: str, substring: str) -> bool:
    return any(i.level == level and substring in i.message for i in issues)


@pytest.fixture
def valid_spec_text(fixtures_dir: Path) -> str:
    return (fixtures_dir / "valid-spec.md").read_text(encoding="utf-8")


def test_valid_spec_has_no_errors(validate_spec_module, valid_spec_text):
    issues = validate_spec_module.validate(valid_spec_text)
    assert not any(i.level == "ERROR" for i in issues)


def test_valid_spec_cli_exits_zero(run_validate_spec, fixtures_dir):
    result = run_validate_spec(fixtures_dir / "valid-spec.md")
    assert result.returncode == 0


def test_missing_required_section(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "## Non-Goals\n\n- Handling the unrelated legacy format — out of scope for this change\n\n",
        "",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "missing the 'Non-Goals' section")


def test_fr_without_filled_given_when_then(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "- Given a valid input, when the user requests the thing, then the outcome is produced",
        "- {{acceptance criterion}}",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "no filled Given/When/Then")


def test_fr_gwt_wrapped_across_lines_is_valid(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "- Given a valid input, when the user requests the thing, then the outcome is produced",
        "- Given a valid input,\n"
        "  when the user requests the thing, then the outcome is produced",
    )
    issues = validate_spec_module.validate(text)
    assert not any(i.level == "ERROR" for i in issues)


def test_fr_given_when_without_then_has_specific_message(
    validate_spec_module, valid_spec_text
):
    text = mutate(
        valid_spec_text,
        "- Given a valid input, when the user requests the thing, then the outcome is produced",
        "- Given a valid input, when the user requests the thing",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "found Given/When but no Then")


def test_ad_without_feasibility_evidence_entry(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "- **AD-1** — supported by: `hooks/validate_artifact.py:1` — the module exists and is a working dispatcher (verified 2026-02-01 @ abc1234)\n",
        "",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "no entry in Feasibility Evidence")


def test_evidence_path_does_not_exist(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text, "hooks/validate_artifact.py:1", "hooks/does_not_exist.py:1"
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "references a file that does not exist")


def test_evidence_line_beyond_eof(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "hooks/validate_artifact.py:1",
        "hooks/validate_artifact.py:999999",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "beyond end of file")


def test_future_verification_date(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "verified 2026-02-01 @ abc1234",
        "verified 2099-01-01 @ abc1234",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "verification date is in the future")


def test_evidence_missing_git_anchor(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text, "verified 2026-02-01 @ abc1234", "verified 2026-02-01"
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "no git anchor")


def test_blocking_open_question_ready_is_error(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "- [ ] **non-blocking** — should the legacy format be supported later? — owner: user",
        "- [ ] **blocking** — should the legacy format be supported later? — owner: user",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "blocking open question in a 'ready' spec")


def test_blocking_open_question_draft_is_info_only(
    validate_spec_module, valid_spec_text
):
    text = mutate(
        valid_spec_text,
        "- [ ] **non-blocking** — should the legacy format be supported later? — owner: user",
        "- [ ] **blocking** — should the legacy format be supported later? — owner: user",
    )
    text = mutate(text, "| **Status** | ready |", "| **Status** | draft |")
    issues = validate_spec_module.validate(text)
    assert not any(i.level == "ERROR" for i in issues)
    assert has_issue(issues, "INFO", "blocking open question")


def test_pending_sign_off_past_draft(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "**Scope approved by user:** Alice, 2026-02-02",
        "**Scope approved by user:** pending",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "still pending")


def test_duplicate_fr_id(validate_spec_module, valid_spec_text):
    text = valid_spec_text.replace(
        "## Non-Goals",
        "### FR-1: Duplicate requirement\n\nDuplicate.\n\n**Acceptance criteria:**\n"
        "- Given x, when y, then z\n\n## Non-Goals",
        1,
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "duplicate id FR-1")


def test_present_but_empty_data_model(validate_spec_module, valid_spec_text):
    text = mutate(
        valid_spec_text,
        "## Constraints",
        "## Data Model\n\n{{entities / schema / migration strategy}}\n\n## Constraints",
    )
    issues = validate_spec_module.validate(text)
    assert has_issue(issues, "ERROR", "'Data Model' is present but unfilled")


def test_leftover_placeholder_is_warning_not_error(
    validate_spec_module, valid_spec_text
):
    text = mutate(
        valid_spec_text,
        "Must not add a new external dependency",
        "Must not add a new external dependency {{extra note}}",
    )
    issues = validate_spec_module.validate(text)
    assert not any(i.level == "ERROR" for i in issues)
    assert has_issue(issues, "WARNING", "unfilled placeholder")


def test_leftover_placeholder_cli_exits_zero(run_validate_spec, fixtures_dir, tmp_path):
    text = (fixtures_dir / "valid-spec.md").read_text(encoding="utf-8")
    text = mutate(
        text,
        "Must not add a new external dependency",
        "Must not add a new external dependency {{extra note}}",
    )
    spec_path = tmp_path / "0001-placeholder.md"
    spec_path.write_text(text, encoding="utf-8")
    result = run_validate_spec(spec_path)
    assert result.returncode == 0


def test_discussion_log_missing_file_warns_only_in_draft_or_ready(validate_spec_module):
    text_with_log = "| **Discussion log** | specs/discussions/does-not-exist.md |\n"
    for status in ("draft", "ready"):
        issues = validate_spec_module.check_discussion_log(text_with_log, status)
        assert any("discussion log not found on disk" in i.message for i in issues), (
            status
        )
    for status in ("in-progress", "implemented", "superseded"):
        issues = validate_spec_module.check_discussion_log(text_with_log, status)
        assert issues == [], status
