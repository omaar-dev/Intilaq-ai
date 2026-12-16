"""
Full-scenario unit tests for InterviewUserHomeService
(backend/domain_services/home_services/user_summary_service.py).

CONFIRMED PRODUCTION BUG: when no dashboard document exists yet for a
user, `get_summary()` does `summary = UserDashboardDto()` -- but
`UserDashboardDto.user_id` has no default, so this raises
`TypeError: missing 1 required positional argument: 'user_id'`. The
method's own `except Exception` swallows it into a generic 500
("Failed to retrieve interview dashboard."), so every brand-new user
with no interview history yet gets a 500 instead of an empty-state 200.
Captured below as `xfail(strict=True)`.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.home_services.user_summary_service import (
    InterviewUserHomeService,
)


def data(response):
    return json.loads(response.body)["data"]


@pytest.fixture
def repo_user_dashboard():
    repo = AsyncMock()
    repo.get_dashboard = AsyncMock(
        return_value=SimpleNamespace(
            user_id="user-1",
            total_interviews=4,
            total_questions=20,
            answered_questions=18,
            avg_score=8.5,
            accuracy=0.9,
        )
    )
    return repo


@pytest.fixture
def service(repo_user_dashboard):
    return InterviewUserHomeService(repo_user_dashboard=repo_user_dashboard)


class GetSummaryTests:
    async def test_returns_the_dashboard_summary_on_success(self, service):
        response = await service.get_summary(user_id="user-1")

        assert response.status_code == 200
        summary = data(response)
        assert summary["user_id"] == "user-1"
        assert summary["total_interviews"] == 4
        assert summary["avg_score"] == 8.5

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: get_summary() builds `UserDashboardDto()` with no "
            "arguments for a brand-new user with no dashboard yet, but "
            "`user_id` has no default on the dataclass -- raises TypeError, "
            "swallowed into a 500. Remove this xfail once the empty-state "
            "branch passes user_id (and other fields) explicitly."
        ),
    )
    async def test_returns_an_empty_dashboard_when_none_exists_yet(
        self, service, repo_user_dashboard
    ):
        repo_user_dashboard.get_dashboard.return_value = None

        response = await service.get_summary(user_id="new-user")

        assert response.status_code == 200
        assert data(response)["total_interviews"] == 0

    async def test_currently_returns_500_for_a_brand_new_user(
        self, service, repo_user_dashboard
    ):
        repo_user_dashboard.get_dashboard.return_value = None

        response = await service.get_summary(user_id="new-user")

        assert response.status_code == 500

    async def test_returns_500_on_unexpected_error(
        self, service, repo_user_dashboard
    ):
        repo_user_dashboard.get_dashboard.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.get_summary(user_id="user-1")

        assert response.status_code == 500
