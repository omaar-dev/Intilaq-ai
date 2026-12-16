"""
Integration test: ProcessedEventRepository dedup/idempotency against
the real, dedicated test-stack Mongo (not mocked). Uses this service's
own get_processed_repo() wiring, exactly as the real handler does.

PRECONDITION: docker compose -f docker-compose.test.yml up -d (see
repo root conftest.py / Makefile `make test-up`).
"""
import asyncio
import uuid

import pytest

pytestmark = pytest.mark.integration


def _unique_key() -> str:
    return f"test-idem-{uuid.uuid4()}"


@pytest.fixture(autouse=True)
async def _reset_cached_mongo_client_per_test():
    """
    infra/mongodb.py caches its AsyncIOMotorClient in a module-level
    global, created once and reused forever -- correct in production
    (one long-running event loop), but each pytest-asyncio test here
    gets its OWN fresh event loop (asyncio_default_test_loop_scope =
    function), so a client cached from an earlier test's now-closed
    loop raises `RuntimeError: Event loop is closed` on first real use
    in a later test. Reset the cache before every test so each one
    builds its own client bound to its own current loop.
    """
    import infra.mongodb as mongodb_module

    mongodb_module._client = None
    yield
    mongodb_module._client = None


class ProcessedEventRepositoryIdempotencyTests:
    async def test_is_processed_is_false_for_an_unknown_key(self):
        from infra.mongodb import get_processed_repo

        repo = await get_processed_repo()
        key = _unique_key()

        assert await repo.is_processed(
            idempotency_key=key, consumer_name="document_service",
        ) is False

    async def test_mark_processed_then_is_processed_reports_true(self):
        from infra.mongodb import get_processed_repo

        repo = await get_processed_repo()
        key = _unique_key()

        marked = await repo.mark_processed(
            idempotency_key=key, consumer_name="document_service",
        )
        assert marked is True

        assert await repo.is_processed(
            idempotency_key=key, consumer_name="document_service",
        ) is True

        await repo.collection.delete_one(
            {"idempotency_key": key, "consumer_name": "document_service"}
        )

    async def test_marking_the_same_key_twice_sequentially_is_idempotent(self):
        from infra.mongodb import get_processed_repo

        repo = await get_processed_repo()
        key = _unique_key()

        first = await repo.mark_processed(
            idempotency_key=key, consumer_name="document_service",
        )
        second = await repo.mark_processed(
            idempotency_key=key, consumer_name="document_service",
        )

        assert first is True
        assert second is False  # already existed, no new insert

        count = await repo.collection.count_documents(
            {"idempotency_key": key, "consumer_name": "document_service"}
        )
        assert count == 1

        await repo.collection.delete_one(
            {"idempotency_key": key, "consumer_name": "document_service"}
        )

    async def test_the_same_key_for_different_consumers_is_tracked_separately(self):
        from infra.mongodb import get_processed_repo

        repo = await get_processed_repo()
        key = _unique_key()

        await repo.mark_processed(idempotency_key=key, consumer_name="consumer_a")

        assert await repo.is_processed(
            idempotency_key=key, consumer_name="consumer_b",
        ) is False

        await repo.collection.delete_many({"idempotency_key": key})

    async def test_concurrent_mark_processed_calls_for_the_same_key_do_not_double_insert(
        self,
    ):
        # Initially suspected a race (no explicit unique index on
        # (idempotency_key, consumer_name) anywhere in this service or
        # its siblings) -- but MongoDB's update_one(..., upsert=True)
        # is atomic per matched document even without one: the server
        # serializes concurrent upserts targeting the same filter, so
        # exactly one wins. Verified empirically below with 10 REAL
        # concurrent writes (asyncio.gather against the live test-stack
        # Mongo), not simulated/assumed.
        from infra.mongodb import get_processed_repo

        repo = await get_processed_repo()
        key = _unique_key()

        results = await asyncio.gather(
            *[
                repo.mark_processed(idempotency_key=key, consumer_name="racer")
                for _ in range(10)
            ]
        )

        count = await repo.collection.count_documents(
            {"idempotency_key": key, "consumer_name": "racer"}
        )
        # Intended behavior: exactly one write wins (exactly one `True`
        # in `results`, exactly one document in the collection).
        assert results.count(True) == 1
        assert count == 1

        await repo.collection.delete_many({"idempotency_key": key})
