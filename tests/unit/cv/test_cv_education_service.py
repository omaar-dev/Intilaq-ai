"""
Full-scenario unit tests for CVEducationService
(backend/domain_services/cv_services/cv_education_service.py).
"""
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_education_service import (
    CVEducationService,
)
from backend.schemas.cv_schema import EducationRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def education_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def service(header_repo, education_repo):
    return CVEducationService(
        db=AsyncMock(), header_repo=header_repo, education_repo=education_repo
    )


def education_request():
    return EducationRequest(
        degree_and_major="B.Sc Computer Science",
        school="University of Algiers",
        city="Algiers",
        country="Algeria",
        start_date=date(2018, 9, 1),
        end_date=date(2021, 6, 1),
        description="Studied CS.",
    )


class CreateEducationTests:
    async def test_rejects_when_header_missing(
        self, service, education_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(
            request=education_request(), user_id=7
        )

        assert response.status_code == 404
        education_repo.create.assert_not_called()

    async def test_creates_education_for_existing_header(
        self, service, education_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        education_repo.create.return_value = SimpleNamespace(
            id=1,
            header_id=5,
            degree_and_major="B.Sc Computer Science",
            school="University of Algiers",
            city="Algiers",
            country="Algeria",
            start_date=date(2018, 9, 1),
            end_date=date(2021, 6, 1),
        )

        response = await service.create(
            request=education_request(), user_id=7
        )

        assert response.status_code == 201
        education_repo.create.assert_called_once()
        created_payload = education_repo.create.call_args.args[0]
        assert created_payload["header_id"] == 5
        assert created_payload["school"] == "University of Algiers"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(request=education_request(), user_id=7)
