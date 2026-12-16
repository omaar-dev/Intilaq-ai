"""
Smoke test: document_service's real bootstrap() wiring against real
Mongo + Redis (no mocks). This is the cheapest possible proof that the
service can actually start in a fresh environment -- wrong .env field,
a renamed collection, a broken DI wiring order, etc. all show up here
immediately, before investing in deeper unit/integration tests.
"""
import pytest


pytestmark = pytest.mark.smoke


class BootstrapSmokeTests:
    async def test_bootstrap_wires_real_mongo_and_redis_successfully(self):
        from bootstrap import bootstrap

        wiring = await bootstrap()

        assert "document_handler" in wiring
        assert "stream" in wiring

    async def test_real_mongo_repositories_are_reachable(self):
        from infra.mongodb import get_document_repo, get_processed_repo, get_snapshot_repo

        # Each of these pings the real Mongo client internally via
        # get_mongo_client() -- if the connection string, auth, or
        # replica-set config were wrong, this raises here.
        snapshot_repo = await get_snapshot_repo()
        document_repo = await get_document_repo()
        processed_repo = await get_processed_repo()

        assert snapshot_repo is not None
        assert document_repo is not None
        assert processed_repo is not None

    async def test_real_redis_stream_group_is_created_idempotently(self):
        from infra.redis_client import get_redis
        from infra.stream_client import RedisStreamClient

        redis = await get_redis()
        stream = RedisStreamClient(redis)

        # Must not raise even if the group already exists from a
        # previous run (ensure_group() swallows BUSYGROUP) -- call it
        # twice in the same test to prove that directly.
        await stream.ensure_group()
        await stream.ensure_group()

        group_info = await redis.xinfo_groups(stream.stream)
        assert any(g["name"] == stream.group for g in group_info)
