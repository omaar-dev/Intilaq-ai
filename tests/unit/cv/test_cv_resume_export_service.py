"""
Full-scenario unit tests for CVResumeExportService
(backend/domain_services/cv_services/cv_resume_export_service.py).

snapshot_id/idempotency_key are deterministic sha256 hashes of canonical
JSON (generate_snapshot_id / generate_idempotency_key), so the real
CVSnapshotBuilder is used (pure, no collaborators) to compute the expected
snapshot_id instead of hand-guessing a hash.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from backend.domain_services.cv_services.cv_resume_export_service import (
    CVResumeExportService,
)
from backend.domain_services.cv_services.cv_snapshot_builder_service import (
    CVSnapshotBuilder,
)
from backend.utils.generate_snapshot_id import generate_snapshot_id


class FakeTransaction:
    """Minimal async context manager standing in for
    MongoTransactionManager.transaction()'s @asynccontextmanager."""

    def __init__(self, session="fake-session"):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.fixture
def resume_repo():
    repo = AsyncMock()
    repo.get_user_by_header_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def snapshot_repo():
    repo = AsyncMock()
    repo.get_snapshot = AsyncMock(return_value=None)
    repo.create_snapshot = AsyncMock()
    return repo


@pytest.fixture
def mongo_transaction_manager():
    manager = MagicMock()
    manager.transaction = MagicMock(return_value=FakeTransaction())
    return manager


@pytest.fixture
def header_repo():
    repo = AsyncMock()
    repo.get_header_id_by_user_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def user_cv_state_repo():
    repo = AsyncMock()
    repo.set_current_snapshot = AsyncMock()
    return repo


@pytest.fixture
def event_outbox_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def service(
    resume_repo,
    snapshot_repo,
    mongo_transaction_manager,
    header_repo,
    user_cv_state_repo,
    event_outbox_repo,
):
    return CVResumeExportService(
        resume_repo=resume_repo,
        snapshot_repo=snapshot_repo,
        snapshot_builder=CVSnapshotBuilder(),
        mongo_transaction_manager=mongo_transaction_manager,
        header_repo=header_repo,
        user_cv_state_repo=user_cv_state_repo,
        event_outbox_repo=event_outbox_repo,
    )


def user_data(user_id):
    return {
        "user_id": user_id,
        "full_name": "Alice Example",
        "email": "alice@example.com",
    }


def expected_snapshot_id(uid):
    builder = CVSnapshotBuilder()
    return generate_snapshot_id(builder.build(user_data(uid)))


class ExecuteTests:
    async def test_raises_404_when_header_missing(
        self, service, header_repo, resume_repo
    ):
        header_repo.get_header_id_by_user_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await service.execute(user_id=7)

        assert exc_info.value.status_code == 404
        resume_repo.get_user_by_header_id.assert_not_called()

    async def test_rejects_when_user_data_missing(
        self, service, header_repo, resume_repo
    ):
        header_repo.get_header_id_by_user_id.return_value = 5
        resume_repo.get_user_by_header_id.return_value = None

        response = await service.execute(user_id=7)

        assert response.status_code == 403

    async def test_rejects_when_user_data_belongs_to_other_user(
        self, service, header_repo, resume_repo
    ):
        header_repo.get_header_id_by_user_id.return_value = 5
        resume_repo.get_user_by_header_id.return_value = user_data(999)

        response = await service.execute(user_id=7)

        assert response.status_code == 403

    async def test_schedules_generation_when_snapshot_is_new(
        self,
        service,
        header_repo,
        resume_repo,
        snapshot_repo,
        user_cv_state_repo,
        event_outbox_repo,
    ):
        header_repo.get_header_id_by_user_id.return_value = 5
        resume_repo.get_user_by_header_id.return_value = user_data(7)
        snapshot_repo.get_snapshot.return_value = None

        response = await service.execute(user_id=7)

        assert response.status_code == 200
        snap_id = expected_snapshot_id(7)

        snapshot_repo.create_snapshot.assert_called_once()
        create_kwargs = snapshot_repo.create_snapshot.call_args.kwargs
        assert create_kwargs["snapshot_id"] == snap_id
        assert create_kwargs["user_id"] == 7

        user_cv_state_repo.set_current_snapshot.assert_called_once()
        set_kwargs = user_cv_state_repo.set_current_snapshot.call_args.kwargs
        assert set_kwargs["user_id"] == 7
        assert set_kwargs["snapshot_id"] == snap_id

        event_outbox_repo.create.assert_called_once()
        published_event = event_outbox_repo.create.call_args.kwargs["event"]
        assert published_event.event_name == "document.cv_generation.requested"
        assert published_event.payload["snapshot_id"] == snap_id

    async def test_skips_snapshot_creation_when_already_exists(
        self,
        service,
        header_repo,
        resume_repo,
        snapshot_repo,
        user_cv_state_repo,
        event_outbox_repo,
    ):
        header_repo.get_header_id_by_user_id.return_value = 5
        resume_repo.get_user_by_header_id.return_value = user_data(7)
        snapshot_repo.get_snapshot.return_value = {"snapshot_id": "existing"}

        response = await service.execute(user_id=7)

        assert response.status_code == 200
        snapshot_repo.create_snapshot.assert_not_called()
        # Current-state pointer and the event are still produced even on
        # a repeat export of an unchanged CV (idempotent re-schedule).
        user_cv_state_repo.set_current_snapshot.assert_called_once()
        event_outbox_repo.create.assert_called_once()

    async def test_propagates_unexpected_repository_errors(
        self, service, header_repo
    ):
        header_repo.get_header_id_by_user_id.side_effect = RuntimeError(
            "db unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.execute(user_id=7)
