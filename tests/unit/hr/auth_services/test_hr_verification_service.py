"""
Full-scenario unit tests for HRVerificationService
(backend/domain_services/hr_services/auth_services/hr_verification_service.py).
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.hr_services.auth_services.hr_verification_service import (
    HRVerificationService,
)


def body(response):
    return json.loads(response.body)


@pytest.fixture
def hr_repo():
    repo = AsyncMock()
    repo.get_email_by_code = AsyncMock(return_value=None)
    repo.verify_reset_code = AsyncMock(return_value=False)
    repo.update_verification_status = AsyncMock()
    repo.get_by_email = AsyncMock(return_value=None)
    repo.save_reset_code = AsyncMock()
    return repo


@pytest.fixture
def email_event_publisher():
    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    return publisher


@pytest.fixture
def service(hr_repo, email_event_publisher):
    return HRVerificationService(
        db=AsyncMock(), hr_repo=hr_repo, email_event_publisher=email_event_publisher
    )


class VerifyCodeTests:
    async def test_rejects_unknown_code(self, service, hr_repo):
        hr_repo.get_email_by_code.return_value = None

        response = await service.verify_code("000000")

        assert response.status_code == 400
        assert body(response)["error"] == "Invalid or expired verification code"
        hr_repo.update_verification_status.assert_not_called()

    async def test_rejects_invalid_code(self, service, hr_repo):
        hr_repo.get_email_by_code.return_value = "hr@acme.com"
        hr_repo.verify_reset_code.return_value = False

        response = await service.verify_code("000000")

        assert response.status_code == 400
        hr_repo.update_verification_status.assert_not_called()

    async def test_verifies_account_on_valid_code(self, service, hr_repo):
        hr_repo.get_email_by_code.return_value = "hr@acme.com"
        hr_repo.verify_reset_code.return_value = True

        response = await service.verify_code("123456")

        assert response.status_code == 200
        hr_repo.update_verification_status.assert_called_once_with("hr@acme.com")

    async def test_returns_generic_500_on_unexpected_error(self, service, hr_repo):
        hr_repo.get_email_by_code.side_effect = RuntimeError("db unavailable")

        response = await service.verify_code("123456")

        assert response.status_code == 500
        assert body(response)["error"] == "An internal error occurred"


class ResendCodeTests:
    async def test_rejects_unknown_account(self, service, hr_repo):
        hr_repo.get_by_email.return_value = None

        response = await service.resend_code("ghost@acme.com")

        assert response.status_code == 404
        assert body(response)["error"] == "HR user not found"
        hr_repo.save_reset_code.assert_not_called()

    async def test_rejects_already_verified_account(self, service, hr_repo):
        hr_repo.get_by_email.return_value = SimpleNamespace(is_verified=True)

        response = await service.resend_code("hr@acme.com")

        assert response.status_code == 400
        assert body(response)["error"] == "Account already verified"
        hr_repo.save_reset_code.assert_not_called()

    async def test_resends_code_and_publishes_event(
        self, service, hr_repo, email_event_publisher
    ):
        hr_repo.get_by_email.return_value = SimpleNamespace(is_verified=False)

        response = await service.resend_code("hr@acme.com")

        assert response.status_code == 200
        hr_repo.save_reset_code.assert_called_once()
        assert hr_repo.save_reset_code.call_args.args[0] == "hr@acme.com"
        email_event_publisher.publish.assert_called_once()
        published_event = email_event_publisher.publish.call_args.args[0]
        assert published_event.event_name == (
            "notification.email.hr_verification_code.resend"
        )

    async def test_resend_succeeds_even_if_event_publish_fails(
        self, service, hr_repo, email_event_publisher
    ):
        hr_repo.get_by_email.return_value = SimpleNamespace(is_verified=False)
        email_event_publisher.publish.side_effect = RuntimeError("broker down")

        response = await service.resend_code("hr@acme.com")

        assert response.status_code == 200

    async def test_returns_generic_500_on_unexpected_error(self, service, hr_repo):
        hr_repo.get_by_email.side_effect = RuntimeError("db unavailable")

        response = await service.resend_code("hr@acme.com")

        assert response.status_code == 500
        assert body(response)["error"] == "An internal error occurred"
