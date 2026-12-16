"""
Full-scenario unit tests for InterviewSessionHomeService
(backend/domain_services/home_services/interview_session_service.py).
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.home_services.interview_session_service import (
    InterviewSessionHomeService,
)


def data(response):
    return json.loads(response.body)["data"]


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.get_user_session = AsyncMock(
        return_value=SimpleNamespace(to_document=lambda: {"session_id": "s1"})
    )
    return repo


@pytest.fixture
def redis_repo():
    repo = AsyncMock()
    repo.get_user_session_ids = AsyncMock(return_value=["s1"])
    return repo


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_session = AsyncMock(
        return_value=SimpleNamespace(to_document=lambda: {"session_id": "s1"})
    )
    return v


@pytest.fixture
def service(repo_session_interview, redis_repo, validator):
    return InterviewSessionHomeService(
        repo_session_interview=repo_session_interview,
        redis_repo=redis_repo,
        validator=validator,
    )


class GetSessionsTests:
    async def test_returns_empty_list_when_user_has_no_session_ids(
        self, service, redis_repo, repo_session_interview
    ):
        redis_repo.get_user_session_ids.return_value = []

        response = await service.get_sessions(user_id="user-1")

        assert response.status_code == 200
        assert data(response)["sessions"] == []
        repo_session_interview.get_user_session.assert_not_called()

    async def test_returns_documents_for_every_resolved_session(self, service):
        response = await service.get_sessions(user_id="user-1")

        assert response.status_code == 200
        assert data(response)["sessions"] == [{"session_id": "s1"}]

    async def test_skips_session_ids_that_no_longer_resolve(
        self, service, redis_repo, repo_session_interview
    ):
        redis_repo.get_user_session_ids.return_value = ["s1", "stale-id"]
        repo_session_interview.get_user_session.side_effect = [
            SimpleNamespace(to_document=lambda: {"session_id": "s1"}),
            None,
        ]

        response = await service.get_sessions(user_id="user-1")

        assert response.status_code == 200
        assert data(response)["sessions"] == [{"session_id": "s1"}]

    async def test_returns_500_on_unexpected_error(
        self, service, redis_repo
    ):
        redis_repo.get_user_session_ids.side_effect = RuntimeError(
            "redis unavailable"
        )

        response = await service.get_sessions(user_id="user-1")

        assert response.status_code == 500


class GetSessionDetailsTests:
    async def test_returns_session_document_on_success(self, service):
        response = await service.get_session_details(
            session_id="s1", user_id="user-1"
        )

        assert response.status_code == 200
        assert data(response) == {"session_id": "s1"}

    async def test_returns_404_when_validator_rejects_the_session(
        self, service, validator
    ):
        validator.validate_and_sync_session.side_effect = ValueError(
            "Session not found."
        )

        response = await service.get_session_details(
            session_id="missing", user_id="user-1"
        )

        assert response.status_code == 404

    async def test_returns_500_on_unexpected_error(self, service, validator):
        validator.validate_and_sync_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.get_session_details(
            session_id="s1", user_id="user-1"
        )

        assert response.status_code == 500
