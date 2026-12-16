"""
Full-scenario unit tests for HRClientSessionService
(backend/domain_services/hr_services/client_interview_services/hr_client_session_service.py).
"""
import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo.errors import DuplicateKeyError

from backend.domain_services.hr_services.client_interview_services.hr_client_session_service import (
    HRClientSessionService,
)
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO
from backend.dtos.hr_dtos.hr_question_answer_dto import HRQuestionAnswerDTO
from backend.dtos.hr_dtos.hr_question_session_dto import HRQuestionSessionDTO
from backend.dtos.hr_dtos.processed_answer_dto import ProcessedAnswerDTO


def fake_upload_file(filename="answer.mp4", content_type="video/mp4", size=1024):
    return SimpleNamespace(
        filename=filename, content_type=content_type, file=io.BytesIO(b"x" * size)
    )


def video_question(question_id="q1", question_index=0):
    return HRQuestionSessionDTO(
        question_id=question_id,
        question_index=question_index,
        question="Describe a challenge.",
        time_limit=120,
        media_type="video",
    )


def text_question(question_id="q1", question_index=0):
    return HRQuestionSessionDTO(
        question_id=question_id,
        question_index=question_index,
        question="Describe a challenge.",
        time_limit=120,
        media_type="text",
    )


def client_session(interview_token="token-1", hr_id=5, user_email="alice@example.com"):
    return ClientSessionDTO(
        interview_token=interview_token,
        hr_id=hr_id,
        username="Alice",
        user_email=user_email,
        login_time="2024-01-01T00:00:00Z",
        answers=[],
    )


class FakeTransaction:
    def __init__(self, session="fake-db-session"):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, exc_type, exc, tb):
        return False


@pytest.fixture
def repo_hr_session():
    repo = AsyncMock()
    repo.is_candidate = AsyncMock(return_value=True)
    repo.get_session = AsyncMock(
        return_value=SimpleNamespace(questions=[video_question()])
    )
    return repo


@pytest.fixture
def repo_hr_client_session():
    repo = AsyncMock()
    repo.get_client_session = AsyncMock(return_value=client_session())
    repo.save_answer = AsyncMock()
    repo.create_session = AsyncMock()
    return repo


@pytest.fixture
def repo_media():
    repo = AsyncMock()
    repo.upload = AsyncMock(return_value="media-object-id")
    return repo


@pytest.fixture
def media_service():
    service = AsyncMock()
    service.validate = AsyncMock()
    return service


@pytest.fixture
def text_service():
    service = AsyncMock()
    service.validate_text = AsyncMock()
    return service


@pytest.fixture
def repo_invitation():
    repo = AsyncMock()
    repo.get_interview_by_token = AsyncMock(
        return_value={"hr_id": 5, "job_title": "Backend Engineer"}
    )
    return repo


@pytest.fixture
def event_outbox_repo():
    repo = AsyncMock()
    repo.create = AsyncMock()
    return repo


@pytest.fixture
def mongo_transaction_manager():
    manager = MagicMock()
    manager.transaction = MagicMock(return_value=FakeTransaction())
    return manager


@pytest.fixture
def service(
    repo_hr_session,
    repo_hr_client_session,
    repo_media,
    media_service,
    text_service,
    repo_invitation,
    event_outbox_repo,
    mongo_transaction_manager,
):
    return HRClientSessionService(
        repo_hr_session=repo_hr_session,
        repo_hr_client_session=repo_hr_client_session,
        repo_media=repo_media,
        media_service=media_service,
        text_service=text_service,
        repo_invitation=repo_invitation,
        event_outbox_repo=event_outbox_repo,
        mongo_transaction_manager=mongo_transaction_manager,
    )


class CreateSessionTests:
    async def test_rejects_invalid_invitation_token(self, service, repo_invitation):
        repo_invitation.get_interview_by_token.return_value = None

        with pytest.raises(ValueError, match="Invalid interview token."):
            await service.create_session("token-1", "Alice", "alice@example.com")

    async def test_rejects_unauthorized_candidate(self, service, repo_hr_session):
        repo_hr_session.is_candidate.return_value = False

        with pytest.raises(
            ValueError, match="Client is not authorized for this interview."
        ):
            await service.create_session("token-1", "Alice", "alice@example.com")

    async def test_creates_a_session_and_returns_login_time(
        self, service, repo_hr_client_session
    ):
        login_time = await service.create_session(
            "token-1", "Alice", "alice@example.com"
        )

        assert login_time is not None
        repo_hr_client_session.create_session.assert_called_once()
        created_session = repo_hr_client_session.create_session.call_args.args[0]
        assert created_session.interview_token == "token-1"
        assert created_session.hr_id == 5
        assert created_session.username == "Alice"
        assert created_session.user_email == "alice@example.com"
        assert created_session.answers == []

    async def test_rejects_duplicate_session_for_same_email(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.create_session.side_effect = DuplicateKeyError(
            "dup"
        )

        with pytest.raises(
            ValueError, match="Session already started for this email."
        ):
            await service.create_session("token-1", "Alice", "alice@example.com")

    async def test_propagates_unexpected_errors(self, service, repo_invitation):
        repo_invitation.get_interview_by_token.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.create_session("token-1", "Alice", "alice@example.com")


class ValidateClientSessionTests:
    async def test_raises_when_session_missing(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.get_client_session.return_value = None

        with pytest.raises(ValueError, match="Client Session not found."):
            await service._validate_client_session(
                user_email="alice@example.com", interview_token="token-1"
            )

    async def test_returns_session_when_present(
        self, service, repo_hr_client_session
    ):
        session = await service._validate_client_session(
            user_email="alice@example.com", interview_token="token-1"
        )

        assert session is repo_hr_client_session.get_client_session.return_value


class ValidateQuestionTests:
    async def test_raises_when_interview_session_missing(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_session.return_value = None

        with pytest.raises(ValueError, match="Interview Session not found."):
            await service._validate_question(
                "token-1", "q1", file=None, answer_text=None
            )

    async def test_raises_when_question_missing(self, service, repo_hr_session):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[video_question("other-q")]
        )

        with pytest.raises(ValueError, match="Question not found."):
            await service._validate_question(
                "token-1", "q1", file=None, answer_text=None
            )

    async def test_rejects_video_question_without_a_file(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[video_question()]
        )

        with pytest.raises(
            ValueError, match="This question accepts video answers only."
        ):
            await service._validate_question(
                "token-1", "q1", file=None, answer_text=None
            )

    async def test_rejects_text_question_without_answer_text(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[text_question()]
        )

        with pytest.raises(
            ValueError, match="This question accepts text answers only."
        ):
            await service._validate_question(
                "token-1", "q1", file=None, answer_text=""
            )

    async def test_accepts_a_video_question_with_a_file(self, service):
        question = await service._validate_question(
            "token-1", "q1", file=fake_upload_file(), answer_text=None
        )

        assert question.question_id == "q1"

    async def test_accepts_a_text_question_with_answer_text(
        self, service, repo_hr_session
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[text_question()]
        )

        question = await service._validate_question(
            "token-1", "q1", file=None, answer_text="My answer"
        )

        assert question.question_id == "q1"


class ProcessAnswerTests:
    async def test_video_question_uploads_media(
        self, service, media_service, repo_media
    ):
        file = fake_upload_file()

        processed = await service._process_answer(
            question=video_question(), file=file, answer_text=None
        )

        media_service.validate.assert_called_once_with(file)
        repo_media.upload.assert_called_once()
        assert processed == ProcessedAnswerDTO(
            media_type="video", media_id="media-object-id", answer_text=None
        )

    async def test_text_question_validates_and_strips_text(
        self, service, text_service
    ):
        processed = await service._process_answer(
            question=text_question(), file=None, answer_text="  My answer  "
        )

        text_service.validate_text.assert_called_once_with("  My answer  ")
        assert processed == ProcessedAnswerDTO(
            media_type="text", media_id=None, answer_text="My answer"
        )

    async def test_propagates_media_validation_errors(self, service, media_service):
        media_service.validate.side_effect = ValueError("Uploaded file is empty.")

        with pytest.raises(ValueError, match="Uploaded file is empty."):
            await service._process_answer(
                question=video_question(), file=fake_upload_file(), answer_text=None
            )


class HandleAnswerTests:
    async def test_skips_event_for_non_video_answers(
        self, service, event_outbox_repo
    ):
        answer = HRQuestionAnswerDTO(
            question_id="q1", question_index=0, media_type="text",
            answer_text="My answer",
        )

        await service._handle_answer(session=client_session(), answer=answer)

        event_outbox_repo.create.assert_not_called()

    async def test_publishes_event_for_video_answers(
        self, service, event_outbox_repo
    ):
        answer = HRQuestionAnswerDTO(
            question_id="q1", question_index=0, media_type="video",
            media_id="media-object-id",
        )

        await service._handle_answer(session=client_session(), answer=answer)

        event_outbox_repo.create.assert_called_once()
        published_event = event_outbox_repo.create.call_args.kwargs["event"]
        assert published_event.event_name == "interview.answer.submitted"
        assert published_event.payload["question_id"] == "q1"


class BuildAnswerTests:
    async def test_builds_answer_dto_from_question_and_processed_answer(
        self, service
    ):
        processed = ProcessedAnswerDTO(
            media_type="video", media_id="media-object-id", answer_text=None
        )

        answer = await service._build_answer(
            question=video_question(), processed=processed
        )

        assert answer.question_id == "q1"
        assert answer.question_index == 0
        assert answer.media_type == "video"
        assert answer.media_id == "media-object-id"


class UploadAnswerTests:
    async def test_rejects_when_client_session_missing(
        self, service, repo_hr_client_session
    ):
        repo_hr_client_session.get_client_session.return_value = None

        with pytest.raises(ValueError, match="Client Session not found."):
            await service.upload_answer(
                "token-1", "q1", "alice@example.com", file=fake_upload_file()
            )

    async def test_rejects_when_question_missing(self, service, repo_hr_session):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[video_question("other-q")]
        )

        with pytest.raises(ValueError, match="Question not found."):
            await service.upload_answer(
                "token-1", "q1", "alice@example.com", file=fake_upload_file()
            )

    async def test_submits_a_video_answer_and_publishes_an_event(
        self,
        service,
        repo_hr_client_session,
        event_outbox_repo,
    ):
        answer = await service.upload_answer(
            "token-1", "q1", "alice@example.com", file=fake_upload_file()
        )

        assert answer.media_type == "video"
        repo_hr_client_session.save_answer.assert_called_once()
        event_outbox_repo.create.assert_called_once()

    async def test_submits_a_text_answer_without_publishing_an_event(
        self, service, repo_hr_session, repo_hr_client_session, event_outbox_repo
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[text_question()]
        )

        answer = await service.upload_answer(
            "token-1", "q1", "alice@example.com", answer_text="My answer"
        )

        assert answer.media_type == "text"
        assert answer.answer_text == "My answer"
        repo_hr_client_session.save_answer.assert_called_once()
        event_outbox_repo.create.assert_not_called()

    async def test_propagates_unexpected_errors(self, service, repo_media):
        repo_media.upload.side_effect = RuntimeError("storage unavailable")

        with pytest.raises(RuntimeError):
            await service.upload_answer(
                "token-1", "q1", "alice@example.com", file=fake_upload_file()
            )
