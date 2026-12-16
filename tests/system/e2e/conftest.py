"""
System-level E2E orchestration helpers.

Why these tests shell out instead of importing service code directly:
each microservice under services/<name>/ uses unqualified top-level
imports (`from infra.mongodb import ...`, `from Application.use_cases
import ...`) and has its OWN venv with its own pinned dependencies
(motor, playwright, jinja2, etc.) that are NOT installed in this
repo's root venv (which only installs backend's own
requirements.fastapi.txt). Backend's code is cleanly namespaced under
`backend.*`, so there's no Python import collision, but the services'
*dependencies* genuinely aren't present here -- `import infra.mongodb`
from this venv fails outright, not just awkwardly.

So each service's own venv remains the only place that can actually
run its code (see services/<name>/tests/test_*_e2e.py for the real
assertions). These tests/system/e2e/ tests are the single findable
entry point for "run the whole system's E2E suite": they invoke each
service's own pytest via subprocess, in its own venv, and surface its
real output here.
"""
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]


def run_service_pytest(service_name: str, test_path: str, timeout: int = 120) -> str:
    """Runs one service's own test file with its own venv's python,
    from its own directory (so its relative imports/sys.path tricks
    work exactly as they do when a developer runs it directly).
    Returns captured stdout+stderr; raises AssertionError with the
    full output on a non-zero exit so failures are debuggable without
    re-running anything by hand."""
    service_dir = REPO_ROOT / "services" / service_name
    venv_python = service_dir / ".venv" / "bin" / "python"

    if not venv_python.exists():
        raise RuntimeError(
            f"{venv_python} does not exist -- set up {service_name}'s "
            f"venv first (see services/{service_name}/requirements-dev.txt)."
        )

    result = subprocess.run(
        [str(venv_python), "-m", "pytest", test_path, "-v"],
        cwd=str(service_dir),
        capture_output=True,
        text=True,
        timeout=timeout,
    )

    output = result.stdout + result.stderr

    if result.returncode != 0:
        raise AssertionError(
            f"{service_name}'s own pytest run for {test_path} failed "
            f"(exit code {result.returncode}):\n\n{output}"
        )

    return output


@pytest.fixture
def run_service_pytest_fixture():
    """Exposes run_service_pytest() as a fixture so test modules in
    this package (tests/system/e2e/ has __init__.py, so plain `from
    conftest import ...` would be a package-relative import mismatch)
    don't need to worry about how conftest.py import resolution
    works -- just request this fixture."""
    return run_service_pytest
