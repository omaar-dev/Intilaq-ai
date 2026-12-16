"""
Full-scenario unit tests for InterviewValidatorService
(backend/domain_services/interview_services/validator_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.interview_services.validator_service import (
    InterviewValidatorService,
)


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.get_user_session = AsyncMock(return_value=SimpleNamespace(id="session-1"))
    return repo


@pytest.fixture
def repo_session():
    repo = AsyncMock()
    repo.get_user_session_ids = AsyncMock(return_value=[])
    repo.add_user_session_id = AsyncMock()
    repo.get_hr_interview_tokens = AsyncMock(return_value=[])
    repo.add_hr_interview_tokens = AsyncMock()
    return repo


@pytest.fixture
def repo_hr_session():
    repo = AsyncMock()
    repo.get_hr_session = AsyncMock(
        return_value=SimpleNamespace(interview_token="token-1")
    )
    return repo


@pytest.fixture
def service(repo_session_interview, repo_session, repo_hr_session):
    return InterviewValidatorService(
        repo_session_interview=repo_session_interview,
        repo_session=repo_session,
        repo_hr_session=repo_hr_session,
    )


class ValidateAndSyncSessionTests:
    async def test_adds_missing_session_reference_in_redis(
        self, service, repo_session, repo_session_interview
    ):
        repo_session.get_user_session_ids.return_value = ["other-session"]

        session = await service.validate_and_sync_session(
            session_id="session-1", user_id="user-1"
        )

        repo_session.add_user_session_id.assert_called_once_with(
            "user-1", "session-1"
        )
        assert session is repo_session_interview.get_user_session.return_value

    async def test_skips_redis_sync_when_already_tracked(
        self, service, repo_session
    ):
        repo_session.get_user_session_ids.return_value = ["session-1"]

        await service.validate_and_sync_session(
            session_id="session-1", user_id="user-1"
        )

        repo_session.add_user_session_id.assert_not_called()

    async def test_fetches_session_with_correct_kwargs(
        self, service, repo_session_interview
    ):
        await service.validate_and_sync_session(
            session_id="session-1", user_id="user-1"
        )

        repo_session_interview.get_user_session.assert_called_once_with(
            session_id="session-1", user_id="user-1"
        )


class ValidateAndSyncHrSessionTests:
    async def test_adds_missing_token_reference_in_redis(
        self, service, repo_session, repo_hr_session
    ):
        repo_session.get_hr_interview_tokens.return_value = ["other-token"]

        session = await service.validate_and_sync_hr_session(
            interview_token="token-1", hr_id=5
        )

        repo_session.add_hr_interview_tokens.assert_called_once_with(
            5, "token-1"
        )
        assert session is repo_hr_session.get_hr_session.return_value

    async def test_skips_redis_sync_when_already_tracked(
        self, service, repo_session
    ):
        repo_session.get_hr_interview_tokens.return_value = ["token-1"]

        await service.validate_and_sync_hr_session(
            interview_token="token-1", hr_id=5
        )

        repo_session.add_hr_interview_tokens.assert_not_called()


class ValidateJobDataTests:
    async def test_rejects_missing_job_title(self, service):
        with pytest.raises(ValueError, match="job_title is required"):
            await service.validate_job_data(SimpleNamespace(job_title=None))

    async def test_rejects_blank_job_title(self, service):
        with pytest.raises(ValueError, match="job_title is required"):
            await service.validate_job_data(SimpleNamespace(job_title="   "))

    async def test_accepts_a_valid_job_title(self, service):
        await service.validate_job_data(
            SimpleNamespace(job_title="Backend Engineer")
        )  # no raise
