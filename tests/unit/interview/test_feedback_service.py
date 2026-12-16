"""
Full-scenario unit tests for InterviewFeedbackService
(backend/domain_services/interview_services/feedback_service.py).

Uses the real session/question dataclasses (QuestionSessionDTO etc.) since
the method under test mutates question.evaluation / question.workflow
fields directly -- a SimpleNamespace fake would hide typos in those
attribute paths instead of catching them.
"""
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.domain_services.interview_services.feedback_service import (
    InterviewFeedbackService,
)
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_answer_dto import QuestionAnswerDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum


def body(response):
    return json.loads(response.body)


def make_question(
    question_id="q1",
    transcript="My answer.",
    best_model_answer="The ideal answer.",
):
    return QuestionSessionDTO(
        question_id=question_id,
        question_index=0,
        question="Tell me about yourself.",
        best_model_answer=best_model_answer,
        answer=QuestionAnswerDTO(transcript=transcript),
    )


def make_session(questions):
    return InterviewSessionDTO(
        session_id="session-1",
        user_id=7,
        job_title="Backend Engineer",
        level="mid",
        questions=questions,
        current_question_index=0,
    )


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_session = AsyncMock(
        return_value=make_session([make_question()])
    )
    return v


@pytest.fixture
def gemini_service():
    service = MagicMock()
    # analyze_similarity_score is a *sync* method on GeminiAIService.
    service.analyze_similarity_score = MagicMock(return_value=8.5)
    service.generate_feedback = AsyncMock(
        return_value={
            "strengths": "Clear communication.",
            "weaknesses": "Could be more specific.",
            "constructive_feedback": "Add concrete examples.",
        }
    )
    return service


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.save_question = AsyncMock()
    return repo


@pytest.fixture
def service(validator, gemini_service, repo_session_interview):
    return InterviewFeedbackService(
        validator=validator,
        gemini_service=gemini_service,
        repo_session_interview=repo_session_interview,
    )


class GetFeedbackTests:
    async def test_rejects_when_question_not_found(self, service):
        response = await service.get_feedback(
            session_id="session-1", question_id="missing-q", user_id="7"
        )

        assert response.status_code == 400
        assert body(response)["error"] == "Question not found."

    async def test_rejects_when_transcript_missing(self, service, validator):
        validator.validate_and_sync_session.return_value = make_session(
            [make_question(transcript=None)]
        )

        response = await service.get_feedback(
            session_id="session-1", question_id="q1", user_id="7"
        )

        assert response.status_code == 400
        assert body(response)["error"] == "Transcript not found."

    async def test_rejects_when_best_model_answer_missing(
        self, service, validator
    ):
        validator.validate_and_sync_session.return_value = make_session(
            [make_question(best_model_answer=None)]
        )

        response = await service.get_feedback(
            session_id="session-1", question_id="q1", user_id="7"
        )

        assert response.status_code == 400
        assert body(response)["error"] == "Best Model answer not found."

    async def test_generates_feedback_and_updates_evaluation(
        self, service, validator, gemini_service, repo_session_interview
    ):
        question = make_question()
        validator.validate_and_sync_session.return_value = make_session(
            [question]
        )

        response = await service.get_feedback(
            session_id="session-1", question_id="q1", user_id="7"
        )

        assert response.status_code == 200
        data = body(response)["data"]
        assert data["question_id"] == "q1"
        assert data["user_answer"] == "My answer."
        assert data["similarity_score"] == 8.5
        assert data["feedback"]["strengths"] == "Clear communication."

        gemini_service.analyze_similarity_score.assert_called_once_with(
            answer="My answer.", model_answer="The ideal answer."
        )
        gemini_service.generate_feedback.assert_called_once_with(
            user_answer="My answer.",
            question="Tell me about yourself.",
            ideal_answer="The ideal answer.",
        )

        assert question.evaluation.strengths == "Clear communication."
        assert question.evaluation.weaknesses == "Could be more specific."
        assert question.evaluation.similarity_score == 8.5
        assert question.workflow.evaluation.status == WorkFlowStatusEnum.COMPLETED
        assert question.workflow.current_stage == WorkFlowStageEnum.SCORE
        assert question.workflow.status == WorkFlowStatusEnum.PROCESSING

        repo_session_interview.save_question.assert_called_once_with(
            session_id="session-1", question=question
        )

    async def test_returns_500_when_an_unexpected_error_occurs(
        self, service, repo_session_interview
    ):
        repo_session_interview.save_question.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.get_feedback(
            session_id="session-1", question_id="q1", user_id="7"
        )

        assert response.status_code == 500
        assert "mongo unavailable" in body(response)["error"]
