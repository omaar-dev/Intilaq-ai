"""
Full-scenario unit tests for CVAwardService
(backend/domain_services/cv_services/cv_award_service.py).
"""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_award_service import CVAwardService
from backend.schemas.cv_schema import AwardsRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def award_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def service(header_repo, award_repo):
    return CVAwardService(db=AsyncMock(), award_repo=award_repo, header_repo=header_repo)


def award_request():
    return AwardsRequest(
        award="Best Developer",
        organization="ACME Corp",
        start_date=date(2022, 1, 1),
        end_date=None,
    )


class CreateAwardTests:
    async def test_rejects_when_header_missing(self, service, award_repo, header_repo):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(user_id=7, request=award_request())

        assert response.status_code == 404
        award_repo.create.assert_not_called()

    async def test_creates_award_for_existing_header(
        self, service, award_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        award_repo.create.return_value = SimpleNamespace(
            id=1,
            award="Best Developer",
            organization="ACME Corp",
            start_date=date(2022, 1, 1),
            end_date=None,
            header_id=5,
        )

        response = await service.create(user_id=7, request=award_request())

        assert response.status_code == 201
        award_repo.create.assert_called_once()
        created_payload = award_repo.create.call_args.args[0]
        assert created_payload["header_id"] == 5
        assert created_payload["award"] == "Best Developer"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(user_id=7, request=award_request())
