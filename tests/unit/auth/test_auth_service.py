"""
Full-scenario unit tests for AuthService
(backend/domain_services/auth_services/auth_service.py).

Unit under test: AuthService.login / logout / refresh_token.
Collaborators (db, user_repo, token_service, refresh_token_service) are
faked so each test exercises exactly one business branch of the real
class/method. verify_password is patched so login scenarios don't depend
on real bcrypt hashing.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest

from backend.domain_services.auth_services.auth_service import AuthService

MODULE = "backend.domain_services.auth_services.auth_service"


def body(response):
    return json.loads(response.body)


def make_request(**kwargs):
    return SimpleNamespace(**kwargs)


@pytest.fixture
def db():
    return AsyncMock()


@pytest.fixture
def user_repo():
    repo = AsyncMock()
    repo.get_user_by_email = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def token_service():
    service = MagicMock()
    service.create_access_token = MagicMock(return_value="access-token")
    service.create_refresh_token = MagicMock(return_value="refresh-token")
    return service


@pytest.fixture
def refresh_token_service():
    service = MagicMock()
    service.decode_refresh_token = MagicMock(return_value={"user_id": "user-1"})
    service.store_refresh_token = AsyncMock()
    service.get_stored_refresh_token = AsyncMock(return_value=None)
    service.delete_refresh_token = AsyncMock()
    return service


@pytest.fixture
def auth_service(db, user_repo, token_service, refresh_token_service):
    return AuthService(
        db=db,
        user_repo=user_repo,
        token_service=token_service,
        refresh_token_service=refresh_token_service,
    )


class LoginTests:
    """AuthService.login scenarios."""

    async def test_rejects_unknown_email(self, auth_service, user_repo, token_service):
        user_repo.get_user_by_email.return_value = None
        request = make_request(email="ghost@example.com", password="whatever")

        response = await auth_service.login(request, MagicMock())

        assert response.status_code == 401
        assert body(response)["error"] == "Invalid email or password"
        token_service.create_access_token.assert_not_called()

    async def test_rejects_wrong_password(self, auth_service, user_repo, token_service):
        user_repo.get_user_by_email.return_value = SimpleNamespace(
            id=1, hashed_password="hash", is_verified=True
        )
        request = make_request(email="alice@example.com", password="wrong")

        with patch(f"{MODULE}.verify_password", return_value=False):
            response = await auth_service.login(request, MagicMock())

        assert response.status_code == 401
        token_service.create_access_token.assert_not_called()

    async def test_rejects_unverified_account(self, auth_service, user_repo, token_service):
        user_repo.get_user_by_email.return_value = SimpleNamespace(
            id=1, hashed_password="hash", is_verified=False
        )
        request = make_request(email="alice@example.com", password="correct")

        with patch(f"{MODULE}.verify_password", return_value=True):
            response = await auth_service.login(request, MagicMock())

        assert response.status_code == 403
        token_service.create_access_token.assert_not_called()

    async def test_login_success_issues_tokens_and_sets_cookies(
        self, auth_service, user_repo, token_service, refresh_token_service
    ):
        user_repo.get_user_by_email.return_value = SimpleNamespace(
            id=42, hashed_password="hash", is_verified=True
        )
        request = make_request(email="alice@example.com", password="correct")

        with patch(f"{MODULE}.verify_password", return_value=True):
            response = await auth_service.login(request, MagicMock())

        assert response.status_code == 200
        token_service.create_access_token.assert_called_once_with(
            "42", role="regular_user"
        )
        token_service.create_refresh_token.assert_called_once_with("42")
        refresh_token_service.store_refresh_token.assert_called_once_with(
            "42", "refresh-token"
        )

        # Response is a real Starlette JSONResponse: verify cookies via headers.
        cookie_headers = response.headers.getlist("set-cookie")
        assert any("access_token=access-token" in h for h in cookie_headers)
        assert any("refresh_token=refresh-token" in h for h in cookie_headers)


class LogoutTests:
    """AuthService.logout scenarios."""

    async def test_rejects_missing_refresh_token_cookie(self, auth_service):
        request = make_request(cookies={})
        response_obj = MagicMock()

        response = await auth_service.logout(request, response_obj)

        assert response.status_code == 401
        assert body(response)["error"] == "No refresh token found"
        response_obj.delete_cookie.assert_not_called()

    async def test_rejects_expired_token(self, auth_service, refresh_token_service):
        refresh_token_service.decode_refresh_token.side_effect = (
            jwt.ExpiredSignatureError()
        )
        request = make_request(cookies={"refresh_token": "expired-tok"})

        response = await auth_service.logout(request, MagicMock())

        assert response.status_code == 401
        assert body(response)["error"] == "Token expired"

    async def test_rejects_invalid_token(self, auth_service, refresh_token_service):
        refresh_token_service.decode_refresh_token.side_effect = (
            jwt.InvalidTokenError()
        )
        request = make_request(cookies={"refresh_token": "garbage"})

        response = await auth_service.logout(request, MagicMock())

        assert response.status_code == 401
        assert body(response)["error"] == "Invalid token"

    async def test_rejects_mismatched_stored_token(
        self, auth_service, refresh_token_service
    ):
        refresh_token_service.decode_refresh_token.return_value = {
            "user_id": "user-1"
        }
        refresh_token_service.get_stored_refresh_token.return_value = (
            "a-different-token"
        )
        request = make_request(cookies={"refresh_token": "my-token"})

        response = await auth_service.logout(request, MagicMock())

        assert response.status_code == 401
        assert body(response)["error"] == "Invalid refresh token"
        refresh_token_service.delete_refresh_token.assert_not_called()

    async def test_logout_success_deletes_token_and_cookies(
        self, auth_service, refresh_token_service
    ):
        refresh_token_service.decode_refresh_token.return_value = {
            "user_id": "user-1"
        }
        refresh_token_service.get_stored_refresh_token.return_value = "my-token"
        request = make_request(cookies={"refresh_token": "my-token"})
        response_obj = MagicMock()

        response = await auth_service.logout(request, response_obj)

        refresh_token_service.delete_refresh_token.assert_called_once_with(
            "user-1"
        )
        response_obj.delete_cookie.assert_any_call("access_token", path="/")
        response_obj.delete_cookie.assert_any_call("refresh_token", path="/")
        assert response.status_code == 200


class RefreshTokenTests:
    """AuthService.refresh_token scenarios."""

    async def test_rejects_missing_refresh_token_cookie(self, auth_service):
        request = make_request(cookies={})
        response_obj = MagicMock()

        response = await auth_service.refresh_token(request, response_obj)

        assert response.status_code == 401
        assert body(response)["error"] == "No token found"
        response_obj.set_cookie.assert_not_called()

    async def test_rejects_expired_token(self, auth_service, refresh_token_service):
        refresh_token_service.decode_refresh_token.side_effect = (
            jwt.ExpiredSignatureError()
        )
        request = make_request(cookies={"refresh_token": "expired-tok"})

        response = await auth_service.refresh_token(request, MagicMock())

        assert response.status_code == 401
        assert body(response)["error"] == "Token expired"

    async def test_rejects_invalid_token(self, auth_service, refresh_token_service):
        refresh_token_service.decode_refresh_token.side_effect = (
            jwt.InvalidTokenError()
        )
        request = make_request(cookies={"refresh_token": "garbage"})

        response = await auth_service.refresh_token(request, MagicMock())

        assert response.status_code == 401
        assert body(response)["error"] == "Invalid token"

    async def test_rejects_mismatched_stored_token(
        self, auth_service, refresh_token_service
    ):
        refresh_token_service.decode_refresh_token.return_value = {
            "user_id": "user-1"
        }
        refresh_token_service.get_stored_refresh_token.return_value = (
            "a-different-token"
        )
        request = make_request(cookies={"refresh_token": "my-token"})
        response_obj = MagicMock()

        response = await auth_service.refresh_token(request, response_obj)

        assert response.status_code == 401
        assert body(response)["error"] == "Invalid refresh token"
        response_obj.set_cookie.assert_not_called()

    async def test_refresh_success_issues_new_access_token_cookie(
        self, auth_service, token_service, refresh_token_service
    ):
        refresh_token_service.decode_refresh_token.return_value = {
            "user_id": "user-1"
        }
        refresh_token_service.get_stored_refresh_token.return_value = "my-token"
        request = make_request(cookies={"refresh_token": "my-token"})
        response_obj = MagicMock()

        response = await auth_service.refresh_token(request, response_obj)

        token_service.create_access_token.assert_called_once_with(
            user_id="user-1", role="regular_user"
        )
        response_obj.set_cookie.assert_called_once_with(
            "access_token",
            "access-token",
            httponly=True,
            samesite="Lax",
            max_age=900,
            secure=False,
            path="/",
        )
        assert response.status_code == 200
