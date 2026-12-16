"""
Project-wide pytest fixtures for document_service.

Unlike the main `backend/` package, this service's internal modules
(Domain, Application, Core, infra, observability, utils) are imported
with UNQUALIFIED absolute paths everywhere (e.g.
`from infra.stream_client import RedisStreamClient`, not
`from document_service.infra...`) -- that's how the service's own
`consumer.py`/`main.py` import them too, and how the existing
`tests/test_stream_client.py` already does it. Running pytest from
THIS directory already puts it on sys.path via pytest's rootdir
insertion, but this conftest.py pins it explicitly so collection works
the same way regardless of the cwd pytest is invoked from (e.g. a CI
step running from the repo root with `-c services/document_service/
pytest.ini`).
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
    This service's own `.env` (services/document_service/.env) points
    at the shared DEV docker-compose network (mongodb-container, real
    credentials) -- tests instead use the DEDICATED, isolated test
    stack (repo root docker-compose.test.yml: mongodb-test/redis-test
    on ports 27018/6380, credentials from the repo root .env.test), to
    avoid depending on the dev stack's volume/credentials at all. See
    tests/conftest.py at the repo root for the full rationale (the dev
    stack's volume can hold a stale root password that no longer
    matches its own .env, which a dedicated never-shared test volume
    can't suffer from).

    Everything else this service's Settings needs (REDIS_STREAM_*,
    SERVICE_NAME, OTel config, ...) doesn't touch live infra, so this
    service's own `.env` values are fine as-is for those -- only the
    Mongo/Redis connection strings are overridden here.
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

