"""
Full-scenario unit tests for CVDownloadService
(backend/domain_services/cv_services/cv_download_service.py).

All five methods raise ValueError on guard failures (no HTTP response
wrapping here) and return raw bytes on success, so scenarios are asserted
with pytest.raises(ValueError, match=...) and direct return-value checks.
"""
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.cv_services.cv_download_service import (
    CVDownloadService,
)


@pytest.fixture
def snapshot_repo():
    repo = AsyncMock()
    repo.get_snapshot = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def storage_repo():
    repo = AsyncMock()
    repo.download = AsyncMock(return_value=b"file-bytes")
    repo.get_file_by_snapshot = AsyncMock(return_value=None)
    repo.get_file_metadata = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def user_cv_state_repo():
    repo = AsyncMock()
    repo.ensure_user_state = AsyncMock()
    repo.get_current_snapshot_id = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def service(snapshot_repo, storage_repo, user_cv_state_repo):
    return CVDownloadService(
        snapshot_repo=snapshot_repo,
        storage_repo=storage_repo,
        user_cv_state_repo=user_cv_state_repo,
    )


def snapshot_for(user_id, **documents):
    return {"user_id": user_id, "documents": documents}


# Shared scenario matrix for the three "current snapshot" document types.
DOCUMENT_METHODS = [
    ("download_pdf", "pdf", "PDF not generated yet"),
    ("review_html", "html", "HTML not generated yet"),
    ("download_docx", "docx", "DOCX not generated yet"),
]


class CurrentSnapshotDocumentTests:
    @pytest.mark.parametrize("method_name,doc_key,missing_message", DOCUMENT_METHODS)
    async def test_rejects_when_no_current_snapshot(
        self, service, user_cv_state_repo, method_name, doc_key, missing_message
    ):
        user_cv_state_repo.get_current_snapshot_id.return_value = None

        with pytest.raises(ValueError, match="No current snapshot for this user"):
            await getattr(service, method_name)(user_id=7)

        user_cv_state_repo.ensure_user_state.assert_called_once_with(7)

    @pytest.mark.parametrize("method_name,doc_key,missing_message", DOCUMENT_METHODS)
    async def test_rejects_when_snapshot_missing(
        self,
        service,
        user_cv_state_repo,
        snapshot_repo,
        method_name,
        doc_key,
        missing_message,
    ):
        user_cv_state_repo.get_current_snapshot_id.return_value = "snap-1"
        snapshot_repo.get_snapshot.return_value = None

        with pytest.raises(ValueError, match="Snapshot not found"):
            await getattr(service, method_name)(user_id=7)

    @pytest.mark.parametrize("method_name,doc_key,missing_message", DOCUMENT_METHODS)
    async def test_rejects_when_snapshot_belongs_to_other_user(
        self,
        service,
        user_cv_state_repo,
        snapshot_repo,
        method_name,
        doc_key,
        missing_message,
    ):
        user_cv_state_repo.get_current_snapshot_id.return_value = "snap-1"
        snapshot_repo.get_snapshot.return_value = snapshot_for(999)

        with pytest.raises(ValueError, match="Unauthorized access to snapshot"):
            await getattr(service, method_name)(user_id=7)

    @pytest.mark.parametrize("method_name,doc_key,missing_message", DOCUMENT_METHODS)
    async def test_rejects_when_document_not_generated(
        self,
        service,
        user_cv_state_repo,
        snapshot_repo,
        method_name,
        doc_key,
        missing_message,
    ):
        user_cv_state_repo.get_current_snapshot_id.return_value = "snap-1"
        snapshot_repo.get_snapshot.return_value = snapshot_for(7)

        with pytest.raises(ValueError, match=missing_message):
            await getattr(service, method_name)(user_id=7)

    @pytest.mark.parametrize("method_name,doc_key,missing_message", DOCUMENT_METHODS)
    async def test_downloads_document_for_owning_user(
        self,
        service,
        user_cv_state_repo,
        snapshot_repo,
        storage_repo,
        method_name,
        doc_key,
        missing_message,
    ):
        user_cv_state_repo.get_current_snapshot_id.return_value = "snap-1"
        snapshot_repo.get_snapshot.return_value = snapshot_for(
            7, **{doc_key: "file-id-1"}
        )

        result = await getattr(service, method_name)(user_id=7)

        assert result == b"file-bytes"
        storage_repo.download.assert_called_once_with("file-id-1")


class DownloadPdfBySnapshotTests:
    async def test_rejects_when_snapshot_missing(self, service, snapshot_repo):
        snapshot_repo.get_snapshot.return_value = None

        with pytest.raises(ValueError, match="Snapshot not found"):
            await service.download_pdf_by_snapshot(snapshot_id="snap-1", user_id=7)

    async def test_rejects_when_unauthorized(self, service, snapshot_repo):
        snapshot_repo.get_snapshot.return_value = snapshot_for(999)

        with pytest.raises(ValueError, match="Unauthorized"):
            await service.download_pdf_by_snapshot(snapshot_id="snap-1", user_id=7)

    async def test_rejects_when_pdf_file_missing(
        self, service, snapshot_repo, storage_repo
    ):
        snapshot_repo.get_snapshot.return_value = snapshot_for(7)
        storage_repo.get_file_by_snapshot.return_value = None

        with pytest.raises(ValueError, match="PDF not found for snapshot"):
            await service.download_pdf_by_snapshot(snapshot_id="snap-1", user_id=7)

    async def test_downloads_pdf_for_owning_user(
        self, service, snapshot_repo, storage_repo
    ):
        snapshot_repo.get_snapshot.return_value = snapshot_for(7)
        storage_repo.get_file_by_snapshot.return_value = {"_id": "file-id-9"}

        result = await service.download_pdf_by_snapshot(
            snapshot_id="snap-1", user_id=7
        )

        assert result == b"file-bytes"
        storage_repo.get_file_by_snapshot.assert_called_once_with(
            snapshot_id="snap-1", file_type="pdf"
        )
        storage_repo.download.assert_called_once_with("file-id-9")


class DownloadByFileIdTests:
    async def test_rejects_when_file_metadata_missing(self, service, storage_repo):
        storage_repo.get_file_metadata.return_value = None

        with pytest.raises(ValueError, match="File metadata not found"):
            await service.download_by_file_id(file_id="file-1", user_id=7)

    async def test_rejects_when_metadata_missing_snapshot_id(
        self, service, storage_repo
    ):
        storage_repo.get_file_metadata.return_value = {"metadata": {}}

        with pytest.raises(ValueError, match="Invalid file metadata"):
            await service.download_by_file_id(file_id="file-1", user_id=7)

    async def test_rejects_when_snapshot_missing(
        self, service, storage_repo, snapshot_repo
    ):
        storage_repo.get_file_metadata.return_value = {
            "metadata": {"snapshot_id": "snap-1"}
        }
        snapshot_repo.get_snapshot.return_value = None

        with pytest.raises(ValueError, match="Snapshot not found"):
            await service.download_by_file_id(file_id="file-1", user_id=7)

    async def test_rejects_when_unauthorized(
        self, service, storage_repo, snapshot_repo
    ):
        storage_repo.get_file_metadata.return_value = {
            "metadata": {"snapshot_id": "snap-1"}
        }
        snapshot_repo.get_snapshot.return_value = snapshot_for(999)

        with pytest.raises(ValueError, match="Unauthorized"):
            await service.download_by_file_id(file_id="file-1", user_id=7)

    async def test_downloads_file_for_owning_user(
        self, service, storage_repo, snapshot_repo
    ):
        storage_repo.get_file_metadata.return_value = {
            "metadata": {"snapshot_id": "snap-1"}
        }
        snapshot_repo.get_snapshot.return_value = snapshot_for(7)

        result = await service.download_by_file_id(file_id="file-1", user_id=7)

        assert result == b"file-bytes"
        storage_repo.download.assert_called_once_with("file-1")
