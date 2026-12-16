"""
Full-scenario unit tests for HRInterviewDashboardService
(backend/domain_services/hr_services/hr_interview_dashboard_service.py).

get_interview_participants() uses the real parse_date_range /
compute_evaluation_status helpers (pure functions) rather than mocking
them, so the evaluation-status classification is genuinely exercised.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.hr_services.hr_interview_dashboard_service import (
    HRInterviewDashboardService,
)


def interview(
    token="token-1",
    hr_id=5,
    candidate_emails=None,
    job_title="Backend Engineer",
    date_range=None,
):
    return SimpleNamespace(
        interview_token=token,
        hr_id=hr_id,
        candidate_emails=candidate_emails or ["alice@example.com"],
        job_title=job_title,
        date_range=date_range,
    )


def client_session(user_email, review_status=None, login_time=None, username="Alice"):
    return SimpleNamespace(
        user_email=user_email,
        review_status=review_status,
        login_time=login_time,
        username=username,
    )


@pytest.fixture
def repo_hr_session():
    repo = AsyncMock()
    repo.get_sessions_by_hr = AsyncMock(return_value=[])
    repo.get_hr_session = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def repo_client_session():
    repo = AsyncMock()
    repo.get_sessions_by_interview = AsyncMock(return_value=[])
    repo.get_sessions_by_interview_token = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def service(repo_hr_session, repo_client_session):
    return HRInterviewDashboardService(
        repo_hr_session=repo_hr_session, repo_client_session=repo_client_session
    )


class GetDashboardTests:
    async def test_returns_empty_dashboard_when_no_interviews(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_sessions_by_hr.return_value = []

        result = await service.get_dashboard(hr_id=5)

        assert result == {"total_candidates": 0, "interviews": []}

    async def test_counts_pending_candidates_without_a_session(
        self, service, repo_hr_session, repo_client_session
    ):
        repo_hr_session.get_sessions_by_hr.return_value = [
            interview(candidate_emails=["alice@example.com", "bob@example.com"])
        ]
        repo_client_session.get_sessions_by_interview.return_value = [
            client_session("alice@example.com", review_status="accepted"),
            # bob has no session at all -> counted as pending.
        ]

        result = await service.get_dashboard(hr_id=5)

        assert result["total_candidates"] == 2
        assert result["interviews"][0]["pending_candidates"] == 1

    async def test_counts_pending_status_as_pending(
        self, service, repo_hr_session, repo_client_session
    ):
        repo_hr_session.get_sessions_by_hr.return_value = [
            interview(candidate_emails=["alice@example.com"])
        ]
        repo_client_session.get_sessions_by_interview.return_value = [
            client_session("alice@example.com", review_status="pending"),
        ]

        result = await service.get_dashboard(hr_id=5)

        assert result["interviews"][0]["pending_candidates"] == 1

    async def test_aggregates_totals_across_multiple_interviews(
        self, service, repo_hr_session, repo_client_session
    ):
        repo_hr_session.get_sessions_by_hr.return_value = [
            interview(token="t1", candidate_emails=["a@example.com"]),
            interview(token="t2", candidate_emails=["b@example.com", "c@example.com"]),
        ]
        repo_client_session.get_sessions_by_interview.return_value = []

        result = await service.get_dashboard(hr_id=5)

        assert result["total_candidates"] == 3
        assert len(result["interviews"]) == 2

    async def test_propagates_unexpected_errors(self, service, repo_hr_session):
        repo_hr_session.get_sessions_by_hr.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.get_dashboard(hr_id=5)


class GetInterviewParticipantsTests:
    async def test_raises_when_interview_not_found_or_unauthorized(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_hr_session.return_value = None

        with pytest.raises(
            ValueError, match="Interview not found or unauthorized."
        ):
            await service.get_interview_participants(
                interview_token="token-1", hr_id=5
            )

    async def test_marks_candidate_without_session_as_missed_after_window(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_hr_session.return_value = interview(
            date_range="2020-01-01 to 2020-01-02"
        )

        result = await service.get_interview_participants(
            interview_token="token-1", hr_id=5
        )

        participant = result["participants"][0]
        assert participant["user_name"] is None
        assert participant["review_status"] == "pending"
        assert participant["evaluation_status"] == "Missed"

    async def test_marks_candidate_without_session_as_pending_before_window_ends(
        self, service, repo_hr_session
    ):
        far_future = (
            datetime.now(timezone.utc) + timedelta(days=365)
        ).strftime("%Y-%m-%d")
        repo_hr_session.get_hr_session.return_value = interview(
            date_range=f"2020-01-01 to {far_future}"
        )

        result = await service.get_interview_participants(
            interview_token="token-1", hr_id=5
        )

        assert result["participants"][0]["evaluation_status"] == "Pending"

    async def test_marks_reviewed_candidate_as_reviewed(
        self, service, repo_hr_session, repo_client_session
    ):
        repo_hr_session.get_hr_session.return_value = interview(
            date_range="2020-01-01 to 2020-01-02"
        )
        repo_client_session.get_sessions_by_interview_token.return_value = [
            client_session("alice@example.com", review_status="accepted")
        ]

        result = await service.get_interview_participants(
            interview_token="token-1", hr_id=5
        )

        participant = result["participants"][0]
        assert participant["review_status"] == "accepted"
        assert participant["evaluation_status"] == "Reviewed"
        assert participant["user_name"] == "Alice"

    async def test_propagates_unexpected_errors(self, service, repo_hr_session):
        repo_hr_session.get_hr_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.get_interview_participants(
                interview_token="token-1", hr_id=5
            )
