"""
Full-scenario unit tests for CVExperienceService
(backend/domain_services/cv_services/cv_experience_service.py).
"""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_experience_service import (
    CVExperienceService,
)
from backend.schemas.cv_schema import ExperienceRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def experience_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=None)
    repo.update = AsyncMock()
    return repo


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.generate_experience = AsyncMock(return_value=["Did X", "Did Y"])
    return service


@pytest.fixture
def service(header_repo, experience_repo, gemini_service):
    return CVExperienceService(
        db=AsyncMock(),
        header_repo=header_repo,
        experience_repo=experience_repo,
        gemini_service=gemini_service,
    )


def experience_request():
    return ExperienceRequest(
        role="Backend Engineer",
        start_date=date(2020, 1, 1),
        end_date=None,
        company_name="ACME",
    )


class CreateExperienceTests:
    async def test_rejects_when_header_missing(
        self, service, experience_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(request=experience_request(), user_id=7)

        assert response.status_code == 404
        experience_repo.create.assert_not_called()

    async def test_creates_experience_for_existing_header(
        self, service, experience_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        experience_repo.create.return_value = SimpleNamespace(
            id=1,
            header_id=5,
            role="Backend Engineer",
            start_date=date(2020, 1, 1),
            end_date=None,
            company_name="ACME",
            description=None,
        )

        response = await service.create(request=experience_request(), user_id=7)

        assert response.status_code == 201
        created_payload = experience_repo.create.call_args.args[0]
        assert created_payload["header_id"] == 5
        assert created_payload["role"] == "Backend Engineer"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(request=experience_request(), user_id=7)


class GenerateSuggestionsTests:
    async def test_rejects_when_header_missing(
        self, service, header_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.generate_suggestions(
            user_id=7, experience_id=1
        )

        assert response.status_code == 404
        gemini_service.generate_experience.assert_not_called()

    async def test_rejects_when_experience_missing(
        self, service, header_repo, experience_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        experience_repo.get_by_id.return_value = None

        response = await service.generate_suggestions(
            user_id=7, experience_id=99
        )

        assert response.status_code == 403

    async def test_rejects_when_experience_belongs_to_other_header(
        self, service, header_repo, experience_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        experience_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=999, role="X", company_name="Y",
            start_date=date(2020, 1, 1), end_date=None,
        )

        response = await service.generate_suggestions(
            user_id=7, experience_id=1
        )

        assert response.status_code == 403

    async def test_generates_suggestions_for_owned_experience(
        self, service, header_repo, experience_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        experience_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=5, role="Backend Engineer", company_name="ACME",
            start_date=date(2020, 1, 1), end_date=None,
        )

        response = await service.generate_suggestions(
            user_id=7, experience_id=1
        )

        assert response.status_code == 200
        gemini_service.generate_experience.assert_called_once_with(
            role="Backend Engineer",
            company_name="ACME",
            start_date=date(2020, 1, 1),
            end_date=None,
        )


class SaveDescriptionTests:
    async def test_rejects_when_experience_missing(self, service, experience_repo):
        experience_repo.get_by_id.return_value = None

        response = await service.save_description(
            experience_id=1, description="new text", user_id=7
        )

        assert response.status_code == 404
        experience_repo.update.assert_not_called()

    async def test_rejects_when_experience_belongs_to_other_header(
        self, service, experience_repo, header_repo
    ):
        experience_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=999
        )
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)

        response = await service.save_description(
            experience_id=1, description="new text", user_id=7
        )

        assert response.status_code == 403
        experience_repo.update.assert_not_called()

    async def test_saves_description_for_owned_experience(
        self, service, experience_repo, header_repo
    ):
        experience_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=5
        )
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        experience_repo.update.return_value = SimpleNamespace(
            id=1, description="new text"
        )

        response = await service.save_description(
            experience_id=1, description="new text", user_id=7
        )

        assert response.status_code == 200
        experience_repo.update.assert_called_once_with(
            experience_repo.get_by_id.return_value, {"description": "new text"}
        )
