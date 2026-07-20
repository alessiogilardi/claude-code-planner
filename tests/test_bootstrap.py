"""Tests for skills/bootstrap/scripts/bootstrap.py.

All targets live under tmp_path — the real repository's own CLAUDE.md is
never touched by this suite.
"""

from __future__ import annotations


def test_create_writes_defaults(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    result = run_bootstrap([str(target)])
    assert result.returncode == 0
    assert "[CREATE]" in result.stdout
    content = target.read_text(encoding="utf-8")
    assert "claude-planner:config specs-dir=specs plans-dir=plans" in content
    assert "specs/discussions/<topic-slug>.md" in content
    assert "plans/NNNN-<slug>-plan.md" in content


def test_append_preserves_existing_content(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    target.write_text("# My Project\n\nSome existing notes.\n", encoding="utf-8")
    result = run_bootstrap([str(target)])
    assert result.returncode == 0
    assert "[APPEND]" in result.stdout
    content = target.read_text(encoding="utf-8")
    assert "# My Project" in content
    assert "Some existing notes." in content
    assert "claude-planner:bootstrap:start" in content


def test_replace_updates_block_in_place(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    target.write_text("# My Project\n\nSome existing notes.\n", encoding="utf-8")
    run_bootstrap([str(target)])
    result = run_bootstrap([str(target)])
    assert result.returncode == 0
    assert "[REPLACE]" in result.stdout
    content = target.read_text(encoding="utf-8")
    assert content.count("claude-planner:bootstrap:start") == 1
    assert "# My Project" in content


def test_single_marker_is_error_and_does_not_write(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    original = "<!-- claude-planner:bootstrap:start (managed) -->\nstray content\n"
    target.write_text(original, encoding="utf-8")
    result = run_bootstrap([str(target)])
    assert result.returncode == 1
    assert "[ERROR]" in result.stderr
    assert target.read_text(encoding="utf-8") == original


def test_end_before_start_is_error(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    original = (
        "<!-- claude-planner:bootstrap:end -->\n"
        "stray\n"
        "<!-- claude-planner:bootstrap:start (managed) -->\n"
    )
    target.write_text(original, encoding="utf-8")
    result = run_bootstrap([str(target)])
    assert result.returncode == 1
    assert "[ERROR]" in result.stderr
    assert target.read_text(encoding="utf-8") == original


def test_custom_dirs_are_substituted(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    result = run_bootstrap(
        [str(target), "--specs-dir", "docs/specs", "--plans-dir", "custom-plans"]
    )
    assert result.returncode == 0
    content = target.read_text(encoding="utf-8")
    assert (
        "claude-planner:config specs-dir=docs/specs plans-dir=custom-plans" in content
    )
    assert "docs/specs/discussions/<topic-slug>.md" in content
    assert "custom-plans/NNNN-<slug>-plan.md" in content


def test_rerun_without_flags_preserves_custom_dirs(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    run_bootstrap(
        [str(target), "--specs-dir", "docs/specs", "--plans-dir", "custom-plans"]
    )
    result = run_bootstrap([str(target)])
    assert result.returncode == 0
    assert "[REPLACE]" in result.stdout
    content = target.read_text(encoding="utf-8")
    assert (
        "claude-planner:config specs-dir=docs/specs plans-dir=custom-plans" in content
    )


def test_explicit_flag_overrides_preserved_value(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    run_bootstrap(
        [str(target), "--specs-dir", "docs/specs", "--plans-dir", "custom-plans"]
    )
    result = run_bootstrap([str(target), "--plans-dir", "other-plans"])
    assert result.returncode == 0
    content = target.read_text(encoding="utf-8")
    assert "claude-planner:config specs-dir=docs/specs plans-dir=other-plans" in content


def test_invalid_specs_dir_dotdot_is_error(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    result = run_bootstrap([str(target), "--specs-dir", "../evil"])
    assert result.returncode == 1
    assert "[ERROR]" in result.stderr
    assert not target.exists()


def test_invalid_specs_dir_absolute_is_error(run_bootstrap, tmp_path):
    target = tmp_path / "CLAUDE.md"
    result = run_bootstrap([str(target), "--specs-dir", "/etc/specs"])
    assert result.returncode == 1
    assert "[ERROR]" in result.stderr
    assert not target.exists()
