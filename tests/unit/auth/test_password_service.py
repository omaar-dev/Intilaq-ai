"""
Full-scenario unit tests for PasswordRecoveryService
(backend/domain_services/auth_services/password_service.py).

Unit under test: PasswordRecoveryService.forgot_password.
Collaborators (db, user_repo, email_event_publisher) are faked so each
test exercises exactly one business branch of the real method.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.auth_services.password_service import (
    PasswordRecoveryService,
)


def body(response):
    return json.loads(response.body)


def make_request(**kwargs):
    return SimpleNamespace(**kwargs)


@pytest.fixture
def db():
    session = AsyncMock()
    session.commit = AsyncMock()
    return session


@pytest.fixture
def user_repo():
    repo = AsyncMock()
    repo.get_user_by_email = AsyncMock(return_value=None)
    repo.save_reset_code = AsyncMock()
    return repo


@pytest.fixture
def email_event_publisher():
    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    return publisher


@pytest.fixture
def password_service(db, user_repo, email_event_publisher):
    return PasswordRecoveryService(
        db=db,
        user_repo=user_repo,
        email_event_publisher=email_event_publisher,
    )


class ForgotPasswordTests:
    """PasswordRecoveryService.forgot_password scenarios."""

    async def test_rejects_unknown_email(self, password_service, user_repo, db):
        user_repo.get_user_by_email.return_value = None
        request = make_request(email="ghost@example.com")

        response = await password_service.forgot_password(request)

        assert response.status_code == 404
        assert body(response)["error"] == "Email not found"
        user_repo.save_reset_code.assert_not_called()
        db.commit.assert_not_called()

    async def test_sends_reset_code_and_publishes_event(
        self, password_service, user_repo, db, email_event_publisher
    ):
        user_repo.get_user_by_email.return_value = SimpleNamespace(id=1)
        request = make_request(email="alice@example.com")

        response = await password_service.forgot_password(request)

        assert response.status_code == 200
        assert body(response)["data"]["message"] == "Reset code sent"
        user_repo.save_reset_code.assert_called_once()
        assert user_repo.save_reset_code.call_args.args[0] == "alice@example.com"
        db.commit.assert_called_once()
        email_event_publisher.publish.assert_called_once()
        published_event = email_event_publisher.publish.call_args.args[0]
        assert published_event.event_name == "notification.email.password_reset"
        assert published_event.payload["email"] == "alice@example.com"

    async def test_forgot_password_succeeds_even_if_event_publish_fails(
        self, password_service, user_repo, email_event_publisher
    ):
        user_repo.get_user_by_email.return_value = SimpleNamespace(id=1)
        email_event_publisher.publish.side_effect = RuntimeError("broker down")
        request = make_request(email="alice@example.com")

        response = await password_service.forgot_password(request)

        # Notification publishing is best-effort: the request must still succeed.
        assert response.status_code == 200

    async def test_generates_a_six_digit_numeric_code(
        self, password_service, user_repo
    ):
        user_repo.get_user_by_email.return_value = SimpleNamespace(id=1)
        request = make_request(email="alice@example.com")

        await password_service.forgot_password(request)

        code = user_repo.save_reset_code.call_args.args[1]
        assert code.isdigit()
        assert len(code) == 6
