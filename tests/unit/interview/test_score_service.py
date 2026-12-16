"""
Full-scenario unit tests for InterviewScoreService
(backend/domain_services/interview_services/score_service.py).

Uses real DTOs (QuestionSessionDTO, WorkFlowDTO, UserDashboardDto, ...)
since this service does nontrivial math and mutation on their fields.

NOTE - confirmed production bug: `end_session()` calls
`self._build_response(summary=summary)` on its success path, but
`_build_response` is never defined anywhere on InterviewScoreService (nor
inherited). Every successful end_session() call raises AttributeError,
which the method's own `except Exception` handler then turns into a
500 error response -- so end_session() can NEVER return a 200 success in
its current state. This is captured below as an `xfail(strict=True)` so
it surfaces in test output without blocking the suite; remove the xfail
once `_build_response` is implemented (and strict=True will force an
XPASS failure if someone forgets to).
"""
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.interview_services.score_service import (
    InterviewScoreService,
)
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.dtos.question_evaluation_dto import QuestionEvaluationDTO
from backend.dtos.user_dashboard_dto import UserDashboardDto
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum


def body(response):
    return json.loads(response.body)


def make_question(question_id, similarity_score):
    return QuestionSessionDTO(
        question_id=question_id,
        question_index=0,
        question="Q?",
        evaluation=QuestionEvaluationDTO(similarity_score=similarity_score),
    )


def make_session(questions, user_id=7):
    return InterviewSessionDTO(
        session_id="session-1",
        user_id=user_id,
        job_title="Backend Engineer",
        level="mid",
        questions=questions,
        current_question_index=0,
    )


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_session = AsyncMock(
        return_value=make_session([make_question("q1", 8.0)])
    )
    return v


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.save_question = AsyncMock()
    repo.save_session_summary = AsyncMock()
    return repo


@pytest.fixture
def repo_user_dashboard():
    repo = AsyncMock()
    repo.get_dashboard = AsyncMock(return_value=None)
    repo.save_dashboard = AsyncMock()
    return repo


@pytest.fixture
def service(validator, repo_session_interview, repo_user_dashboard):
    return InterviewScoreService(
        validator=validator,
        repo_session_interview=repo_session_interview,
        repo_user_dashboard=repo_user_dashboard,
    )


class CalculateScoreTests:
    async def test_rejects_when_no_questions_evaluated(self, service, validator):
        validator.validate_and_sync_session.return_value = make_session(
            [make_question("q1", None), make_question("q2", None)]
        )

        response = await service.calculate_score(
            session_id="session-1", user_id="7"
        )

        assert response.status_code == 404
        assert body(response)["error"] == "No evaluated questions found."

    async def test_computes_final_score_from_evaluated_questions(
        self, service, validator
    ):
        validator.validate_and_sync_session.return_value = make_session(
            [
                make_question("q1", 8.0),
                make_question("q2", 6.0),
                make_question("q3", None),  # unanswered, excluded from scoring
            ]
        )

        response = await service.calculate_score(
            session_id="session-1", user_id="7"
        )

        assert response.status_code == 200
        data = body(response)["data"]
        assert data["session_id"] == "session-1"
        assert data["answered_questions"] == 2
        # (8.0 + 6.0) / (2 * 10) * 100 = 70.0
        assert data["final_score"] == 70.0
        assert data["question_scores"] == [
            {"question_index": 0, "score": 8.0},
            {"question_index": 0, "score": 6.0},
        ]

    async def test_returns_500_on_unexpected_error(self, service, validator):
        validator.validate_and_sync_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.calculate_score(
            session_id="session-1", user_id="7"
        )

        assert response.status_code == 500
        assert "mongo unavailable" in body(response)["error"]


class CalculateSessionSummaryTests:
    """Direct tests of the private helper, since end_session() can't
    currently reach its own success path (see module docstring)."""

    async def test_raises_when_no_questions_evaluated(self, service):
        session = make_session(
            [make_question("q1", None), make_question("q2", None)]
        )

        with pytest.raises(ValueError, match="No evaluated questions found."):
            await service._calculate_session_summary(session)

    async def test_computes_accuracy_and_final_score(self, service):
        session = make_session(
            [
                make_question("q1", 8.0),
                make_question("q2", 6.0),
                make_question("q3", None),
            ]
        )

        summary = await service._calculate_session_summary(session)

        assert summary.total_questions == 3
        assert summary.answered_questions == 2
        assert summary.final_score == 70.0
        assert summary.accuracy == 7.0  # (8.0 + 6.0) / 2


class CompleteQuestionsWorkflowTests:
    async def test_marks_only_evaluated_questions_complete(
        self, service, repo_session_interview
    ):
        scored = make_question("q1", 8.0)
        unscored = make_question("q2", None)
        session = make_session([scored, unscored])

        await service._complete_questions_workflow(session)

        assert scored.workflow.score.status == WorkFlowStatusEnum.COMPLETED
        assert scored.workflow.status == WorkFlowStatusEnum.COMPLETED
        assert scored.workflow.current_stage == WorkFlowStageEnum.SCORE
        assert unscored.workflow.status == WorkFlowStatusEnum.PENDING

        repo_session_interview.save_question.assert_called_once_with(
            session_id="session-1", question=scored
        )


class UpdateDashboardTests:
    async def test_creates_dashboard_when_none_exists(
        self, service, repo_user_dashboard
    ):
        session = make_session([make_question("q1", 8.0)])
        summary = type(
            "Summary",
            (),
            {
                "total_questions": 1,
                "answered_questions": 1,
                "final_score": 80.0,
                "accuracy": 8.0,
                "completed_at": datetime.now(timezone.utc),
            },
        )()
        repo_user_dashboard.get_dashboard.return_value = None

        await service._update_dashboard(session, summary)

        repo_user_dashboard.save_dashboard.assert_called_once()
        saved_dashboard = repo_user_dashboard.save_dashboard.call_args.args[0]
        assert saved_dashboard.total_interviews == 1
        assert saved_dashboard.total_questions == 1
        assert saved_dashboard.answered_questions == 1
        assert saved_dashboard.avg_score == 80.0
        assert saved_dashboard.accuracy == 8.0

    async def test_updates_running_average_for_existing_dashboard(
        self, service, repo_user_dashboard
    ):
        existing = UserDashboardDto(
            user_id=7,
            total_interviews=1,
            total_questions=5,
            answered_questions=4,
            avg_score=60.0,
            accuracy=6.0,
        )
        repo_user_dashboard.get_dashboard.return_value = existing

        session = make_session([make_question("q1", 8.0)])
        summary = type(
            "Summary",
            (),
            {
                "total_questions": 2,
                "answered_questions": 2,
                "final_score": 80.0,
                "accuracy": 8.0,
                "completed_at": datetime.now(timezone.utc),
            },
        )()

        await service._update_dashboard(session, summary)

        saved_dashboard = repo_user_dashboard.save_dashboard.call_args.args[0]
        assert saved_dashboard.total_interviews == 2
        assert saved_dashboard.total_questions == 7
        assert saved_dashboard.answered_questions == 6
        # (60.0 * 1 + 80.0) / 2 = 70.0
        assert saved_dashboard.avg_score == 70.0
        # (6.0 * 1 + 8.0) / 2 = 7.0
        assert saved_dashboard.accuracy == 7.0


class EndSessionTests:
    async def test_rejects_when_no_questions_evaluated(self, service, validator):
        validator.validate_and_sync_session.return_value = make_session(
            [make_question("q1", None)]
        )

        response = await service.end_session(session_id="session-1", user_id="7")

        assert response.status_code == 404
        assert body(response)["error"] == "No evaluated questions found."

    async def test_returns_500_on_unexpected_error(
        self, service, repo_user_dashboard
    ):
        repo_user_dashboard.get_dashboard.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.end_session(session_id="session-1", user_id="7")

        assert response.status_code == 500
        assert "mongo unavailable" in body(response)["error"]

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "BUG: end_session() calls self._build_response(summary=...) on "
            "its success path, but _build_response is never defined on "
            "InterviewScoreService. Every successful call raises "
            "AttributeError, caught by the method's own except-Exception "
            "handler and turned into a 500. Remove this xfail once "
            "_build_response is implemented."
        ),
    )
    async def test_returns_200_with_summary_on_success(self, service):
        response = await service.end_session(session_id="session-1", user_id="7")

        assert response.status_code == 200
