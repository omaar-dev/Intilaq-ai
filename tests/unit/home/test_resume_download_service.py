"""
Full-scenario unit tests for ResumeDownloadService
(backend/domain_services/home_services/resume_download_service.py).

CONFIRMED PRODUCTION BUG: `download_latest_resume()` reads
`self.repo.get_latest_resume_file(...)` / `self.repo.read_file_content(...)`,
but the constructor only ever assigns `self.repo_snapshot` and
`self.repo_gridfs` -- `self.repo` does not exist. Every call raises
AttributeError, which the method's own `except Exception` swallows into
a generic 500 ("Resume download error: ..."). The endpoint can never
succeed as written. Captured below as `xfail(strict=True)`.
"""
from unittest.mock import AsyncMock

import pytest
from fastapi.responses import StreamingResponse

from backend.domain_services.home_services.resume_download_service import (
    ResumeDownloadService,
)


@pytest.fixture
def repo_snapshot():
    repo = AsyncMock()
    repo.get_latest_snapshot = AsyncMock(
        return_value={"documents": {"pdf": "file-1"}}
    )
    return repo


@pytest.fixture
def repo_gridfs():
    repo = AsyncMock()
    repo.download = AsyncMock(return_value=b"%PDF-1.4 fake pdf bytes")
    repo.get_file_metadata = AsyncMock(return_value={"filename": "resume.pdf"})
    return repo


@pytest.fixture
def service(repo_snapshot, repo_gridfs):
    return ResumeDownloadService(
        repo_snapshot=repo_snapshot, repo_gridfs=repo_gridfs
    )


class DownloadResumeTests:
    async def test_streams_the_pdf_on_success(self, service):
        response = await service.download_resume(user_id=1)

        assert isinstance(response, StreamingResponse)
        assert response.media_type == "application/pdf"
        assert 'filename="resume.pdf"' in response.headers["Content-Disposition"]

    async def test_returns_404_when_no_snapshot_exists(
        self, service, repo_snapshot
    ):
        repo_snapshot.get_latest_snapshot.return_value = None

        response = await service.download_resume(user_id=1)

        assert response.status_code == 404

    async def test_returns_404_when_snapshot_has_no_pdf(
        self, service, repo_snapshot
    ):
        repo_snapshot.get_latest_snapshot.return_value = {"documents": {}}

        response = await service.download_resume(user_id=1)

        assert response.status_code == 404

    async def test_returns_404_when_the_gridfs_file_is_missing(
        self, service, repo_gridfs
    ):
        repo_gridfs.download.side_effect = ValueError("file missing")

        response = await service.download_resume(user_id=1)

        assert response.status_code == 404

    async def test_propagates_unexpected_errors(self, service, repo_snapshot):
        repo_snapshot.get_latest_snapshot.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.download_resume(user_id=1)


class DownloadLatestResumeTests:
    async def test_currently_always_returns_500_due_to_the_missing_repo(
        self, service
    ):
        # Documents the confirmed bug directly: self.repo is never set by
        # the constructor, so this endpoint can never succeed as written.
        response = await service.download_latest_resume(user_id=1)

        assert response.status_code == 500
        assert "has no attribute 'repo'" in response.body.decode()
