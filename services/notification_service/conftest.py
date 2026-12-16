"""
Project-wide pytest fixtures for notification_service.

See document_service/conftest.py for the full rationale -- same
unqualified-absolute-import convention (`from infra.stream_client
import ...`, not `from notification_service.infra...`) applies here,
plus the same "point tests at the dedicated test stack, not the dev
stack" rationale for the env rewrite below.
"""
import os
import socket
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT))

_REQUIRED_PORTS = {"mongodb-test": 27018, "redis-test": 6380}


def _load_dotenv(path: Path) -> dict:
    values = {}
    if not path.exists():
        return values
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def _point_tests_at_the_dedicated_test_stack() -> None:
    """
    This service's own `.env` points at the shared DEV docker-compose
    network -- tests instead use the DEDICATED, isolated test stack
    (repo root docker-compose.test.yml: mongodb-test/redis-test on
    ports 27018/6380, credentials from the repo root .env.test). See
    tests/conftest.py at the repo root for the full rationale.
    """
    service_env = _load_dotenv(_ROOT / ".env")
    test_env = _load_dotenv(_ROOT.parent.parent / ".env.test")

    for key, value in service_env.items():
        os.environ.setdefault(key, value)

    if not test_env:
        return

    mongo_user = test_env.get("MONGO_INITDB_ROOT_USERNAME", "testadmin")
    mongo_password = test_env.get("MONGO_INITDB_ROOT_PASSWORD", "")
    os.environ["MONGO_URI"] = (
        f"mongodb://{mongo_user}:{mongo_password}@localhost:27018/"
        "?authSource=admin&replicaSet=rs0&directConnection=true"
    )
    os.environ["MONGO_INITDB_ROOT_USERNAME"] = mongo_user
    os.environ["MONGO_INITDB_ROOT_PASSWORD"] = mongo_password
    os.environ["REDIS_URL"] = "redis://localhost:6380"


_point_tests_at_the_dedicated_test_stack()


@pytest.fixture(autouse=True)
def _point_jinja_loader_at_the_real_templates_dir():
    """
    `infra/Email/template_engine.py` hardcodes
    `FileSystemLoader("/app/templates")` -- a path that only exists
    inside the production Docker image (where templates/ is copied to
    /app/templates). Running tests on the host (no such absolute path)
    would otherwise fail every test that renders a real email template
    with `jinja2.exceptions.TemplateNotFound`. Rather than changing
    infra code's behavior (hardcoding is deliberate container
    convention, not obviously a bug, and no Settings field controls
    it), point the already-constructed loader's searchpath at this
    repo's own templates/ dir just for the test process, then restore
    it so no test leaks its override into another.
    """
    from infra.Email.template_engine import template_env

    original_searchpath = list(template_env.loader.searchpath)
    template_env.loader.searchpath = [str(_ROOT / "templates")]
    try:
        yield
    finally:
        template_env.loader.searchpath = original_searchpath


def _port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


@pytest.fixture(scope="session", autouse=True)
def _require_live_infra_for_smoke_tests(request):
    if "smoke" not in request.node.keywords and "integration" not in request.node.keywords:
        return
    missing = [
        name for name, port in _REQUIRED_PORTS.items()
        if not _port_open("localhost", port)
    ]
    if missing:
        pytest.skip(
            "Smoke/integration tests need the dedicated TEST stack on "
            f"localhost: {', '.join(missing)}. Run `docker compose -f "
            "docker-compose.test.yml up -d` (or `make test-up`) first."
        )
