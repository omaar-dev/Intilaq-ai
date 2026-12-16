"""
Full-scenario unit tests for HRRegisterService
(backend/domain_services/hr_services/auth_services/hr_register_service.py).
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.hr_services.auth_services.hr_register_service import (
    HRRegisterService,
)


def body(response):
    return json.loads(response.body)


def make_request(
    business_email="hr@acme.com", password="secret123", confirm_password="secret123"
):
    return SimpleNamespace(
        business_email=business_email,
        password=password,
        confirm_password=confirm_password,
    )


@pytest.fixture
def hr_repo():
    repo = AsyncMock()
    repo.get_by_email = AsyncMock(return_value=None)
    repo.create = AsyncMock()
    repo.save_reset_code = AsyncMock()
    return repo


@pytest.fixture
def email_event_publisher():
    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    return publisher


@pytest.fixture
def service(hr_repo, email_event_publisher):
    return HRRegisterService(
        db=AsyncMock(), hr_repo=hr_repo, email_event_publisher=email_event_publisher
    )


ELIGIBILITY_MESSAGE = (
    "If this email is eligible, you will receive a verification message."
)


class RegisterTests:
    async def test_rejects_password_mismatch(self, service, hr_repo):
        response = await service.register(
            make_request(confirm_password="different")
        )

        assert response.status_code == 400
        assert body(response)["error"] == ELIGIBILITY_MESSAGE
        hr_repo.get_by_email.assert_not_called()

    async def test_rejects_existing_email_with_the_same_generic_message(
        self, service, hr_repo
    ):
        hr_repo.get_by_email.return_value = SimpleNamespace(id=1)

        response = await service.register(make_request())

        assert response.status_code == 400
        # Deliberately the same message as the happy path -- prevents
        # email enumeration via response content.
        assert body(response)["error"] == ELIGIBILITY_MESSAGE
        hr_repo.create.assert_not_called()

    async def test_registers_and_publishes_verification_event(
        self, service, hr_repo, email_event_publisher
    ):
        response = await service.register(make_request())

        assert response.status_code == 201
        hr_repo.create.assert_called_once()
        hr_repo.save_reset_code.assert_called_once()
        assert hr_repo.save_reset_code.call_args.args[0] == "hr@acme.com"
        email_event_publisher.publish.assert_called_once()
        published_event = email_event_publisher.publish.call_args.args[0]
        assert (
            published_event.event_name
            == "notification.email.hr_verification_code"
        )
        assert published_event.payload["email"] == "hr@acme.com"

    async def test_registration_succeeds_even_if_event_publish_fails(
        self, service, email_event_publisher
    ):
        email_event_publisher.publish.side_effect = RuntimeError("broker down")

        response = await service.register(make_request())

        assert response.status_code == 201

    async def test_returns_generic_500_on_unexpected_error(self, service, hr_repo):
        hr_repo.create.side_effect = RuntimeError("db unavailable")

        response = await service.register(make_request())

        assert response.status_code == 500
        assert body(response)["error"] == "An internal error occurred"
