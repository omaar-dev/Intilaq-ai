"""
Full-scenario unit tests for HRInterviewService
(backend/domain_services/hr_services/create_interview_services/hr_interview_service.py).

CONFIRMED PRODUCTION BUG: `_process_question()` calls
`self._extract_retry_delay(message)` whenever a Gemini error message
contains "429" or "quota" (case-insensitive), but `_extract_retry_delay`
is never defined anywhere on HRInterviewService (it exists on the
*unrelated* InterviewSessionService in interview_session_service.py,
which this class does not inherit from). Every quota/rate-limit error
from Gemini during HR question generation raises AttributeError instead
of computing a backoff delay -- on attempt 0 this skips the intended
retry entirely; on attempt 1 it raises AttributeError instead of the
original Gemini exception. Captured below as `xfail(strict=True)`.
"""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.domain_services.hr_services.create_interview_services.hr_interview_service import (
    HRInterviewService,
)
from backend.dtos.hr_dtos.hr_question_session_dto import HRQuestionSessionDTO

MODULE = (
    "backend.domain_services.hr_services.create_interview_services."
    "hr_interview_service"
)


def job_data(
    job_title="Backend Engineer",
    level="mid",
    job_requirements="5 years experience",
    interview_time="30 minutes",
    date_range="2024-06-01 to 2024-06-10",
):
    return SimpleNamespace(
        job_title=job_title,
        level=level,
        job_requirements=job_requirements,
        interview_time=interview_time,
        date_range=date_range,
    )


def question(question_id="q1", question_index=0, media_type="pending"):
    return HRQuestionSessionDTO(
        question_id=question_id,
        question_index=question_index,
        question="Q?",
        time_limit=120,
        media_type=media_type,
    )


def update_data(question=None, media_type=None, time_limit=None):
    return SimpleNamespace(question=question, media_type=media_type, time_limit=time_limit)


@pytest.fixture
def repo_hr_session():
    repo = AsyncMock()
    repo.create_session = AsyncMock()
    repo.update_question = AsyncMock()
    return repo


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.generate_questions_for_hr = AsyncMock(
        return_value=[{"question": "Tell me about yourself."}]
    )
    service.generate_best_answer = AsyncMock(
        return_value={"answer": "A strong model answer."}
    )
    return service


@pytest.fixture
def repo_client_session():
    repo = AsyncMock()
    repo.get_client_session = AsyncMock(return_value=None)
    return repo


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_hr_session = AsyncMock(
        return_value=SimpleNamespace(questions=[question()])
    )
    return v


@pytest.fixture
def service(repo_hr_session, gemini_service, repo_client_session, validator):
    return HRInterviewService(
        repo_hr_session=repo_hr_session,
        gemini_service=gemini_service,
        repo_client_session=repo_client_session,
        validator=validator,
    )


class GenerateBestAnswerTests:
    async def test_returns_the_generated_answer(self, service):
        answer = await service._generate_best_answer(question())

        assert answer == "A strong model answer."

    async def test_propagates_unexpected_errors(self, service, gemini_service):
        gemini_service.generate_best_answer.side_effect = RuntimeError("gemini down")

        with pytest.raises(RuntimeError):
            await service._generate_best_answer(question())


class GenerateQuestionsTests:
    async def test_returns_generated_questions(self, service, gemini_service):
        questions = await service._generate_questions(job_data())

        assert questions == [{"question": "Tell me about yourself."}]
        gemini_service.generate_questions_for_hr.assert_called_once_with(
            job_name="Backend Engineer",
            job_level="mid",
            job_requirements="5 years experience",
        )

    async def test_raises_when_no_questions_generated(self, service, gemini_service):
        gemini_service.generate_questions_for_hr.return_value = []

        with pytest.raises(ValueError, match="No questions generated."):
            await service._generate_questions(job_data())

    async def test_propagates_unexpected_errors(self, service, gemini_service):
        gemini_service.generate_questions_for_hr.side_effect = RuntimeError(
            "gemini down"
        )

        with pytest.raises(RuntimeError):
            await service._generate_questions(job_data())


class BuildQuestionsTests:
    async def test_builds_pending_questions_in_order(self, service):
        ai_questions = [{"question": "Q1?"}, {"question": "Q2?"}]

        questions = await service._build_questions(ai_questions)

        assert [q.question for q in questions] == ["Q1?", "Q2?"]
        assert [q.question_index for q in questions] == [0, 1]
        assert all(q.media_type == "pending" for q in questions)
        assert all(q.ideal_answer is None for q in questions)
        assert all(q.time_limit == 120 for q in questions)
        assert len({q.question_id for q in questions}) == 2


class BuildSessionTests:
    def test_builds_a_session_dto_from_inputs(self, service):
        questions = [question()]

        session = service._build_session(
            interview_token="token-1",
            hr_id=5,
            level="mid",
            job_title="Backend Engineer",
            job_requirements="5 years experience",
            interview_time="30 minutes",
            date_range="2024-06-01 to 2024-06-10",
            questions=questions,
        )

        assert session.interview_token == "token-1"
        assert session.hr_id == 5
        assert session.questions == questions


class SaveSessionTests:
    async def test_persists_the_session(self, service, repo_hr_session):
        session = service._build_session(
            "token-1", 5, "mid", "Backend Engineer", "req", "30m", "range", [question()]
        )

        await service._save_session(session)

        repo_hr_session.create_session.assert_called_once_with(session=session)

    async def test_propagates_repository_errors(self, service, repo_hr_session):
        repo_hr_session.create_session.side_effect = RuntimeError("mongo unavailable")
        session = service._build_session(
            "token-1", 5, "mid", "Backend Engineer", "req", "30m", "range", [question()]
        )

        with pytest.raises(RuntimeError):
            await service._save_session(session)


class SaveGeneratedAnswerTests:
    async def test_sets_ideal_answer_and_persists(self, service, repo_hr_session):
        q = question()

        await service._save_generated_answer(
            interview_token="token-1", question=q, answer="The ideal answer."
        )

        assert q.ideal_answer == "The ideal answer."
        repo_hr_session.update_question.assert_called_once_with(
            interview_token="token-1", question=q
        )

    async def test_propagates_repository_errors(self, service, repo_hr_session):
        repo_hr_session.update_question.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service._save_generated_answer(
                interview_token="token-1", question=question(), answer="x"
            )


class ProcessQuestionTests:
    async def test_saves_answer_on_first_successful_attempt(
        self, service, repo_hr_session
    ):
        q = question()

        await service._process_question(
            semaphore=asyncio.Semaphore(2),
            interview_token="token-1",
            question=q,
        )

        assert q.ideal_answer == "A strong model answer."
        repo_hr_session.update_question.assert_called_once()

    async def test_retries_once_on_a_non_quota_failure_then_succeeds(
        self, service, gemini_service
    ):
        gemini_service.generate_best_answer.side_effect = [
            RuntimeError("temporary failure"),
            {"answer": "A strong model answer."},
        ]
        q = question()

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            await service._process_question(
                semaphore=asyncio.Semaphore(2),
                interview_token="token-1",
                question=q,
            )

        assert q.ideal_answer == "A strong model answer."
        assert gemini_service.generate_best_answer.call_count == 2

    async def test_raises_the_original_error_after_exhausting_retries(
        self, service, gemini_service
    ):
        gemini_service.generate_best_answer.side_effect = RuntimeError(
            "persistent failure"
        )
        q = question()

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            with pytest.raises(RuntimeError, match="persistent failure"):
                await service._process_question(
                    semaphore=asyncio.Semaphore(2),
                    interview_token="token-1",
                    question=q,
                )

        assert gemini_service.generate_best_answer.call_count == 2

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: _process_question() calls self._extract_retry_delay(message) "
            "for 429/quota errors, but that method is never defined on "
            "HRInterviewService. Raises AttributeError instead of backing off "
            "and retrying. Remove this xfail once _extract_retry_delay is added."
        ),
    )
    async def test_backs_off_and_retries_on_a_quota_error(
        self, service, gemini_service
    ):
        gemini_service.generate_best_answer.side_effect = [
            RuntimeError("429 quota exceeded"),
            {"answer": "A strong model answer."},
        ]
        q = question()

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            await service._process_question(
                semaphore=asyncio.Semaphore(2),
                interview_token="token-1",
                question=q,
            )

        assert q.ideal_answer == "A strong model answer."


class GenerateAnswersBackgroundTests:
    async def test_processes_every_question_concurrently(self, service):
        questions = [question("q1", 0), question("q2", 1)]

        with patch.object(
            service, "_process_question", new=AsyncMock()
        ) as process_mock:
            await service._generate_answers_background(
                interview_token="token-1", questions=questions
            )

        assert process_mock.await_count == 2

    async def test_tolerates_individual_question_failures(self, service):
        questions = [question("q1", 0), question("q2", 1)]

        async def flaky(semaphore, interview_token, question):
            if question.question_id == "q1":
                raise RuntimeError("boom")

        with patch.object(
            service, "_process_question", new=AsyncMock(side_effect=flaky)
        ):
            # Must not raise: failures are gathered, not propagated.
            await service._generate_answers_background(
                interview_token="token-1", questions=questions
            )


class StartBackgroundGenerationTests:
    async def test_schedules_a_background_task(self, service):
        with patch.object(
            service, "_generate_answers_background", new=AsyncMock()
        ) as background_mock:
            task = service._start_background_generation(
                service._build_session(
                    "token-1", 5, "mid", "Backend Engineer", "req", "30m",
                    "range", [question()],
                )
            )
            await task

        background_mock.assert_called_once_with(
            interview_token="token-1", questions=[question()]
        )


class CreateSessionTests:
    async def test_creates_session_and_schedules_background_generation(
        self, service, repo_hr_session
    ):
        with patch.object(service, "_start_background_generation", new=MagicMock()):
            response = await service.create_session(job_data(), hr_id=5)

        assert response.status_code == 201
        repo_hr_session.create_session.assert_called_once()

    async def test_returns_500_when_no_questions_generated(
        self, service, gemini_service
    ):
        gemini_service.generate_questions_for_hr.return_value = []

        with patch.object(service, "_start_background_generation", new=MagicMock()):
            response = await service.create_session(job_data(), hr_id=5)

        assert response.status_code == 500

    async def test_returns_500_when_persisting_fails(self, service, repo_hr_session):
        repo_hr_session.create_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with patch.object(service, "_start_background_generation", new=MagicMock()):
            response = await service.create_session(job_data(), hr_id=5)

        assert response.status_code == 500


class UpdateQuestionTests:
    async def test_rejects_unauthorized_or_missing_hr_session(
        self, service, validator
    ):
        validator.validate_and_sync_hr_session.side_effect = ValueError(
            "Interview not found or unauthorized."
        )

        response = await service.update_question(
            interview_token="token-1", hr_id=5, question_id="q1",
            update_data=update_data(),
        )

        assert response.status_code == 404

    async def test_rejects_unknown_question(self, service):
        response = await service.update_question(
            interview_token="token-1", hr_id=5, question_id="missing-q",
            update_data=update_data(),
        )

        assert response.status_code == 404

    async def test_regenerates_ideal_answer_when_question_text_changes(
        self, service, gemini_service, repo_hr_session
    ):
        response = await service.update_question(
            interview_token="token-1", hr_id=5, question_id="q1",
            update_data=update_data(question="A completely new question?"),
        )

        assert response.status_code == 200
        gemini_service.generate_best_answer.assert_called_once()
        repo_hr_session.update_question.assert_called_once()

    async def test_updates_metadata_without_regenerating_when_text_unchanged(
        self, service, gemini_service, repo_hr_session
    ):
        response = await service.update_question(
            interview_token="token-1", hr_id=5, question_id="q1",
            update_data=update_data(media_type="video", time_limit=60),
        )

        assert response.status_code == 200
        gemini_service.generate_best_answer.assert_not_called()
        repo_hr_session.update_question.assert_called_once()

    async def test_returns_500_on_unexpected_error(self, service, repo_hr_session):
        repo_hr_session.update_question.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.update_question(
            interview_token="token-1", hr_id=5, question_id="q1",
            update_data=update_data(media_type="video"),
        )

        assert response.status_code == 500


class GetAllBasicQuestionsTests:
    async def test_rejects_when_session_missing(self, service, validator):
        validator.validate_and_sync_hr_session.return_value = None

        response = await service.get_all_basic_questions(
            interview_token="token-1", hr_id=5
        )

        assert response.status_code == 404

    async def test_returns_basic_question_fields(self, service):
        response = await service.get_all_basic_questions(
            interview_token="token-1", hr_id=5
        )

        assert response.status_code == 200

    async def test_propagates_unexpected_errors(self, service, validator):
        validator.validate_and_sync_hr_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.get_all_basic_questions(
                interview_token="token-1", hr_id=5
            )


class GetQuestionAnswerTests:
    async def test_rejects_when_session_missing(self, service, validator):
        validator.validate_and_sync_hr_session.return_value = None

        response = await service.get_question_answer(
            interview_token="token-1", user_email="alice@example.com", index=0, hr_id=5
        )

        assert response.status_code == 404

    async def test_rejects_when_client_session_missing(
        self, service, repo_client_session
    ):
        repo_client_session.get_client_session.return_value = None

        response = await service.get_question_answer(
            interview_token="token-1", user_email="alice@example.com", index=0, hr_id=5
        )

        assert response.status_code == 404

    async def test_rejects_when_answer_not_found_for_index(
        self, service, repo_client_session
    ):
        repo_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[]
        )

        response = await service.get_question_answer(
            interview_token="token-1", user_email="alice@example.com", index=0, hr_id=5
        )

        assert response.status_code == 404

    async def test_returns_transcript_fields_for_a_video_answer(
        self, service, repo_client_session
    ):
        repo_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[
                SimpleNamespace(
                    question_index=0,
                    media_type="video",
                    media_id="media-1",
                    transcript="My transcript.",
                )
            ]
        )

        response = await service.get_question_answer(
            interview_token="token-1", user_email="alice@example.com", index=0, hr_id=5
        )

        assert response.status_code == 200

    async def test_returns_text_fields_for_a_text_answer(
        self, service, repo_client_session
    ):
        repo_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[
                SimpleNamespace(
                    question_index=0, media_type="text", answer_text="My answer."
                )
            ]
        )

        response = await service.get_question_answer(
            interview_token="token-1", user_email="alice@example.com", index=0, hr_id=5
        )

        assert response.status_code == 200

    async def test_rejects_unsupported_media_type(self, service, repo_client_session):
        repo_client_session.get_client_session.return_value = SimpleNamespace(
            answers=[SimpleNamespace(question_index=0, media_type="pdf")]
        )

        response = await service.get_question_answer(
            interview_token="token-1", user_email="alice@example.com", index=0, hr_id=5
        )

        assert response.status_code == 400

    async def test_propagates_unexpected_errors(self, service, validator):
        validator.validate_and_sync_hr_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.get_question_answer(
                interview_token="token-1",
                user_email="alice@example.com",
                index=0,
                hr_id=5,
            )
