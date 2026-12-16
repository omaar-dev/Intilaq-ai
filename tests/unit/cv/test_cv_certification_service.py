"""
Full-scenario unit tests for CVCertificationService
(backend/domain_services/cv_services/cv_certification_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_certification_service import (
    CVCertificationService,
)
from backend.schemas.cv_schema import CertificationRequest


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def cert_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def service(header_repo, cert_repo):
    return CVCertificationService(
        db=AsyncMock(), cert_repo=cert_repo, header_repo=header_repo
    )


def cert_request():
    return CertificationRequest(
        certification_title="AWS Certified",
        upload=None,
        link=None,
    )


class CreateCertificationTests:
    async def test_rejects_when_header_missing(self, service, cert_repo, header_repo):
        header_repo.get_by_user_id.return_value = None

        response = await service.create(request=cert_request(), user_id=7)

        assert response.status_code == 404
        cert_repo.create.assert_not_called()

    async def test_creates_certification_for_existing_header(
        self, service, cert_repo, header_repo
    ):
        header_repo.get_by_user_id.return_value = SimpleNamespace(id=5)
        cert_repo.create.return_value = SimpleNamespace(
            id=1,
            certification_title="AWS Certified",
            upload=None,
            link=None,
            header_id=5,
        )

        response = await service.create(request=cert_request(), user_id=7)

        assert response.status_code == 201
        cert_repo.create.assert_called_once()
        created_payload = cert_repo.create.call_args.args[0]
        assert created_payload["header_id"] == 5
        assert created_payload["certification_title"] == "AWS Certified"

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_by_user_id.side_effect = RuntimeError("db unavailable")

        with pytest.raises(RuntimeError):
            await service.create(request=cert_request(), user_id=7)
