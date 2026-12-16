"""
Full-scenario unit tests for CVProjectService
(backend/domain_services/cv_services/cv_project_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_project_service import CVProjectService
from backend.schemas.cv_schema import ProjectDescriptionSaveRequest, ProjectRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def project_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=None)
    repo.update = AsyncMock()
    return repo


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.fetch_project_descriptions = AsyncMock(return_value=["Built X"])
    return service


@pytest.fixture
def service(header_repo, project_repo, gemini_service):
    return CVProjectService(
        db=AsyncMock(),
        project_repo=project_repo,
        header_repo=header_repo,
        gemini_service=gemini_service,
    )


def project_request():
    return ProjectRequest(project_name="Portfolio Site", link=None)


class CreateProjectTests:
    async def test_rejects_when_header_missing(
        self, service, project_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(request=project_request(), user_id=7)

        assert response.status_code == 404
        project_repo.create.assert_not_called()

    async def test_creates_project_for_existing_header(
        self, service, project_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        project_repo.create.return_value = SimpleNamespace(
            id=1, project_name="Portfolio Site", link=None, description=None
        )

        response = await service.create(request=project_request(), user_id=7)

        assert response.status_code == 201
        created_payload = project_repo.create.call_args.args[0]
        assert created_payload["header_id"] == 5
        assert created_payload["project_name"] == "Portfolio Site"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(request=project_request(), user_id=7)


class GenerateDescriptionTests:
    async def test_rejects_when_header_missing(
        self, service, header_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.generate_description(project_id=1, user_id=7)

        assert response.status_code == 404
        gemini_service.fetch_project_descriptions.assert_not_called()

    async def test_rejects_when_project_missing(
        self, service, header_repo, project_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        project_repo.get_by_id.return_value = None

        response = await service.generate_description(project_id=99, user_id=7)

        assert response.status_code == 403

    async def test_rejects_when_project_belongs_to_other_header(
        self, service, header_repo, project_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        project_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=999, project_name="X"
        )

        response = await service.generate_description(project_id=1, user_id=7)

        assert response.status_code == 403

    async def test_generates_description_for_owned_project(
        self, service, header_repo, project_repo, gemini_service
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        project_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=5, project_name="Portfolio Site"
        )

        response = await service.generate_description(project_id=1, user_id=7)

        assert response.status_code == 200
        gemini_service.fetch_project_descriptions.assert_called_once_with(
            "Portfolio Site"
        )


class SaveDescriptionTests:
    async def test_rejects_when_project_missing(self, service, project_repo):
        project_repo.get_by_id.return_value = None

        response = await service.save_description(
            project_id=1,
            request=ProjectDescriptionSaveRequest(selected_description="Built X"),
            user_id=7,
        )

        assert response.status_code == 404
        project_repo.update.assert_not_called()

    async def test_rejects_when_header_missing(
        self, service, project_repo, header_repo
    ):
        project_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_user_id.return_value = None

        response = await service.save_description(
            project_id=1,
            request=ProjectDescriptionSaveRequest(selected_description="Built X"),
            user_id=7,
        )

        assert response.status_code == 404
        project_repo.update.assert_not_called()

    async def test_rejects_when_project_belongs_to_other_header(
        self, service, project_repo, header_repo
    ):
        project_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=999)
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)

        response = await service.save_description(
            project_id=1,
            request=ProjectDescriptionSaveRequest(selected_description="Built X"),
            user_id=7,
        )

        assert response.status_code == 403
        project_repo.update.assert_not_called()

    async def test_saves_description_for_owned_project(
        self, service, project_repo, header_repo
    ):
        project_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        project_repo.update.return_value = SimpleNamespace(
            id=1, project_name="Portfolio Site", description="Built X", link=None
        )

        response = await service.save_description(
            project_id=1,
            request=ProjectDescriptionSaveRequest(selected_description="Built X"),
            user_id=7,
        )

        assert response.status_code == 200
        project_repo.update.assert_called_once_with(
            project_repo.get_by_id.return_value, {"description": "Built X"}
        )
