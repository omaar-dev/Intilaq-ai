"""
Project-wide pytest fixtures.

This root-level `tests/` tree mirrors the source layout (backend/...,
services/...) and is the SINGLE discoverable test suite for the whole
project -- full-coverage, all-scenario unit tests of business logic
(domain services, data access, etc.) as well as the observability
instrumentation tests that used to live under backend/tests/ (moved
here as tests/backend/core/background/ and
tests/backend/core/observability/ to keep one project-wide suite
instead of a separate component-local one).
"""
import os
from pathlib import Path

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider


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
    `backend/core/containers/infra_container.py` does `settings =
    Settings()` at MODULE IMPORT TIME and bakes settings.POSTGRES_URL/
    MONGO_URI/etc. straight into its provider definitions -- so
    whichever test module imports `backend.*` FIRST in this pytest
    process permanently decides what those connection strings are for
    the rest of the session; no later env-var change can undo it once
    that module is cached in sys.modules. This must run here, in the
    ROOT conftest.py, because pytest always imports an ancestor
    conftest.py before any test module or descendant conftest.py
    anywhere in the session, regardless of collection order -- doing
    it only in tests/integration/conftest.py used to work when running
    that directory alone, but silently broke when an unrelated
    tests/unit/... module happened to import backend.* first during
    collection of the FULL `tests/` suite.

    Tests point at the DEDICATED test stack (docker-compose.test.yml:
    mongodb-test/postgres-test/redis-test on ports 27018/5433/6380,
    credentials from .env.test), not the shared dev stack in the real
    `.env`. The dev stack's Mongo/Postgres volumes predate some .env
    password rotations, so they can silently hold a stale root
    password that no longer matches the current .env -- confirmed
    directly (AuthenticationFailed even though the container's own env
    var was byte-identical to .env). A dedicated, never-shared test
    volume has no history to drift from. Run
    `docker compose -f docker-compose.test.yml up -d` (or
    `make test-up`) before running tests that need live infra.
    """
    repo_root = Path(__file__).resolve().parent.parent
    test_env = _load_dotenv(repo_root / ".env.test")
    real_env = _load_dotenv(repo_root / ".env")
    if not test_env:
        return

    mongo_user = test_env.get("MONGO_INITDB_ROOT_USERNAME", "testadmin")
    mongo_password = test_env.get("MONGO_INITDB_ROOT_PASSWORD", "")
    mongo_db = test_env.get("MONGO_DB_NAME", "intilaq_test_db")
    postgres_user = test_env.get("POSTGRES_USER", "testadmin")
    postgres_password = test_env.get("POSTGRES_PASSWORD", "")
    postgres_db = test_env.get("POSTGRES_DB", "intilaq_test_db")

    test_stack_overrides = {
        "MONGO_URI": (
            f"mongodb://{mongo_user}:{mongo_password}@localhost:27018/"
            "?authSource=admin&replicaSet=rs0&directConnection=true"
        ),
        "MONGO_DB_NAME": mongo_db,
        "MONGO_INITDB_ROOT_USERNAME": mongo_user,
        "MONGO_INITDB_ROOT_PASSWORD": mongo_password,
        "REDIS_URL": "redis://localhost:6380",
        "POSTGRES_USER": postgres_user,
        "POSTGRES_PASSWORD": postgres_password,
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": "5433",
        "POSTGRES_DB": postgres_db,
        "POSTGRES_URL": (
            f"postgresql+asyncpg://{postgres_user}:{postgres_password}"
            f"@localhost:5433/{postgres_db}"
        ),
    }

    # Everything ELSE Settings needs (SMTP, SECRET_KEY, OTel endpoint,
    # service name, ...) doesn't touch live infra, so the real .env's
    # values are fine as-is here -- only the three DB/cache connection
    # strings above come from the dedicated test stack instead.
    for key, value in real_env.items():
        os.environ.setdefault(key, value)
    for key, value in test_stack_overrides.items():
        os.environ[key] = value


_point_tests_at_the_dedicated_test_stack()


@pytest.fixture(scope="session", autouse=True)
def _configure_real_tracer_provider():
    """
    Without a configured SDK TracerProvider, every `tracer.start_as_current_span`
    call in the codebase yields a no-op `NonRecordingSpan`, which has no
    `.attributes`. Several services (e.g. cv_download_service.py) read
    `span.attributes.get(...)` inside their `except` blocks, which then
    raises AttributeError and MASKS the real exception under test.
    Installing a real (but exporter-less) TracerProvider makes spans
    recording, so `.attributes` exists and the intended exception surfaces.
    """
    trace.set_tracer_provider(TracerProvider())
