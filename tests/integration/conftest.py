"""
Integration test infrastructure.

PRECONDITION: the project's DEDICATED TEST database stack (not the dev
stack) must already be running:

    docker compose -f docker-compose.test.yml up -d

This is a separate, isolated set of Mongo/Postgres/Redis containers on
non-default ports (27018/5433/6380) with their own throwaway volumes
and credentials (.env.test) -- these tests do NOT touch the shared dev
stack's containers/volumes. That separation matters: the dev stack's
volumes predate some `.env` password rotations, so they can silently
hold a stale root password that no longer matches the current `.env`
(confirmed directly: AuthenticationFailed even though the container's
own env var was byte-identical to `.env`). A dedicated, never-shared
test volume has no history to drift from. If a required service isn't
reachable, the whole session is skipped with a clear message instead
of failing with a confusing connection error per test.

The connection strings (test-stack ports/credentials, not the dev
stack's) are set up in the ROOT `tests/conftest.py` (not here), because
that's the only place guaranteed to import before every test module
regardless of collection order -- doing it only here used to work when
running `pytest tests/integration/` alone, but silently broke when an
unrelated tests/unit/... module happened to import backend.* first
during collection of the full `pytest tests/` suite.
"""
import asyncio
import socket

import pytest
import pytest_asyncio

_REQUIRED_PORTS = {
    "mongodb-test": 27018,
    "redis-test": 6380,
    "postgres-test": 5433,
}


def _port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


@pytest.fixture(scope="session", autouse=True)
def _require_live_infra():
    missing = [
        name for name, port in _REQUIRED_PORTS.items()
        if not _port_open("localhost", port)
    ]
    if missing:
        pytest.skip(
            "Integration tests need live docker services on localhost: "
            f"{', '.join(missing)}. Run `docker compose up -d mongodb "
            "mongodb-init redis postgres` (or `make up`) first."
        )


@pytest_asyncio.fixture
async def container():
    """
    The real dependency-injector ApplicationContainer, wired against the
    live docker-compose services (via the localhost-rewritten env vars
    installed above) -- same container the real app uses, just pointed at
    host-mapped ports instead of the docker-network hostnames.

    Function-scoped (not session-scoped) on purpose: pytest-asyncio gives
    each test function its own event loop by default, and async resources
    (Motor/redis-py clients) created on one loop break when reused from a
    different test's loop ("Future attached to a different loop"). Real
    connection setup here is cheap enough per test to not worry about.
    """
    from backend.core.bootstrap.di_setup import make_container

    app_container = make_container()
    await app_container.init_resources()
    try:
        yield app_container
    finally:
        await app_container.shutdown_resources()
        # `sqlalchemy_engine` is a providers.Singleton, not a
        # providers.Resource -- shutdown_resources() never disposes it.
        # Each function-scoped container here creates a brand-new
        # asyncpg connection pool (default pool_size=5 + max_overflow=10
        # = up to 15 real connections) that otherwise leaks for the rest
        # of the process, and across hundreds of tests this exhausts
        # Postgres's max_connections (confirmed: combined suite runs
        # started failing with pool-checkout errors once enough
        # Postgres-touching integration tests had run). Dispose it
        # explicitly here instead of relying on GC timing.
        await app_container.infra.sqlalchemy_engine().dispose()


@pytest_asyncio.fixture
async def mongo_client(container):
    return container.infra.mongo_client()


@pytest_asyncio.fixture
async def redis_client(container):
    return container.infra.redis_client()


@pytest_asyncio.fixture
async def sqlalchemy_engine(container):
    return container.infra.sqlalchemy_engine()


@pytest_asyncio.fixture
async def db_session(container):
    session_factory = container.infra.async_session_factory()
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def app():
    """
    The real FastAPI app (real routers, real middleware, real DI), with
    its lifespan driven explicitly via asgi-lifespan so startup/shutdown
    (DB resource init, background scheduler tasks) run exactly as they
    would in production, pointed at the live docker-compose services.
    """
    from asgi_lifespan import LifespanManager

    from backend.core.bootstrap.app_factory import create_app

    fastapi_app = create_app()
    async with LifespanManager(fastapi_app, startup_timeout=30, shutdown_timeout=30):
        yield fastapi_app

    # Same leaked-connection-pool issue as the `container` fixture above
    # (create_app() -> make_container() makes its own fresh
    # sqlalchemy_engine Singleton that shutdown_resources() never
    # disposes) -- dispose it explicitly after the app's own lifespan
    # shutdown has run.
    await fastapi_app.state.container.infra.sqlalchemy_engine().dispose()


@pytest_asyncio.fixture
async def client(app):
    from httpx import ASGITransport, AsyncClient

    transport = ASGITransport(app=app)
    # "https://" (not "http://") on purpose: AuthService.login() sets
    # access_token/refresh_token cookies with secure=True. httpx's real
    # cookie jar enforces RFC 6265's Secure attribute like a real
    # browser would -- a Secure cookie set over a request it treats as
    # http:// is silently NOT attached to later requests on the same
    # client, which looks exactly like an auth bug (silent 401) but
    # isn't one; it's a side effect of the fake scheme ASGITransport
    # needs. No real network call happens either way.
    async with AsyncClient(transport=transport, base_url="https://test") as http_client:
        yield http_client
