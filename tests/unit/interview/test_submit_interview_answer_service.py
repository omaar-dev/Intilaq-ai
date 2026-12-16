"""
Full-scenario unit tests for SubmitInterviewAnswerService
(backend/domain_services/interview_services/submit_interview_answer_service.py).

Uses real InterviewSessionDTO/QuestionSessionDTO (mutated in place by
_update_question_after_upload) and a minimal fake UploadFile
(SimpleNamespace + io.BytesIO), matching the conventions already used for
MediaValidationService and CVResumeExportService tests.
"""
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from bson import ObjectId

from backend.domain_services.interview_services.submit_interview_answer_service import (
    SubmitInterviewAnswerService,
)
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum


def body(response):
    return json.loads(response.body)


def fake_upload_file(filename="answer.mp3", content_type="audio/mpeg", size=1024):
    return SimpleNamespace(
        filename=filename,
        content_type=content_type,
        file=io.BytesIO(b"x" * size),
    )


def make_question(question_id="q1", question_index=0):
    return QuestionSessionDTO(
        question_id=question_id, question_index=question_index, question="Q?"
    )


def make_session(questions, session_id="session-1", user_id=7):
    return InterviewSessionDTO(
        session_id=session_id,
        user_id=user_id,
        job_title="Backend Engineer",
        level="mid",
        questions=questions,
        current_question_index=0,
    )


class FakeTransaction:
    """Minimal async context manager standing in for
    MongoTransactionManager.transaction()'s @asynccontextmanager."""

    def __init__(self, session="fake-db-session"):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_session = AsyncMock(return_value=True)
    return v


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.get_user_session = AsyncMock(
        return_value=make_session([make_question()])
    )
    repo.save_question = AsyncMock()
    return repo


@pytest.fixture
def repo_session():
    repo = AsyncMock()
    repo.get_current_question_index = AsyncMock(return_value=0)
    repo.add_completed_question = AsyncMock()
    repo.set_current_question_index = AsyncMock()
    return repo


@pytest.fixture
def repo_media():
    repo = AsyncMock()
    repo.upload = AsyncMock(return_value=ObjectId())
    return repo


@pytest.fixture
def media_service():
    service = AsyncMock()
    service.validate = AsyncMock()
    return service


@pytest.fixture
def event_outbox_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def mongo_transaction_manager():
    from unittest.mock import MagicMock

    manager = MagicMock()
    manager.transaction = MagicMock(return_value=FakeTransaction())
    return manager


@pytest.fixture
def service(
    validator,
    repo_session_interview,
    repo_session,
    repo_media,
    media_service,
    event_outbox_repo,
    mongo_transaction_manager,
):
    return SubmitInterviewAnswerService(
        validator=validator,
        repo_session_interview=repo_session_interview,
        repo_session=repo_session,
        repo_media=repo_media,
        media_service=media_service,
        event_outbox_repo=event_outbox_repo,
        mongo_transaction_manager=mongo_transaction_manager,
    )


class ValidateSessionTests:
    async def test_raises_when_session_invalid_or_unauthorized(
        self, service, validator, repo_session_interview
    ):
        validator.validate_and_sync_session.return_value = False

        with pytest.raises(ValueError, match="Session not found or unauthorized"):
            await service._validate_session(session_id="session-1", user_id="7")

        repo_session_interview.get_user_session.assert_not_called()

    async def test_returns_session_when_valid(
        self, service, repo_session_interview
    ):
        session = await service._validate_session(
            session_id="session-1", user_id="7"
        )

        assert session is repo_session_interview.get_user_session.return_value
        repo_session_interview.get_user_session.assert_called_once_with(
            session_id="session-1", user_id="7"
        )


class GetCurrentQuestionTests:
    async def test_raises_when_index_is_negative(self, service, repo_session):
        repo_session.get_current_question_index.return_value = -1
        session = make_session([make_question()])

        with pytest.raises(ValueError, match="No more questions remaining."):
            await service._get_current_question(
                session_id="session-1", session=session
            )

    async def test_raises_when_index_exceeds_question_count(
        self, service, repo_session
    ):
        repo_session.get_current_question_index.return_value = 1
        session = make_session([make_question()])

        with pytest.raises(ValueError, match="No more questions remaining."):
            await service._get_current_question(
                session_id="session-1", session=session
            )

    async def test_returns_index_and_matching_question(self, service, repo_session):
        repo_session.get_current_question_index.return_value = 1
        q0, q1 = make_question("q0", 0), make_question("q1", 1)
        session = make_session([q0, q1])

        index, question = await service._get_current_question(
            session_id="session-1", session=session
        )

        assert index == 1
        assert question is q1


class ValidateMediaTests:
    async def test_classifies_video_content_type(self, service, media_service):
        media_type = await service._validate_media(
            fake_upload_file(content_type="video/mp4")
        )

        assert media_type == "video"
        media_service.validate.assert_called_once()

    async def test_classifies_non_video_content_as_audio(self, service):
        media_type = await service._validate_media(
            fake_upload_file(content_type="audio/mpeg")
        )

        assert media_type == "audio"

    async def test_propagates_validation_errors(self, service, media_service):
        media_service.validate.side_effect = ValueError("Uploaded file is empty.")

        with pytest.raises(ValueError, match="Uploaded file is empty."):
            await service._validate_media(fake_upload_file())


class UploadMediaTests:
    async def test_uploads_with_expected_metadata(self, service, repo_media):
        file = fake_upload_file(filename="answer.mp3", content_type="audio/mpeg")

        media_id = await service._upload_media(
            session_id="session-1",
            question_id="q1",
            user_id="7",
            media_type="audio",
            file=file,
        )

        assert media_id == repo_media.upload.return_value
        repo_media.upload.assert_called_once_with(
            file_stream=file.file,
            filename="answer.mp3",
            module="interview",
            entity_type="answer",
            session_id="session-1",
            question_id="q1",
            user_id="7",
            media_type="audio",
            content_type="audio/mpeg",
        )


class UpdateQuestionAfterUploadTests:
    async def test_marks_upload_complete_and_saves(
        self, service, repo_session_interview
    ):
        question = make_question()
        media_id = ObjectId()

        await service._update_question_after_upload(
            session_id="session-1",
            question=question,
            media_type="audio",
            media_id=media_id,
            session="db-session",
        )

        assert question.answer.media_type == "audio"
        assert question.answer.media_id == media_id
        assert question.answer.submitted_at is not None
        assert question.workflow.upload.status == WorkFlowStatusEnum.COMPLETED
        assert question.workflow.current_stage == WorkFlowStageEnum.TRANSCRIPTION
        assert question.workflow.status == WorkFlowStatusEnum.PROCESSING

        repo_session_interview.save_question.assert_called_once_with(
            session_id="session-1", question=question, session="db-session"
        )


class BuildEventTests:
    async def test_builds_a_whisper_requested_event(self, service):
        media_id = ObjectId()

        event = await service._build_event(
            session_id="session-1",
            question_id="q1",
            user_id="7",
            media_id=media_id,
            media_type="audio",
        )

        assert event.event_name == "whisper.requested"
        assert event.payload == {
            "session_id": "session-1",
            "question_id": "q1",
            "user_id": "7",
            "media_id": str(media_id),
            "media_type": "audio",
        }

    async def test_idempotency_key_is_deterministic_for_same_identity(self, service):
        media_id = ObjectId()

        event_a = await service._build_event(
            session_id="session-1",
            question_id="q1",
            user_id="7",
            media_id=media_id,
            media_type="audio",
        )
        event_b = await service._build_event(
            session_id="session-1",
            question_id="q1",
            user_id="7",
            media_id=media_id,
            media_type="audio",
        )

        # Built from the same (session_id, question_id, user_id, media_type)
        # identity, independent of media_id/correlation_id -- repeated
        # submissions for the same question produce the same idempotency key.
        assert event_a.idempotency_key == event_b.idempotency_key


class MovePointerTests:
    async def test_advances_the_question_pointer(self, service, repo_session):
        await service._move_pointer(session_id="session-1", current_index=2)

        repo_session.add_completed_question.assert_called_once_with(
            "session-1", 2
        )
        repo_session.set_current_question_index.assert_called_once_with(
            "session-1", 3
        )


class SubmitAnswerTests:
    async def test_rejects_invalid_or_unauthorized_session(
        self, service, validator, repo_media
    ):
        validator.validate_and_sync_session.return_value = False

        response = await service.submit_answer(
            session_id="session-1", file=fake_upload_file(), user_id="7"
        )

        assert response.status_code == 400
        assert body(response)["error"] == "Session not found or unauthorized"
        repo_media.upload.assert_not_called()

    async def test_rejects_when_no_questions_remain(self, service, repo_session):
        repo_session.get_current_question_index.return_value = 99

        response = await service.submit_answer(
            session_id="session-1", file=fake_upload_file(), user_id="7"
        )

        assert response.status_code == 400
        assert body(response)["error"] == "No more questions remaining."

    async def test_rejects_invalid_media(self, service, media_service):
        media_service.validate.side_effect = ValueError(
            "Unsupported file extension '.exe'."
        )

        response = await service.submit_answer(
            session_id="session-1", file=fake_upload_file(), user_id="7"
        )

        assert response.status_code == 400
        assert "Unsupported file extension" in body(response)["error"]

    async def test_accepts_a_valid_submission(
        self,
        service,
        repo_media,
        repo_session_interview,
        repo_session,
        event_outbox_repo,
    ):
        response = await service.submit_answer(
            session_id="session-1", file=fake_upload_file(), user_id="7"
        )

        assert response.status_code == 202
        data = body(response)["data"]
        assert data["session_id"] == "session-1"
        assert data["question_id"] == "q1"
        assert data["question_index"] == 0
        assert data["processing_status"] == "PROCESSING"

        repo_media.upload.assert_called_once()
        repo_session_interview.save_question.assert_called_once()
        event_outbox_repo.create.assert_called_once()
        published_event = event_outbox_repo.create.call_args.kwargs["event"]
        assert published_event.event_name == "whisper.requested"
        repo_session.add_completed_question.assert_called_once_with(
            "session-1", 0
        )
        repo_session.set_current_question_index.assert_called_once_with(
            "session-1", 1
        )

    async def test_returns_500_on_unexpected_error(self, service, repo_media):
        repo_media.upload.side_effect = RuntimeError("storage unavailable")

        response = await service.submit_answer(
            session_id="session-1", file=fake_upload_file(), user_id="7"
        )

        assert response.status_code == 500
        assert "storage unavailable" in body(response)["error"]

    async def test_does_not_advance_pointer_when_outbox_create_fails(
        self, service, event_outbox_repo, repo_session
    ):
        event_outbox_repo.create.side_effect = RuntimeError("mongo unavailable")

        response = await service.submit_answer(
            session_id="session-1", file=fake_upload_file(), user_id="7"
        )

        assert response.status_code == 500
        repo_session.add_completed_question.assert_not_called()
