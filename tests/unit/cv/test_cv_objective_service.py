"""
Full-scenario unit tests for CVObjectiveService
(backend/domain_services/cv_services/cv_objective_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_objective_service import (
    CVObjectiveService,
)
from backend.schemas.cv_schema import ObjectiveSaveRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def objective_repo():
    repo = AsyncMock()
    repo.create_objective = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=None)
    repo.update_description = AsyncMock()
    return repo


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.generate_objective = AsyncMock(return_value=["Driven engineer..."])
    return service


@pytest.fixture
def service(header_repo, objective_repo, gemini_service):
    return CVObjectiveService(
        db=AsyncMock(),
        header_repo=header_repo,
        objective_repo=objective_repo,
        gemini_service=gemini_service,
    )


class GenerateObjectiveSuggestionsTests:
    async def test_rejects_when_header_missing(
        self, service, header_repo, objective_repo
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.generate_objective_suggestions(
            request=ObjectiveSaveRequest(description=None), user_id=7
        )

        assert response.status_code == 404
        objective_repo.create_objective.assert_not_called()

    async def test_rejects_when_header_missing_job_title_or_experience(
        self, service, header_repo, objective_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(
            id=5, job_title=None, years_of_experience=3
        )

        response = await service.generate_objective_suggestions(
            request=ObjectiveSaveRequest(description=None), user_id=7
        )

        assert response.status_code == 400
        objective_repo.create_objective.assert_not_called()

    async def test_generates_suggestions_when_header_complete(
        self, service, header_repo, objective_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(
            id=5, job_title="Backend Engineer", years_of_experience=3
        )
        objective_repo.create_objective.return_value = SimpleNamespace(
            id=1, description="initial"
        )

        response = await service.generate_objective_suggestions(
            request=ObjectiveSaveRequest(description="initial"), user_id=7
        )

        assert response.status_code == 200
        objective_repo.create_objective.assert_called_once_with(
            header_id=5, description="initial"
        )
        gemini_service.generate_objective.assert_called_once_with(
            job_title="Backend Engineer", years_of_experience=3
        )

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.generate_objective_suggestions(
                request=ObjectiveSaveRequest(description=None), user_id=7
            )


class SaveObjectiveDescriptionTests:
    async def test_rejects_when_objective_missing(self, service, objective_repo):
        objective_repo.get_by_id.return_value = None

        response = await service.save_objective_description(
            objective_id=1, description="final", user_id=7
        )

        assert response.status_code == 404
        objective_repo.update_description.assert_not_called()

    async def test_rejects_when_header_missing(
        self, service, objective_repo, header_repo
    ):
        objective_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_user_id.return_value = None

        response = await service.save_objective_description(
            objective_id=1, description="final", user_id=7
        )

        assert response.status_code == 404
        objective_repo.update_description.assert_not_called()

    async def test_rejects_when_objective_belongs_to_other_header(
        self, service, objective_repo, header_repo
    ):
        objective_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=999)
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)

        response = await service.save_objective_description(
            objective_id=1, description="final", user_id=7
        )

        assert response.status_code == 403
        objective_repo.update_description.assert_not_called()

    async def test_saves_description_for_owned_objective(
        self, service, objective_repo, header_repo
    ):
        objective_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        objective_repo.update_description.return_value = SimpleNamespace(
            id=1, description="final"
        )

        response = await service.save_objective_description(
            objective_id=1, description="final", user_id=7
        )

        assert response.status_code == 200
        objective_repo.update_description.assert_called_once_with(
            objective_repo.get_by_id.return_value, "final"
        )
