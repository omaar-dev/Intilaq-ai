"""
Full-scenario unit tests for RefreshTokenService
(backend/domain_services/token_services/refresh_token_service.py).

decode_refresh_token is a pure jwt wrapper tested with real jwt encode/
decode. store/get/delete wrap a Redis client, faked with AsyncMock.
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock

from backend.core.config import settings
from backend.domain_services.token_services.refresh_token_service import (
    RefreshTokenService,
)


@pytest.fixture
def redis_client():
    client = AsyncMock()
    client.setex = AsyncMock()
    client.get = AsyncMock(return_value=None)
    client.delete = AsyncMock(return_value=0)
    return client


@pytest.fixture
def service(redis_client):
    return RefreshTokenService(redis_client=redis_client)


def make_token(**overrides):
    payload = {
        "user_id": "user-1",
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
    }
    payload.update(overrides)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


class DecodeRefreshTokenTests:
    def test_decodes_a_valid_token(self, service):
        token = make_token()

        payload = service.decode_refresh_token(token)

        assert payload["user_id"] == "user-1"

    def test_rejects_expired_token(self, service):
        expired_token = jwt.encode(
            {
                "user_id": "user-1",
                "exp": datetime.now(timezone.utc) - timedelta(hours=1),
            },
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )

        with pytest.raises(HTTPException) as exc_info:
            service.decode_refresh_token(expired_token)

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Refresh Token has expired"

    def test_rejects_garbage_token(self, service):
        with pytest.raises(HTTPException) as exc_info:
            service.decode_refresh_token("not-a-real-token")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Invalid Refresh Token"

    def test_rejects_token_signed_with_wrong_secret(self, service):
        forged_token = jwt.encode(
            {"user_id": "user-1"},
            "a-completely-different-secret",
            algorithm=settings.ALGORITHM,
        )

        with pytest.raises(HTTPException) as exc_info:
            service.decode_refresh_token(forged_token)

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Invalid Refresh Token"


class StoreRefreshTokenTests:
    async def test_stores_token_under_user_scoped_key_with_seven_day_ttl(
        self, service, redis_client
    ):
        await service.store_refresh_token("user-1", "the-refresh-token")

        redis_client.setex.assert_called_once_with(
            "user:user-1:refresh_token",
            7 * 24 * 3600,
            "the-refresh-token",
        )

    async def test_propagates_redis_errors(self, service, redis_client):
        redis_client.setex.side_effect = RuntimeError("redis unavailable")

        with pytest.raises(RuntimeError):
            await service.store_refresh_token("user-1", "the-refresh-token")


class GetStoredRefreshTokenTests:
    async def test_returns_stored_token_when_present(self, service, redis_client):
        redis_client.get.return_value = "the-refresh-token"

        token = await service.get_stored_refresh_token("user-1")

        assert token == "the-refresh-token"
        redis_client.get.assert_called_once_with("user:user-1:refresh_token")

    async def test_returns_none_when_absent(self, service, redis_client):
        redis_client.get.return_value = None

        token = await service.get_stored_refresh_token("user-1")

        assert token is None

    async def test_propagates_redis_errors(self, service, redis_client):
        redis_client.get.side_effect = RuntimeError("redis unavailable")

        with pytest.raises(RuntimeError):
            await service.get_stored_refresh_token("user-1")


class DeleteRefreshTokenTests:
    async def test_deletes_user_scoped_key(self, service, redis_client):
        redis_client.delete.return_value = 1

        await service.delete_refresh_token("user-1")

        redis_client.delete.assert_called_once_with("user:user-1:refresh_token")

    async def test_does_not_raise_when_key_already_absent(
        self, service, redis_client
    ):
        redis_client.delete.return_value = 0

        await service.delete_refresh_token("user-1")  # should not raise

    async def test_propagates_redis_errors(self, service, redis_client):
        redis_client.delete.side_effect = RuntimeError("redis unavailable")

        with pytest.raises(RuntimeError):
            await service.delete_refresh_token("user-1")
