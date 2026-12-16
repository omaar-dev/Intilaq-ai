"""
Full-scenario unit tests for CVHeaderService
(backend/domain_services/cv_services/cv_header_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_header_service import CVHeaderService
from backend.schemas.cv_schema import HeaderRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def service(header_repo):
    return CVHeaderService(db=AsyncMock(), header_repo=header_repo)


def header_request():
    return HeaderRequest(
        full_name="Alice Example",
        job_title="Backend Engineer",
        email="alice@example.com",
        phone_number="123456",
        address="Algiers",
        linkedin_profile=None,
        github_profile=None,
        years_of_experience=3,
    )


class CreateHeaderTests:
    async def test_rejects_when_header_already_exists(self, service, header_repo):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=1)

        response = await service.create_header(
            request=header_request(), user_id=7
        )

        assert response.status_code == 400
        header_repo.create.assert_not_called()

    async def test_creates_header_when_none_exists(self, service, header_repo):
        header_repo.get_by_user_id.return_value = None

        async def fake_create(header):
            header.id = 10
            return header

        header_repo.create.side_effect = fake_create

        response = await service.create_header(
            request=header_request(), user_id=7
        )

        assert response.status_code == 201
        header_repo.create.assert_called_once()
        created_header = header_repo.create.call_args.args[0]
        assert created_header.user_id == 7
        assert created_header.full_name == "Alice Example"
        assert created_header.email == "alice@example.com"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create_header(request=header_request(), user_id=7)
