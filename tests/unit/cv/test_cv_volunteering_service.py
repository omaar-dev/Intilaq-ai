"""
Full-scenario unit tests for CVVolunteeringService
(backend/domain_services/cv_services/cv_volunteering_service.py).
"""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.database.models.cv_models import VolunteeringExperience
from backend.domain_services.cv_services.cv_volunteering_service import (
    CVVolunteeringService,
)
from backend.schemas.cv_schema import VolunteeringRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    repo.get_by_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def volunteer_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    repo.get_by_id = AsyncMock(return_value=None)
    repo.update_description = AsyncMock()
    return repo


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.generate_volunteering_description = AsyncMock(
        return_value=["Helped organize X"]
    )
    return service


@pytest.fixture
def service(header_repo, volunteer_repo, gemini_service):
    return CVVolunteeringService(
        db=AsyncMock(),
        volunteer_repo=volunteer_repo,
        header_repo=header_repo,
        gemini_service=gemini_service,
    )


def volunteering_request():
    return VolunteeringRequest(
        organization="Red Crescent",
        role="Volunteer",
        start_date=date(2021, 1, 1),
        end_date=None,
        description=None,
    )


class CreateVolunteeringTests:
    async def test_rejects_when_header_missing(
        self, service, volunteer_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(
            request=volunteering_request(), user_id=7
        )

        assert response.status_code == 404
        volunteer_repo.create.assert_not_called()

    async def test_creates_volunteering_for_existing_header(
        self, service, volunteer_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        # Real ORM instance: success_response() serializes it via its
        # __table__ columns, which a plain SimpleNamespace can't satisfy.
        volunteer_repo.create.return_value = VolunteeringExperience(
            id=1, header_id=5, organization="Red Crescent", role="Volunteer"
        )

        response = await service.create(
            request=volunteering_request(), user_id=7
        )

        assert response.status_code == 201
        created_payload = volunteer_repo.create.call_args.args[0]
        assert created_payload["header_id"] == 5
        assert created_payload["organization"] == "Red Crescent"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(request=volunteering_request(), user_id=7)


class GenerateSuggestionsTests:
    async def test_rejects_when_volunteering_missing(
        self, service, volunteer_repo
    ):
        volunteer_repo.get_by_id.return_value = None

        response = await service.generate_suggestions(
            volunteering_id=99, user_id=7
        )

        assert response.status_code == 404

    async def test_rejects_when_unauthorized(
        self, service, volunteer_repo, header_repo
    ):
        volunteer_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=5, role="Volunteer"
        )
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=999)

        response = await service.generate_suggestions(
            volunteering_id=1, user_id=7
        )

        assert response.status_code == 403

    async def test_generates_suggestions_for_owned_volunteering(
        self, service, volunteer_repo, header_repo, gemini_service
    ):
        volunteer_repo.get_by_id.return_value = SimpleNamespace(
            id=1, header_id=5, role="Volunteer"
        )
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=7)

        response = await service.generate_suggestions(
            volunteering_id=1, user_id=7
        )

        assert response.status_code == 200
        gemini_service.generate_volunteering_description.assert_called_once_with(
            "Volunteer"
        )


class SaveDescriptionTests:
    async def test_rejects_when_volunteering_missing(self, service, volunteer_repo):
        volunteer_repo.get_by_id.return_value = None

        response = await service.save_description(
            volunteering_id=1, selected_description="Helped X", user_id=7
        )

        assert response.status_code == 404
        volunteer_repo.update_description.assert_not_called()

    async def test_rejects_when_unauthorized(
        self, service, volunteer_repo, header_repo
    ):
        volunteer_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=999)

        response = await service.save_description(
            volunteering_id=1, selected_description="Helped X", user_id=7
        )

        assert response.status_code == 403
        volunteer_repo.update_description.assert_not_called()

    async def test_saves_description_for_owned_volunteering(
        self, service, volunteer_repo, header_repo
    ):
        volunteer_repo.get_by_id.return_value = SimpleNamespace(id=1, header_id=5)
        header_repo.get_by_id.return_value = SimpleNamespace(id=5, user_id=7)
        volunteer_repo.update_description.return_value = SimpleNamespace(
            id=1, description="Helped X"
        )

        response = await service.save_description(
            volunteering_id=1, selected_description="Helped X", user_id=7
        )

        assert response.status_code == 200
        volunteer_repo.update_description.assert_called_once_with(
            volunteer_repo.get_by_id.return_value, "Helped X"
        )
