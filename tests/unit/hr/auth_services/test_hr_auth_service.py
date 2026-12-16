"""
Full-scenario unit tests for HRAuthService
(backend/domain_services/hr_services/auth_services/hr_auth_service.py).
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.domain_services.hr_services.auth_services.hr_auth_service import (
    HRAuthService,
)

MODULE = "backend.domain_services.hr_services.auth_services.hr_auth_service"


def body(response):
    return json.loads(response.body)


def make_request(business_email="hr@acme.com", password="correct"):
    return SimpleNamespace(business_email=business_email, password=password)


@pytest.fixture
def hr_repo():
    repo = AsyncMock()
    repo.get_by_email = AsyncMock(return_value=None)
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
    service.store_refresh_token = AsyncMock()
    return service


@pytest.fixture
def service(hr_repo, token_service, refresh_token_service):
    return HRAuthService(
        db=AsyncMock(),
        hr_repo=hr_repo,
        token_service=token_service,
        refresh_token_service=refresh_token_service,
    )


class LoginTests:
    async def test_rejects_unknown_email(self, service, hr_repo, token_service):
        hr_repo.get_by_email.return_value = None

        response = await service.login(make_request(), MagicMock())

        assert response.status_code == 401
        token_service.create_access_token.assert_not_called()

    async def test_rejects_wrong_password(self, service, hr_repo, token_service):
        hr_repo.get_by_email.return_value = SimpleNamespace(
            id=1, hashed_password="hash", is_verified=True
        )

        with patch(f"{MODULE}.verify_password", return_value=False):
            response = await service.login(make_request(), MagicMock())

        assert response.status_code == 401
        token_service.create_access_token.assert_not_called()

    async def test_rejects_unverified_account(self, service, hr_repo, token_service):
        hr_repo.get_by_email.return_value = SimpleNamespace(
            id=1, hashed_password="hash", is_verified=False
        )

        with patch(f"{MODULE}.verify_password", return_value=True):
            response = await service.login(make_request(), MagicMock())

        assert response.status_code == 403
        token_service.create_access_token.assert_not_called()

    async def test_login_success_issues_tokens_and_sets_cookies(
        self, service, hr_repo, token_service, refresh_token_service
    ):
        hr_repo.get_by_email.return_value = SimpleNamespace(
            id=42, hashed_password="hash", is_verified=True
        )

        with patch(f"{MODULE}.verify_password", return_value=True):
            response = await service.login(make_request(), MagicMock())

        assert response.status_code == 200
        token_service.create_access_token.assert_called_once_with(
            user_id="42", role="hr"
        )
        token_service.create_refresh_token.assert_called_once_with(user_id="42")
        refresh_token_service.store_refresh_token.assert_called_once_with(
            "42", "refresh-token"
        )

        cookie_headers = response.headers.getlist("set-cookie")
        assert any("access_token=access-token" in h for h in cookie_headers)
        assert any("refresh_token=refresh-token" in h for h in cookie_headers)

    async def test_returns_generic_500_on_unexpected_error(
        self, service, hr_repo
    ):
        hr_repo.get_by_email.side_effect = RuntimeError("db unavailable")

        response = await service.login(make_request(), MagicMock())

        assert response.status_code == 500
        # Internal errors are not leaked to the HR login response.
        assert body(response)["error"] == "An internal error occurred"
