"""
Full-scenario unit tests for InterviewSessionService
(backend/domain_services/interview_services/interview_session_service.py).

This is the largest/most complex service in the project: real asyncio
background tasks, a semaphore-bounded gather, and a retry/backoff path.
Strategy:
  - Every private helper is tested directly and in isolation (they are
    the actual units of business logic here).
  - `asyncio.sleep` is patched out wherever the real code sleeps (retry
    backoff, the 15s pre-generation delay) so the suite stays fast and
    deterministic.
  - The two public orchestrators (`create_session`, `start_session`) are
    tested with `_start_background_generation` patched to a no-op, since
    that method's own job (fire-and-forget asyncio.create_task scheduling)
    is tested separately and real background tasks must never be left
    dangling across a test's event loop.
"""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from opentelemetry.trace import StatusCode

from backend.domain_services.interview_services.interview_session_service import (
    InterviewSessionService,
)
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum

MODULE = "backend.domain_services.interview_services.interview_session_service"


def job_data(job_title="Backend Engineer", level="mid", description="Build APIs."):
    return SimpleNamespace(
        job_title=job_title, level=level, description=description
    )


def make_question(question_id="q1", question_index=0, question="Q?"):
    return QuestionSessionDTO(
        question_id=question_id, question_index=question_index, question=question
    )


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_session = AsyncMock(return_value=True)
    return v


@pytest.fixture
def gemini_service():
    service = AsyncMock()
    service.generate_interview_questions = AsyncMock(
        return_value=[{"question": "Tell me about yourself."}]
    )
    service.generate_best_answer = AsyncMock(
        return_value={"answer": "A strong model answer."}
    )
    return service


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.create_session = AsyncMock()
    repo.save_question = AsyncMock()
    return repo


@pytest.fixture
def repo_session():
    repo = AsyncMock()
    repo.add_user_session_id = AsyncMock()
    repo.set_current_question_index = AsyncMock()
    repo.set_session_status = AsyncMock()
    return repo


@pytest.fixture
def service(validator, gemini_service, repo_session_interview, repo_session):
    return InterviewSessionService(
        validator=validator,
        gemini_service=gemini_service,
        repo_session_interview=repo_session_interview,
        repo_session=repo_session,
    )


class ExtractRetryDelayTests:
    def test_extracts_delay_from_matching_message(self, service):
        delay = service._extract_retry_delay(
            "429 Too Many Requests. retry_delay { seconds: 42 }"
        )

        assert delay == 42

    def test_defaults_to_forty_seconds_without_a_match(self, service):
        delay = service._extract_retry_delay("Some unrelated error message")

        assert delay == 40


class GenerateBestAnswerTests:
    async def test_returns_the_generated_answer(self, service, gemini_service):
        answer = await service._generate_best_answer(make_question())

        assert answer == "A strong model answer."
        gemini_service.generate_best_answer.assert_called_once_with("Q?")

    async def test_propagates_cancellation(self, service, gemini_service):
        gemini_service.generate_best_answer.side_effect = asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await service._generate_best_answer(make_question())

    async def test_propagates_unexpected_errors(self, service, gemini_service):
        gemini_service.generate_best_answer.side_effect = RuntimeError("gemini down")

        with pytest.raises(RuntimeError):
            await service._generate_best_answer(make_question())


class GenerateQuestionsTests:
    async def test_returns_generated_questions(self, service, gemini_service):
        questions = await service._generate_questions(job_data())

        assert questions == [{"question": "Tell me about yourself."}]
        gemini_service.generate_interview_questions.assert_called_once_with(
            role="Backend Engineer", level="mid", job_description="Build APIs."
        )

    async def test_raises_when_no_questions_are_returned(
        self, service, gemini_service
    ):
        gemini_service.generate_interview_questions.return_value = []

        with pytest.raises(ValueError, match="No questions generated."):
            await service._generate_questions(job_data())

    async def test_propagates_cancellation(self, service, gemini_service):
        gemini_service.generate_interview_questions.side_effect = (
            asyncio.CancelledError()
        )

        with pytest.raises(asyncio.CancelledError):
            await service._generate_questions(job_data())

    async def test_propagates_unexpected_errors(self, service, gemini_service):
        gemini_service.generate_interview_questions.side_effect = RuntimeError(
            "gemini down"
        )

        with pytest.raises(RuntimeError):
            await service._generate_questions(job_data())


class SaveGeneratedAnswerTests:
    async def test_marks_generation_complete_and_saves(
        self, service, repo_session_interview
    ):
        question = make_question()

        await service._save_generated_answer(
            session_id="session-1", question=question, answer="The answer."
        )

        assert question.best_model_answer == "The answer."
        assert question.workflow.generation.status == WorkFlowStatusEnum.COMPLETED
        assert question.workflow.current_stage == WorkFlowStageEnum.UPLOAD
        assert question.workflow.status == WorkFlowStatusEnum.PROCESSING
        repo_session_interview.save_question.assert_called_once_with(
            session_id="session-1", question=question, session=None
        )

    async def test_propagates_repository_errors(self, service, repo_session_interview):
        repo_session_interview.save_question.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service._save_generated_answer(
                session_id="session-1", question=make_question(), answer="x"
            )


class MarkGenerationRetryingTests:
    async def test_marks_generation_retrying_and_saves(
        self, service, repo_session_interview
    ):
        question = make_question()

        await service._mark_generation_retrying(
            session_id="session-1", question=question
        )

        assert question.workflow.generation.status == WorkFlowStatusEnum.RETRYING
        repo_session_interview.save_question.assert_called_once_with(
            session_id="session-1", question=question
        )


class MarkGenerationFailedTests:
    async def test_marks_generation_failed_and_saves(
        self, service, repo_session_interview
    ):
        question = make_question()

        await service._mark_generation_failed(
            session_id="session-1", question=question
        )

        assert question.workflow.generation.status == WorkFlowStatusEnum.FAILED
        repo_session_interview.save_question.assert_called_once_with(
            session_id="session-1", question=question, session=None
        )


class ProcessQuestionTests:
    """
    The retry loop is `for attempt in range(1)`: exactly one attempt ever
    runs, so a failure always produces BOTH a 'retrying' transition
    (attempt == 0) AND a final 'failed' transition in the same call --
    there is no second attempt despite the retry-delay computation.
    """

    async def test_saves_answer_on_first_successful_attempt(self, service):
        question = make_question()

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            await service._process_question(
                semaphore=asyncio.Semaphore(2),
                session_id="session-1",
                question=question,
            )

        assert question.best_model_answer == "A strong model answer."
        assert question.workflow.generation.status == WorkFlowStatusEnum.COMPLETED

    async def test_marks_retrying_then_failed_on_a_single_failed_attempt(
        self, service, gemini_service
    ):
        gemini_service.generate_best_answer.side_effect = RuntimeError(
            "temporary failure"
        )
        question = make_question()

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()):
            await service._process_question(
                semaphore=asyncio.Semaphore(2),
                session_id="session-1",
                question=question,
            )

        # Both transitions happened on the lone attempt.
        assert question.workflow.generation.status == WorkFlowStatusEnum.FAILED

    async def test_uses_extracted_retry_delay_for_quota_errors(
        self, service, gemini_service
    ):
        gemini_service.generate_best_answer.side_effect = RuntimeError(
            "429 quota exceeded. retry_delay { seconds: 7 }"
        )
        question = make_question()

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()) as sleep_mock:
            await service._process_question(
                semaphore=asyncio.Semaphore(2),
                session_id="session-1",
                question=question,
            )

        sleep_mock.assert_awaited_once_with(7)

    async def test_propagates_cancellation_without_marking_failed(
        self, service, gemini_service
    ):
        gemini_service.generate_best_answer.side_effect = asyncio.CancelledError()
        question = make_question()

        with pytest.raises(asyncio.CancelledError):
            await service._process_question(
                semaphore=asyncio.Semaphore(2),
                session_id="session-1",
                question=question,
            )

        assert question.workflow.generation.status == WorkFlowStatusEnum.PENDING


class GenerateAnswersBackgroundTests:
    async def test_returns_early_for_an_empty_question_list(self, service):
        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()) as sleep_mock:
            await service._generate_answers_background(
                session_id="session-1", questions=[]
            )

        sleep_mock.assert_not_awaited()

    async def test_processes_every_question_concurrently(self, service):
        questions = [make_question("q1", 0), make_question("q2", 1)]

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()), patch.object(
            service, "_process_question", new=AsyncMock()
        ) as process_mock:
            await service._generate_answers_background(
                session_id="session-1", questions=questions
            )

        assert process_mock.await_count == 2

    async def test_tolerates_individual_question_failures(self, service):
        questions = [make_question("q1", 0), make_question("q2", 1)]

        async def flaky(semaphore, session_id, question):
            if question.question_id == "q1":
                raise RuntimeError("boom")

        with patch(f"{MODULE}.asyncio.sleep", new=AsyncMock()), patch.object(
            service, "_process_question", new=AsyncMock(side_effect=flaky)
        ):
            # Must not raise: failures are gathered, not propagated.
            await service._generate_answers_background(
                session_id="session-1", questions=questions
            )


class BuildQuestionsTests:
    async def test_builds_one_dto_per_ai_question_in_order(self, service):
        ai_questions = [
            {"question": "Tell me about yourself."},
            {"question": "Why this role?"},
        ]

        questions = await service._build_questions(ai_questions)

        assert [q.question for q in questions] == [
            "Tell me about yourself.",
            "Why this role?",
        ]
        assert [q.question_index for q in questions] == [0, 1]
        assert all(q.best_model_answer is None for q in questions)
        # Each question gets a distinct generated id.
        assert len({q.question_id for q in questions}) == 2


class BuildSessionTests:
    def test_builds_a_session_dto_from_inputs(self, service):
        questions = [make_question()]

        session = service._build_session(
            session_id="session-1",
            user_id="user-1",
            job_data=job_data(),
            questions=questions,
        )

        assert session.session_id == "session-1"
        assert session.user_id == "user-1"
        assert session.job_title == "Backend Engineer"
        assert session.level == "mid"
        assert session.questions == questions
        assert session.current_question_index == 0


class SaveSessionTests:
    async def test_persists_the_session(self, service, repo_session_interview):
        session = service._build_session(
            "session-1", "user-1", job_data(), [make_question()]
        )

        await service._save_session(session)

        repo_session_interview.create_session.assert_called_once_with(session)

    async def test_propagates_repository_errors(
        self, service, repo_session_interview
    ):
        repo_session_interview.create_session.side_effect = RuntimeError(
            "mongo unavailable"
        )
        session = service._build_session(
            "session-1", "user-1", job_data(), [make_question()]
        )

        with pytest.raises(RuntimeError):
            await service._save_session(session)


class CacheSessionTests:
    async def test_registers_the_session_in_redis(self, service, repo_session):
        session = service._build_session(
            "session-1", "user-1", job_data(), [make_question()]
        )

        await service._cache_session(session)

        repo_session.add_user_session_id.assert_called_once_with(
            "user-1", "session-1"
        )
        repo_session.set_current_question_index.assert_called_once_with(
            "session-1", 0
        )

    async def test_propagates_redis_errors(self, service, repo_session):
        repo_session.add_user_session_id.side_effect = RuntimeError(
            "redis unavailable"
        )
        session = service._build_session(
            "session-1", "user-1", job_data(), [make_question()]
        )

        with pytest.raises(RuntimeError):
            await service._cache_session(session)


class OnBackgroundTaskDoneTests:
    async def test_discards_a_cancelled_task_without_error(self, service):
        async def never_runs():
            await asyncio.sleep(100)

        task = asyncio.create_task(never_runs())
        service._background_tasks.add(task)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        service._on_background_task_done(task)

        assert task not in service._background_tasks

    async def test_discards_a_successfully_completed_task(self, service):
        async def succeeds():
            return "ok"

        task = asyncio.create_task(succeeds())
        service._background_tasks.add(task)
        await task

        service._on_background_task_done(task)

        assert task not in service._background_tasks

    async def test_records_a_failed_background_task_without_raising(self, service):
        async def fails():
            raise RuntimeError("background failure")

        task = asyncio.create_task(fails())
        service._background_tasks.add(task)
        try:
            await task
        except RuntimeError:
            pass

        service._on_background_task_done(task)  # must not raise

        assert task not in service._background_tasks


class StartBackgroundGenerationTests:
    async def test_schedules_and_tracks_a_background_task(self, service):
        with patch.object(
            service, "_generate_answers_background", new=AsyncMock()
        ) as background_mock:
            service._start_background_generation(
                service._build_session(
                    "session-1", "user-1", job_data(), [make_question()]
                )
            )

            assert len(service._background_tasks) == 1
            # Await the scheduled task, then yield once more so its
            # done-callback (which removes it from _background_tasks)
            # has definitely run before we assert on it.
            (scheduled_task,) = service._background_tasks
            await scheduled_task
            await asyncio.sleep(0)

        background_mock.assert_called_once_with("session-1", [make_question()])
        assert len(service._background_tasks) == 0


class CreateSessionTests:
    async def test_creates_session_and_schedules_background_generation(
        self, service, repo_session_interview, repo_session
    ):
        with patch.object(
            service, "_start_background_generation", new=MagicMock()
        ) as start_mock:
            response = await service.create_session(
                job_data=job_data(), user={"user_id": "user-1"}
            )

        assert response.status_code == 201
        repo_session_interview.create_session.assert_called_once()
        repo_session.add_user_session_id.assert_called_once()
        start_mock.assert_called_once()

    async def test_returns_500_when_no_questions_are_generated(
        self, service, gemini_service
    ):
        gemini_service.generate_interview_questions.return_value = []

        with patch.object(service, "_start_background_generation", new=MagicMock()):
            response = await service.create_session(
                job_data=job_data(), user={"user_id": "user-1"}
            )

        assert response.status_code == 500

    async def test_returns_500_when_persisting_the_session_fails(
        self, service, repo_session_interview
    ):
        repo_session_interview.create_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with patch.object(service, "_start_background_generation", new=MagicMock()):
            response = await service.create_session(
                job_data=job_data(), user={"user_id": "user-1"}
            )

        assert response.status_code == 500

    async def test_propagates_cancellation(self, service, gemini_service):
        gemini_service.generate_interview_questions.side_effect = (
            asyncio.CancelledError()
        )

        with pytest.raises(asyncio.CancelledError):
            await service.create_session(
                job_data=job_data(), user={"user_id": "user-1"}
            )


class StartSessionTests:
    async def test_rejects_invalid_or_unauthorized_session(self, service, validator):
        validator.validate_and_sync_session.return_value = False

        response = await service.start_session(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 404

    async def test_activates_a_valid_session(self, service, repo_session):
        response = await service.start_session(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 200
        repo_session.set_session_status.assert_called_once_with(
            "session-1", "active"
        )
        repo_session.set_current_question_index.assert_called_once_with(
            "session-1", 0
        )

    async def test_propagates_cancellation(self, service, validator):
        validator.validate_and_sync_session.side_effect = asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await service.start_session(session_id="session-1", user_id="user-1")

    async def test_returns_500_on_unexpected_error(self, service, repo_session):
        repo_session.set_session_status.side_effect = RuntimeError(
            "redis unavailable"
        )

        response = await service.start_session(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 500
