"""
Full-scenario unit tests for TokenService
(backend/domain_services/token_services/token_service.py).

No collaborators to mock: this is a thin, pure wrapper around PyJWT using
the project's real settings.SECRET_KEY / settings.ALGORITHM (already
loaded from .env for every test in this suite, proven by auth_service
tests relying on settings too). Tokens are decoded back with real jwt to
assert on actual payload content/expiry, not on mocked jwt.encode calls.
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException

from backend.core.config import settings
from backend.domain_services.token_services.token_service import TokenService


@pytest.fixture
def service():
    return TokenService()


def decode_raw(token):
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


class CreateAccessTokenTests:
    def test_creates_token_with_user_id_and_role(self, service):
        token = service.create_access_token("user-1", role="regular_user")

        payload = decode_raw(token)
        assert payload["user_id"] == "user-1"
        assert payload["role"] == "regular_user"

    def test_defaults_to_fifteen_minute_expiration(self, service):
        token = service.create_access_token("user-1", role="regular_user")

        payload = decode_raw(token)
        assert payload["exp"] - payload["iat"] == 15 * 60

    def test_honors_custom_expiration_minutes(self, service):
        token = service.create_access_token(
            "user-1", role="admin", expiration_minutes=5
        )

        payload = decode_raw(token)
        assert payload["exp"] - payload["iat"] == 5 * 60
        assert payload["role"] == "admin"


class CreateRefreshTokenTests:
    def test_creates_token_with_user_id(self, service):
        token = service.create_refresh_token("user-1")

        payload = decode_raw(token)
        assert payload["user_id"] == "user-1"

    def test_defaults_to_seven_day_expiration(self, service):
        token = service.create_refresh_token("user-1")

        payload = decode_raw(token)
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        expected = datetime.now(timezone.utc) + timedelta(days=7)
        assert abs((exp - expected).total_seconds()) < 5

    def test_honors_custom_expiration_days(self, service):
        token = service.create_refresh_token("user-1", expiration_days=1)

        payload = decode_raw(token)
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        expected = datetime.now(timezone.utc) + timedelta(days=1)
        assert abs((exp - expected).total_seconds()) < 5


class DecodeAccessTokenTests:
    def test_decodes_a_valid_token(self, service):
        token = service.create_access_token("user-1", role="regular_user")

        payload = service.decode_access_token(token)

        assert payload["user_id"] == "user-1"
        assert payload["role"] == "regular_user"

    def test_rejects_expired_token(self, service):
        expired_token = jwt.encode(
            {
                "user_id": "user-1",
                "role": "regular_user",
                "iat": int(
                    (datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()
                ),
                "exp": int(
                    (datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()
                ),
            },
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )

        with pytest.raises(HTTPException) as exc_info:
            service.decode_access_token(expired_token)

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Token has expired"

    def test_rejects_garbage_token(self, service):
        with pytest.raises(HTTPException) as exc_info:
            service.decode_access_token("not-a-real-token")

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Invalid token"

    def test_rejects_token_signed_with_wrong_secret(self, service):
        forged_token = jwt.encode(
            {"user_id": "user-1", "role": "regular_user"},
            "a-completely-different-secret",
            algorithm=settings.ALGORITHM,
        )

        with pytest.raises(HTTPException) as exc_info:
            service.decode_access_token(forged_token)

        assert exc_info.value.status_code == 401
        assert exc_info.value.detail == "Invalid token"
