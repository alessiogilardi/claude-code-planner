"""Tests for hooks/validate_artifact.py, run as a real subprocess.

Every case asserts exit code 0 (the fail-open invariant holds regardless of
what the payload contains) and checks for the presence/absence of
'additionalContext' on stdout to confirm the dispatcher actually classified
and validated (or correctly ignored) the given path.
"""

from __future__ import annotations

import json
from pathlib import Path


def payload(file_path: str, cwd: Path) -> str:
    return json.dumps({"tool_input": {"file_path": file_path}, "cwd": str(cwd)})


def test_non_artifact_path_is_silent(run_hook, tmp_path):
    (tmp_path / "README.md").write_text("hello\n", encoding="utf-8")
    result = run_hook(payload("README.md", tmp_path), tmp_path)
    assert result.returncode == 0
    assert "additionalContext" not in result.stdout


def test_invalid_spec_emits_context(run_hook, tmp_path, fixtures_dir):
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir(parents=True)
    (specs_dir / "0001-bad.md").write_text(
        (fixtures_dir / "bad-spec.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    result = run_hook(payload("specs/0001-bad.md", tmp_path), tmp_path)
    assert result.returncode == 0
    assert "additionalContext" in result.stdout


def test_plan_missing_source_spec_header_emits_could_not_validate(run_hook, tmp_path):
    plans_dir = tmp_path / "plans"
    plans_dir.mkdir(parents=True)
    (plans_dir / "0001-x-plan.md").write_text(
        "# Plan: X\n\n"
        "| | |\n|---|---|\n"
        "| **Spec status/date at extraction** | ready, 2026-01-01 |\n"
        "| **Scope** | full spec |\n\n"
        "## Tasks\n",
        encoding="utf-8",
    )
    result = run_hook(payload("plans/0001-x-plan.md", tmp_path), tmp_path)
    assert result.returncode == 0
    assert "additionalContext" in result.stdout
    assert "could not validate" in result.stdout


def test_resolve_source_spec_strips_backticks(validate_artifact_module, tmp_path):
    spec_path = tmp_path / "0001-x.md"
    spec_path.write_text("spec\n", encoding="utf-8")
    plan_path = tmp_path / "0001-x-plan.md"
    plan_path.write_text("| **Source spec** | `0001-x.md` |\n", encoding="utf-8")
    resolved = validate_artifact_module.resolve_source_spec(plan_path, tmp_path)
    assert resolved == spec_path


def test_discussions_subtree_is_silent(run_hook, tmp_path):
    discussions_dir = tmp_path / "specs" / "discussions"
    discussions_dir.mkdir(parents=True)
    (discussions_dir / "topic.md").write_text("# Discussion: topic\n", encoding="utf-8")
    result = run_hook(payload("specs/discussions/topic.md", tmp_path), tmp_path)
    assert result.returncode == 0
    assert "additionalContext" not in result.stdout


def test_unset_plugin_root_is_silent(run_hook, tmp_path):
    result = run_hook(
        payload("specs/0001-y.md", tmp_path), tmp_path, unset_plugin_root=True
    )
    assert result.returncode == 0
    assert "additionalContext" not in result.stdout


def test_malformed_json_is_silent(run_hook, tmp_path):
    result = run_hook("{not json", tmp_path)
    assert result.returncode == 0
    assert "additionalContext" not in result.stdout


def test_custom_specs_dir_is_classified_default_is_not(
    run_hook, tmp_path, fixtures_dir
):
    (tmp_path / "CLAUDE.md").write_text(
        "<!-- claude-planner:config specs-dir=docs/specs plans-dir=plans -->\n",
        encoding="utf-8",
    )
    bad_content = (fixtures_dir / "bad-spec.md").read_text(encoding="utf-8")

    custom_specs_dir = tmp_path / "docs" / "specs"
    custom_specs_dir.mkdir(parents=True)
    (custom_specs_dir / "0001-bad.md").write_text(bad_content, encoding="utf-8")
    result_custom = run_hook(payload("docs/specs/0001-bad.md", tmp_path), tmp_path)
    assert result_custom.returncode == 0
    assert "additionalContext" in result_custom.stdout

    default_specs_dir = tmp_path / "specs"
    default_specs_dir.mkdir(parents=True)
    (default_specs_dir / "0001-other.md").write_text(bad_content, encoding="utf-8")
    result_default = run_hook(payload("specs/0001-other.md", tmp_path), tmp_path)
    assert result_default.returncode == 0
    assert "additionalContext" not in result_default.stdout
