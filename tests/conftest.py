"""Shared fixtures for the claude-planner test suite.

Loads the plugin's scripts as modules (they live under non-package
directories, e.g. ``skills/write-spec/scripts/``) via
``importlib.util.spec_from_file_location``, and provides small helpers to
invoke them as CLIs/subprocesses with a controlled working directory — the
same way the skills and the hook actually run them.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, path: Path) -> ModuleType:
    """Load a standalone script as an importable module, by file path."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Register before exec: dataclasses with `from __future__ import
    # annotations` resolve field types via sys.modules[cls.__module__] at
    # class-body execution time, which fails if the module isn't there yet.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="session")
def validate_spec_module() -> ModuleType:
    """The write-spec validator, loaded as a module for unit-level tests."""
    return _load_module(
        "validate_spec", REPO_ROOT / "skills/write-spec/scripts/validate_spec.py"
    )


@pytest.fixture(scope="session")
def validate_plan_module() -> ModuleType:
    """The write-plan validator, loaded as a module for unit-level tests."""
    return _load_module(
        "validate_plan", REPO_ROOT / "skills/write-plan/scripts/validate_plan.py"
    )


@pytest.fixture(scope="session")
def bootstrap_module() -> ModuleType:
    """The bootstrap script, loaded as a module for unit-level tests."""
    return _load_module(
        "bootstrap", REPO_ROOT / "skills/bootstrap/scripts/bootstrap.py"
    )


@pytest.fixture(scope="session")
def validate_artifact_module() -> ModuleType:
    """The hook dispatcher, loaded as a module for unit-level tests."""
    return _load_module("validate_artifact", REPO_ROOT / "hooks/validate_artifact.py")


@pytest.fixture(scope="session")
def bump_version_module() -> ModuleType:
    """The version-bump script, loaded as a module for unit-level tests."""
    return _load_module("bump_version", REPO_ROOT / "scripts/bump_version.py")


@pytest.fixture
def repo_root() -> Path:
    """Root of the claude-planner repository."""
    return REPO_ROOT


@pytest.fixture
def fixtures_dir() -> Path:
    """Directory holding the shared markdown fixtures."""
    return REPO_ROOT / "tests" / "fixtures"


def _run(
    args: list[str],
    cwd: Path,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a script with the current Python interpreter, capturing output."""
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
        input=input_text,
    )


@pytest.fixture
def run_validate_spec(repo_root: Path):
    """Run validate_spec.py as a CLI: ``run_validate_spec(spec_path, cwd=None)``."""
    script = str(repo_root / "skills/write-spec/scripts/validate_spec.py")

    def _call(
        spec_path: Path, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return _run([script, str(spec_path)], cwd or repo_root)

    return _call


@pytest.fixture
def run_validate_plan(repo_root: Path):
    """Run validate_plan.py as a CLI: ``run_validate_plan(plan_path, spec_path, cwd=None)``."""
    script = str(repo_root / "skills/write-plan/scripts/validate_plan.py")

    def _call(
        plan_path: Path, spec_path: Path, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return _run([script, str(plan_path), str(spec_path)], cwd or repo_root)

    return _call


@pytest.fixture
def run_bootstrap(repo_root: Path):
    """Run bootstrap.py as a CLI: ``run_bootstrap(args, cwd=None)``."""
    script = str(repo_root / "skills/bootstrap/scripts/bootstrap.py")

    def _call(
        args: list[str], cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return _run([script, *args], cwd or repo_root)

    return _call


@pytest.fixture
def run_hook(repo_root: Path):
    """Run hooks/validate_artifact.py as a subprocess, feeding JSON on stdin.

    ``run_hook(payload_text, cwd, plugin_root=None, unset_plugin_root=False)``.
    """
    script = str(repo_root / "hooks/validate_artifact.py")

    def _call(
        payload_text: str,
        cwd: Path,
        plugin_root: Path | None = None,
        unset_plugin_root: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        if unset_plugin_root:
            env.pop("CLAUDE_PLUGIN_ROOT", None)
        else:
            env["CLAUDE_PLUGIN_ROOT"] = str(
                plugin_root if plugin_root is not None else repo_root
            )
        return _run([script], cwd, env=env, input_text=payload_text)

    return _call
