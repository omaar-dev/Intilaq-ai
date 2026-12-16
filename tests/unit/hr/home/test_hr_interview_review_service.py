"""
Full-scenario unit tests for HRInterviewReviewService
(backend/domain_services/hr_services/home/hr_interview_review_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.hr_services.home.hr_interview_review_service import (
    HRInterviewReviewService,
)


def answer(question_index, media_type="video", media_id="media-1"):
    return SimpleNamespace(
        question_index=question_index, media_type=media_type, media_id=media_id
    )


@pytest.fixture
def repo_interview_media():
    repo = AsyncMock()
    repo.download = AsyncMock(return_value=b"video-bytes")
    return repo


@pytest.fixture
def repo_hr_client_session():
    repo = AsyncMock()
    repo.get_client_session = AsyncMock(
        return_value=SimpleNamespace(answers=[answer(0)])
    )
    repo.set_review_status = AsyncMock()
    return repo


@pytest.fixture
def repo_hr_session():
    repo = AsyncMock()
    repo.get_session = AsyncMock(
        return_value=SimpleNamespace(hr_id=5, interview_token="token-1")
    )
    return repo


@pytest.fixture
def service(repo_interview_media, repo_hr_client_session, repo_hr_session):
    return HRInterviewReviewService(
        repo_interview_media=repo_interview_media,
        repo_hr_client_session=repo_hr_client_session,
        repo_hr_session=repo_hr_session,
    )


class GetVideoStreamByIndexTests:
    async def test_returns_none_when_client_session_missing(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.get_client_session.return_value = None

        stream, filename = await service.get_video_stream_by_index(
            "token-1", "alice@example.com", 0
        )

        assert (stream, filename) == (None, None)

    async def test_returns_none_when_no_answer_matches_index(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[answer(0)]
        )

        stream, filename = await service.get_video_stream_by_index(
            "token-1", "alice@example.com", 5
        )

        assert (stream, filename) == (None, None)

    async def test_returns_none_when_answer_is_not_video(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[answer(0, media_type="audio")]
        )

        stream, filename = await service.get_video_stream_by_index(
            "token-1", "alice@example.com", 0
        )

        assert (stream, filename) == (None, None)

    async def test_returns_none_when_media_id_missing(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[answer(0, media_id=None)]
        )

        stream, filename = await service.get_video_stream_by_index(
            "token-1", "alice@example.com", 0
        )

        assert (stream, filename) == (None, None)

    async def test_returns_none_when_download_yields_nothing(
        self, service, repo_interview_media
    ):
        repo_interview_media.download.return_value = None

        stream, filename = await service.get_video_stream_by_index(
            "token-1", "alice@example.com", 0
        )

        assert (stream, filename) == (None, None)

    async def test_returns_stream_and_filename_for_a_valid_video_answer(
        self, service, repo_interview_media
    ):
        stream, filename = await service.get_video_stream_by_index(
            "token-1", "alice@example.com", 0
        )

        assert stream == b"video-bytes"
        assert filename == "token-1_q0_output.webm"
        repo_interview_media.download.assert_called_once_with("media-1")

    async def test_propagates_unexpected_errors(self, service, repo_hr_client_session):
        repo_hr_client_session.get_client_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.get_video_stream_by_index(
                "token-1", "alice@example.com", 0
            )


class UpdateReviewStatusTests:
    async def test_raises_when_interview_missing(self, service, repo_hr_session):
        repo_hr_session.get_session.return_value = None

        with pytest.raises(ValueError, match="Interview session not found."):
            await service.update_review_status(
                "token-1", "alice@example.com", hr_id=5, status="accepted"
            )

    async def test_raises_when_hr_does_not_own_the_interview(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(hr_id=999)

        with pytest.raises(
            ValueError, match="You are not authorized to review this interview."
        ):
            await service.update_review_status(
                "token-1", "alice@example.com", hr_id=5, status="accepted"
            )

    async def test_raises_when_client_session_missing(
        self, service, repo_hr_session, repo_hr_client_session
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(hr_id=5)
        repo_hr_client_session.get_client_session.return_value = None

        with pytest.raises(ValueError, match="Client session not found."):
            await service.update_review_status(
                "token-1", "alice@example.com", hr_id=5, status="accepted"
            )

    async def test_persists_the_review_status(
        self, service, repo_hr_session, repo_hr_client_session
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(hr_id=5)

        result = await service.update_review_status(
            "token-1", "alice@example.com", hr_id=5, status="accepted"
        )

        assert result == {"review_status": "accepted"}
        repo_hr_client_session.set_review_status.assert_called_once_with(
            interview_token="token-1",
            user_email="alice@example.com",
            status="accepted",
        )

    async def test_propagates_unexpected_errors(self, service, repo_hr_session):
        repo_hr_session.get_session.side_effect = RuntimeError("mongo unavailable")

        with pytest.raises(RuntimeError):
            await service.update_review_status(
                "token-1", "alice@example.com", hr_id=5, status="accepted"
            )
