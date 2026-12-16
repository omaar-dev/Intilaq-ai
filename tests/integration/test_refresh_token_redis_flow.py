"""
Integration test: RefreshTokenService store/get/delete against REAL
Redis, including real TTL expiry -- something a mocked redis.asyncio
client can never actually prove (a mock's .get() just returns whatever
you told it to, regardless of whether a real key would have expired).
"""
import asyncio
import uuid

import pytest

from backend.domain_services.token_services.refresh_token_service import (
    RefreshTokenService,
)


@pytest.fixture
def service(redis_client):
    return RefreshTokenService(redis_client=redis_client)


@pytest.fixture
def user_id():
    return f"integration-user-{uuid.uuid4()}"


class RefreshTokenRedisFlowTests:
    async def test_store_sets_a_real_one_week_ttl(
        self, service, redis_client, user_id
    ):
        await service.store_refresh_token(user_id, "token-value")

        try:
            ttl = await redis_client.ttl(f"user:{user_id}:refresh_token")
            # 7 days, allowing a little slack for test execution time.
            assert 604_700 <= ttl <= 604_800
        finally:
            await redis_client.delete(f"user:{user_id}:refresh_token")

    async def test_get_returns_the_token_that_was_actually_stored(
        self, service, redis_client, user_id
    ):
        await service.store_refresh_token(user_id, "token-value")

        try:
            stored = await service.get_stored_refresh_token(user_id)
            assert stored == "token-value"
        finally:
            await redis_client.delete(f"user:{user_id}:refresh_token")

    async def test_get_returns_none_for_a_user_with_no_token(
        self, service, user_id
    ):
        assert await service.get_stored_refresh_token(user_id) is None

    async def test_delete_removes_the_token_so_a_later_get_returns_none(
        self, service, user_id
    ):
        await service.store_refresh_token(user_id, "token-value")

        await service.delete_refresh_token(user_id)

        assert await service.get_stored_refresh_token(user_id) is None

    async def test_delete_of_a_nonexistent_token_does_not_raise(
        self, service, user_id
    ):
        # No prior store_refresh_token() call for this user_id.
        await service.delete_refresh_token(user_id)

    async def test_token_actually_disappears_after_real_redis_ttl_expiry(
        self, service, redis_client, user_id
    ):
        # store_refresh_token() always uses a fixed 7-day TTL in
        # production, which isn't practical to wait out in a test. This
        # writes the SAME key the service reads, via a short real TTL,
        # to prove get_stored_refresh_token() genuinely reflects real
        # Redis expiry rather than any mocked behavior.
        key = f"user:{user_id}:refresh_token"
        await redis_client.setex(key, 1, "short-lived-token")

        assert await service.get_stored_refresh_token(user_id) == (
            "short-lived-token"
        )

        await asyncio.sleep(1.5)

        assert await service.get_stored_refresh_token(user_id) is None
