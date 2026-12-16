"""
Full-scenario unit tests for HRScoreService
(backend/domain_services/hr_services/client_interview_services/hr_score_service.py).
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.domain_services.hr_services.client_interview_services.hr_score_service import (
    HRScoreService,
)
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO
from backend.dtos.hr_dtos.hr_question_answer_dto import HRQuestionAnswerDTO
from backend.dtos.hr_dtos.hr_question_session_dto import HRQuestionSessionDTO


def question(question_id="q1", ideal_answer="The ideal answer."):
    return HRQuestionSessionDTO(
        question_id=question_id,
        question_index=0,
        question="Q?",
        time_limit=120,
        ideal_answer=ideal_answer,
    )


def video_answer(question_id="q1", transcript="My answer.", similarity_score=None):
    return HRQuestionAnswerDTO(
        question_id=question_id,
        question_index=0,
        media_type="video",
        transcript=transcript,
        similarity_score=similarity_score,
    )


def text_answer(question_id="q1", answer_text="My answer.", similarity_score=None):
    return HRQuestionAnswerDTO(
        question_id=question_id,
        question_index=0,
        media_type="text",
        answer_text=answer_text,
        similarity_score=similarity_score,
    )


def session(answers, interview_token="token-1", user_email="alice@example.com"):
    return ClientSessionDTO(
        interview_token=interview_token,
        hr_id=5,
        username="Alice",
        user_email=user_email,
        login_time="2024-01-01T00:00:00Z",
        answers=answers,
    )


@pytest.fixture
def repo_client_session():
    repo = AsyncMock()
    repo.get_client_session = AsyncMock(return_value=session([video_answer()]))
    repo.save_similarity_score = AsyncMock()
    repo.save_overall_score = AsyncMock()
    return repo


@pytest.fixture
def repo_hr_session():
    repo = AsyncMock()
    repo.get_session = AsyncMock(
        return_value=SimpleNamespace(questions=[question()])
    )
    return repo


@pytest.fixture
def gemini_service():
    service = MagicMock()
    service.analyze_similarity_score_hr = MagicMock(return_value=8.0)
    return service


@pytest.fixture
def service(repo_client_session, repo_hr_session, gemini_service):
    return HRScoreService(
        repo_client_session=repo_client_session,
        repo_hr_session=repo_hr_session,
        gemini_service=gemini_service,
    )


class ValidateSessionTests:
    async def test_raises_when_session_missing(self, service, repo_client_session):
        repo_client_session.get_client_session.return_value = None

        with pytest.raises(ValueError, match="Client session not found."):
            await service._validate_session(
                interview_token="token-1", user_email="alice@example.com"
            )

    async def test_returns_session_when_present(self, service):
        result = await service._validate_session(
            interview_token="token-1", user_email="alice@example.com"
        )

        assert isinstance(result, ClientSessionDTO)


class EnsureSimilarityScoresTests:
    async def test_raises_when_interview_missing(self, service, repo_hr_session):
        repo_hr_session.get_session.return_value = None

        with pytest.raises(ValueError, match="Interview session not found."):
            await service._ensure_similarity_scores(session([video_answer()]))

    async def test_skips_already_evaluated_answers(self, service, gemini_service):
        await service._ensure_similarity_scores(
            session([video_answer(similarity_score=9.0)])
        )

        gemini_service.analyze_similarity_score_hr.assert_not_called()

    async def test_raises_when_answer_question_not_in_interview(self, service):
        await_session = session([video_answer(question_id="missing-q")])

        with pytest.raises(ValueError, match="Question 'missing-q' not found."):
            await service._ensure_similarity_scores(await_session)

    async def test_skips_when_candidate_answer_is_empty(
        self, service, gemini_service
    ):
        await service._ensure_similarity_scores(
            session([video_answer(transcript=None)])
        )

        gemini_service.analyze_similarity_score_hr.assert_not_called()

    async def test_skips_when_question_has_no_ideal_answer(
        self, service, repo_hr_session, gemini_service
    ):
        repo_hr_session.get_session.return_value = SimpleNamespace(
            questions=[question(ideal_answer=None)]
        )

        await service._ensure_similarity_scores(session([video_answer()]))

        gemini_service.analyze_similarity_score_hr.assert_not_called()

    async def test_scores_a_video_answer_using_its_transcript(
        self, service, gemini_service, repo_client_session
    ):
        answer = video_answer(transcript="My transcript.")

        await service._ensure_similarity_scores(session([answer]))

        gemini_service.analyze_similarity_score_hr.assert_called_once_with(
            answer="My transcript.", ideal_answer="The ideal answer."
        )
        assert answer.similarity_score == 8.0
        repo_client_session.save_similarity_score.assert_called_once_with(
            interview_token="token-1",
            user_email="alice@example.com",
            question_id="q1",
            similarity_score=8.0,
        )

    async def test_scores_a_text_answer_using_its_answer_text(
        self, service, gemini_service
    ):
        answer = text_answer(answer_text="My text answer.")

        await service._ensure_similarity_scores(session([answer]))

        gemini_service.analyze_similarity_score_hr.assert_called_once_with(
            answer="My text answer.", ideal_answer="The ideal answer."
        )

    async def test_propagates_gemini_errors(self, service, gemini_service):
        gemini_service.analyze_similarity_score_hr.side_effect = RuntimeError(
            "gemini down"
        )

        with pytest.raises(RuntimeError):
            await service._ensure_similarity_scores(session([video_answer()]))

    async def test_propagates_persistence_errors(
        self, service, repo_client_session
    ):
        repo_client_session.save_similarity_score.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service._ensure_similarity_scores(session([video_answer()]))


class CalculateScoreTests:
    async def test_raises_when_no_answers_evaluated(self, service):
        with pytest.raises(ValueError, match="No evaluated answers found."):
            await service._calculate_score(
                session([video_answer(similarity_score=None)])
            )

    async def test_averages_evaluated_answers(self, service):
        score = await service._calculate_score(
            session(
                [
                    video_answer("q1", similarity_score=8.0),
                    text_answer("q2", similarity_score=6.0),
                    video_answer("q3", similarity_score=None),
                ]
            )
        )

        assert score == 7.0


class SaveScoreTests:
    async def test_persists_the_overall_score(self, service, repo_client_session):
        client_session = session([video_answer(similarity_score=8.0)])

        await service._save_score(session=client_session, score=8.0)

        assert client_session.overall_score == 8.0
        repo_client_session.save_overall_score.assert_called_once_with(
            interview_token="token-1",
            user_email="alice@example.com",
            overall_score=8.0,
        )

    async def test_propagates_persistence_errors(self, service, repo_client_session):
        repo_client_session.save_overall_score.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service._save_score(
                session=session([video_answer()]), score=8.0
            )


class GetOverallScoreTests:
    async def test_raises_when_session_missing(self, service, repo_client_session):
        repo_client_session.get_client_session.return_value = None

        with pytest.raises(ValueError, match="Client session not found."):
            await service.get_overall_score(
                interview_token="token-1", user_email="alice@example.com"
            )

    async def test_raises_when_no_answers_can_be_evaluated(
        self, service, repo_client_session, repo_hr_session
    ):
        repo_client_session.get_client_session.return_value = session(
            [video_answer(transcript=None)]  # skipped: no candidate answer
        )

        with pytest.raises(ValueError, match="No evaluated answers found."):
            await service.get_overall_score(
                interview_token="token-1", user_email="alice@example.com"
            )

    async def test_computes_and_persists_the_overall_score(
        self, service, repo_client_session
    ):
        score = await service.get_overall_score(
            interview_token="token-1", user_email="alice@example.com"
        )

        assert score == 8.0
        repo_client_session.save_overall_score.assert_called_once()

    async def test_propagates_unexpected_errors(self, service, repo_client_session):
        repo_client_session.get_client_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        with pytest.raises(RuntimeError):
            await service.get_overall_score(
                interview_token="token-1", user_email="alice@example.com"
            )
