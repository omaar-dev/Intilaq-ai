"""
Full-scenario unit tests for HRInvitationService
(backend/domain_services/hr_services/create_interview_services/hr_invitation_service.py).
"""
import json
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.domain_services.hr_services.create_interview_services.hr_invitation_service import (
    HRInvitationService,
)


def body(response):
    return json.loads(response.body)


class FakeTransaction:
    def __init__(self, session="fake-db-session"):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.fixture
def hr_invitation_repo():
    repo = AsyncMock()
    repo.get_interview_by_token = AsyncMock(
        return_value={
            "job_title": "Backend Engineer",
            "specific_date": "2024-06-01",
            "hr_id": 5,
        }
    )
    repo.update_interview_metadata = AsyncMock()
    return repo


@pytest.fixture
def hr_repo():
    repo = AsyncMock()
    repo.get_company_field_by_hr_id = AsyncMock(return_value="Software")
    return repo


@pytest.fixture
def event_outbox_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def mongo_transaction_manager():
    manager = MagicMock()
    manager.transaction = MagicMock(return_value=FakeTransaction())
    return manager


@pytest.fixture
def service(hr_invitation_repo, hr_repo, mongo_transaction_manager, event_outbox_repo):
    return HRInvitationService(
        hr_invitation_repo=hr_invitation_repo,
        hr_repo=hr_repo,
        mongo_transaction_manager=mongo_transaction_manager,
        event_outbox_repo=event_outbox_repo,
    )


class SendInvitationsTests:
    async def test_rejects_unknown_interview_token(
        self, service, hr_invitation_repo, event_outbox_repo
    ):
        hr_invitation_repo.get_interview_by_token.return_value = None

        response = await service.send_invitations(
            interview_token="token-1",
            emails=["alice@example.com"],
            email_description="You're invited!",
            interview_link="https://example.com/interview",
        )

        assert response.status_code == 404
        assert body(response)["error"] == "Interview not found."
        event_outbox_repo.create.assert_not_called()

    async def test_sends_invitations_with_normalized_emails_in_the_event(
        self, service, hr_invitation_repo, event_outbox_repo
    ):
        response = await service.send_invitations(
            interview_token="token-1",
            emails=["bob@example.com", "alice@example.com", "alice@example.com"],
            email_description="You're invited!",
            interview_link="https://example.com/interview",
        )

        assert response.status_code == 200
        published_event = event_outbox_repo.create.call_args.kwargs["event"]
        assert published_event.event_name == (
            "notification.email.interview_invitation"
        )
        # Deduped and sorted in the event, even though the raw list has a dup.
        assert published_event.payload["emails"] == [
            "alice@example.com",
            "bob@example.com",
        ]
        assert published_event.payload["job_title"] == "Backend Engineer"
        assert published_event.payload["company_field"] == "Software"
        assert published_event.payload["interview_date"] == datetime(
            2024, 6, 1
        ).isoformat()

    async def test_stores_raw_unnormalized_emails_in_interview_metadata(
        self, service, hr_invitation_repo
    ):
        raw_emails = ["bob@example.com", "alice@example.com", "alice@example.com"]

        await service.send_invitations(
            interview_token="token-1",
            emails=raw_emails,
            email_description="You're invited!",
            interview_link="https://example.com/interview",
        )

        hr_invitation_repo.update_interview_metadata.assert_called_once()
        call = hr_invitation_repo.update_interview_metadata.call_args
        # Metadata keeps the caller's original (non-deduped) email list,
        # unlike the outbox event payload which normalizes it.
        assert call.args[1]["candidate_emails"] == raw_emails

    async def test_falls_back_to_now_when_interview_date_is_unparseable(
        self, service, hr_invitation_repo
    ):
        hr_invitation_repo.get_interview_by_token.return_value = {
            "job_title": "Backend Engineer",
            "specific_date": "not-a-date",
            "hr_id": 5,
        }

        response = await service.send_invitations(
            interview_token="token-1",
            emails=["alice@example.com"],
            email_description="You're invited!",
            interview_link="https://example.com/interview",
        )

        # Must not raise despite the bad date -- falls back silently.
        assert response.status_code == 200

    async def test_falls_back_to_date_range_when_specific_date_missing(
        self, service, hr_invitation_repo, event_outbox_repo
    ):
        hr_invitation_repo.get_interview_by_token.return_value = {
            "job_title": "Backend Engineer",
            "date_range": "2024-07-01",
            "hr_id": 5,
        }

        await service.send_invitations(
            interview_token="token-1",
            emails=["alice@example.com"],
            email_description="You're invited!",
            interview_link="https://example.com/interview",
        )

        published_event = event_outbox_repo.create.call_args.kwargs["event"]
        assert published_event.payload["interview_date"] == datetime(
            2024, 7, 1
        ).isoformat()

    async def test_propagates_unexpected_errors(self, service, hr_invitation_repo):
        hr_invitation_repo.get_interview_by_token.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.send_invitations(
                interview_token="token-1",
                emails=["alice@example.com"],
                email_description="You're invited!",
                interview_link="https://example.com/interview",
            )
