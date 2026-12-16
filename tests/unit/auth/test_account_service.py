"""
Full-scenario unit tests for AccountService
(backend/domain_services/auth_services/account_service.py).

Unit under test: AccountService.signup / verify_account / resend_verification_code.
Collaborators (db, user_repo, email_event_publisher) are faked so each test
exercises exactly one business branch of the real class/method.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from backend.domain_services.auth_services.account_service import AccountService


def body(response):
    """Decode the JSONResponse body produced by success_response/error_response."""
    return json.loads(response.body)


def make_request(**kwargs):
    return SimpleNamespace(**kwargs)


@pytest.fixture
def db():
    session = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


@pytest.fixture
def user_repo():
    repo = AsyncMock()
    repo.get_user_by_username = AsyncMock(return_value=None)
    repo.create_user = AsyncMock()
    repo.save_reset_code = AsyncMock()
    repo.get_email_by_code = AsyncMock(return_value=None)
    repo.verify_reset_code = AsyncMock(return_value=False)
    repo.get_user_by_email = AsyncMock(return_value=None)
    repo.update_verification_status = AsyncMock()
    return repo


@pytest.fixture
def email_event_publisher():
    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    return publisher


@pytest.fixture
def account_service(db, user_repo, email_event_publisher):
    return AccountService(
        db=db,
        user_repo=user_repo,
        email_event_publisher=email_event_publisher,
    )


class SignupTests:
    """AccountService.signup scenarios."""

    async def test_rejects_password_mismatch(self, account_service, user_repo):
        request = make_request(
            username="alice",
            password="secret123",
            confirm_password="different",
            email="alice@example.com",
        )

        response = await account_service.signup(request)

        assert response.status_code == 400
        assert body(response)["error"] == "Passwords do not match"
        user_repo.get_user_by_username.assert_not_called()
        user_repo.create_user.assert_not_called()

    async def test_rejects_existing_username(self, account_service, user_repo):
        user_repo.get_user_by_username.return_value = SimpleNamespace(id=1)
        request = make_request(
            username="alice",
            password="secret123",
            confirm_password="secret123",
            email="alice@example.com",
        )

        response = await account_service.signup(request)

        assert response.status_code == 400
        user_repo.create_user.assert_not_called()

    async def test_creates_user_and_publishes_verification_event(
        self, account_service, user_repo, db, email_event_publisher
    ):
        request = make_request(
            username="alice",
            password="secret123",
            confirm_password="secret123",
            email="alice@example.com",
        )

        response = await account_service.signup(request)

        assert response.status_code == 201
        user_repo.create_user.assert_called_once_with(
            "alice", "secret123", "alice@example.com"
        )
        user_repo.save_reset_code.assert_called_once()
        assert user_repo.save_reset_code.call_args.args[0] == "alice@example.com"
        db.commit.assert_called_once()
        email_event_publisher.publish.assert_called_once()
        published_event = email_event_publisher.publish.call_args.args[0]
        assert published_event.event_name == "notification.email.verification_code"
        assert published_event.payload["email"] == "alice@example.com"

    async def test_signup_succeeds_even_if_event_publish_fails(
        self, account_service, email_event_publisher
    ):
        email_event_publisher.publish.side_effect = RuntimeError("broker down")
        request = make_request(
            username="alice",
            password="secret123",
            confirm_password="secret123",
            email="alice@example.com",
        )

        response = await account_service.signup(request)

        # Notification publishing is best-effort: signup must still succeed.
        assert response.status_code == 201


class VerifyAccountTests:
    """AccountService.verify_account scenarios."""

    async def test_rejects_unknown_code(self, account_service, user_repo):
        user_repo.get_email_by_code.return_value = None
        request = make_request(code="000000", new_password=None)

        response = await account_service.verify_account(request)

        assert response.status_code == 400

    async def test_rejects_invalid_code(self, account_service, user_repo):
        user_repo.get_email_by_code.return_value = "alice@example.com"
        user_repo.verify_reset_code.return_value = False
        request = make_request(code="000000", new_password=None)

        response = await account_service.verify_account(request)

        assert response.status_code == 400

    async def test_rejects_when_user_missing(self, account_service, user_repo):
        user_repo.get_email_by_code.return_value = "alice@example.com"
        user_repo.verify_reset_code.return_value = True
        user_repo.get_user_by_email.return_value = None
        request = make_request(code="123456", new_password=None)

        response = await account_service.verify_account(request)

        assert response.status_code == 404

    async def test_resets_password_when_new_password_given(
        self, account_service, user_repo, db
    ):
        user = SimpleNamespace(hashed_password="old-hash")
        user_repo.get_email_by_code.return_value = "alice@example.com"
        user_repo.verify_reset_code.return_value = True
        user_repo.get_user_by_email.return_value = user
        request = make_request(code="123456", new_password="newsecret123")

        with patch(
            "backend.domain_services.auth_services.account_service.get_password_hash",
            return_value="new-hash",
        ) as hash_fn:
            response = await account_service.verify_account(request)

        hash_fn.assert_called_once_with("newsecret123")
        assert user.hashed_password == "new-hash"
        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(user)
        assert response.status_code == 200
        user_repo.update_verification_status.assert_not_called()

    async def test_verifies_account_when_no_new_password(
        self, account_service, user_repo
    ):
        user = SimpleNamespace(hashed_password="old-hash")
        user_repo.get_email_by_code.return_value = "alice@example.com"
        user_repo.verify_reset_code.return_value = True
        user_repo.get_user_by_email.return_value = user
        request = make_request(code="123456", new_password=None)

        response = await account_service.verify_account(request)

        assert response.status_code == 200
        user_repo.update_verification_status.assert_called_once_with(
            "alice@example.com"
        )


class ResendVerificationCodeTests:
    """AccountService.resend_verification_code scenarios."""

    async def test_rejects_unknown_email(self, account_service, user_repo):
        user_repo.get_user_by_email.return_value = None
        request = make_request(email="ghost@example.com")

        response = await account_service.resend_verification_code(request)

        assert response.status_code == 404
        user_repo.save_reset_code.assert_not_called()

    async def test_rejects_already_verified_user(self, account_service, user_repo):
        user_repo.get_user_by_email.return_value = SimpleNamespace(is_verified=True)
        request = make_request(email="alice@example.com")

        response = await account_service.resend_verification_code(request)

        assert response.status_code == 400
        user_repo.save_reset_code.assert_not_called()

    async def test_resends_code_and_publishes_event(
        self, account_service, user_repo, db, email_event_publisher
    ):
        user_repo.get_user_by_email.return_value = SimpleNamespace(is_verified=False)
        request = make_request(email="alice@example.com")

        response = await account_service.resend_verification_code(request)

        assert response.status_code == 200
        user_repo.save_reset_code.assert_called_once()
        assert user_repo.save_reset_code.call_args.args[0] == "alice@example.com"
        db.commit.assert_called_once()
        email_event_publisher.publish.assert_called_once()
        published_event = email_event_publisher.publish.call_args.args[0]
        assert published_event.payload["email"] == "alice@example.com"

    async def test_resend_succeeds_even_if_event_publish_fails(
        self, account_service, user_repo, email_event_publisher
    ):
        user_repo.get_user_by_email.return_value = SimpleNamespace(is_verified=False)
        email_event_publisher.publish.side_effect = RuntimeError("broker down")
        request = make_request(email="alice@example.com")

        response = await account_service.resend_verification_code(request)

        # Notification publishing is best-effort: resend must still succeed.
        assert response.status_code == 200
