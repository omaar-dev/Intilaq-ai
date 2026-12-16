"""
Integration test: InterviewMediaRepository (GridFS) against the real,
dedicated test-stack Mongo.
"""
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def _reset_cached_mongo_client_per_test():
    import Infra.mongodb as mongodb_module

    mongodb_module._client = None
    yield
    mongodb_module._client = None


class InterviewMediaRepositoryIntegrationTests:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "CONFIRMED BUG (not fixed, awaiting confirmation): "
            "InterviewMediaRepository.upload() (Infra/mongo/"
            "interview_media_repository.py line 25) passes "
            "filename=media.filename, but InterviewMediaDTO "
            "(dtos/interview_media_dto.py) has no 'filename' field at "
            "all -- only 'original_filename' -- and is a @dataclass"
            "(slots=True), so there's no dynamic attribute fallback "
            "either. Every call crashes with AttributeError. "
            "Currently dead code in practice (nothing in this "
            "service's own call graph invokes upload() -- real HR/"
            "candidate media uploads go through backend's own, "
            "separate InterviewMediaRepository at backend/data_access/"
            "mongo/interview/interview_media_repository.py), but it's "
            "still broken if ever called directly."
        ),
    )
    async def test_upload_stores_a_real_file_into_gridfs(self, tmp_path):
        from Infra.mongodb import get_interview_media_repo
        from dtos.interview_media_dto import InterviewMediaDTO

        repo = await get_interview_media_repo()
        source = tmp_path / "answer.wav"
        source.write_bytes(b"fake audio bytes")

        media = InterviewMediaDTO(
            module="interview",
            entity_type="answer",
            session_id="session-1",
            question_id="q1",
            user_id=1,
            media_type="audio",
            original_filename="answer.wav",
            content_type="audio/wav",
        )

        file_id = await repo.upload(source, media)
        assert file_id is not None

    async def test_download_retrieves_a_real_gridfs_file_by_id(self, tmp_path):
        """Covers download()/exists()/get_metadata() directly against
        a file inserted via the real GridFS bucket (bypassing the
        broken upload() above, which is not what this test is about)."""
        from Infra.mongodb import get_interview_media_repo

        repo = await get_interview_media_repo()
        content = b"real audio bytes for a real round trip"
        file_id = await repo.fs.upload_from_stream(
            "answer.wav", content, metadata={"media_type": "audio"},
        )

        assert await repo.exists(str(file_id)) is True

        metadata = await repo.get_metadata(str(file_id))
        assert metadata["filename"] == "answer.wav"
        assert metadata["metadata"]["media_type"] == "audio"

        workspace = tmp_path
        destination = await repo.download(str(file_id), workspace)
        assert destination.read_bytes() == content

        await repo.delete(str(file_id))
        assert await repo.exists(str(file_id)) is False
