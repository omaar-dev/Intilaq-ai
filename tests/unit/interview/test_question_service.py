"""
Full-scenario unit tests for InterviewQuestionService
(backend/domain_services/interview_services/question_service.py).
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.domain_services.interview_services.question_service import (
    InterviewQuestionService,
)


def body(response):
    return json.loads(response.body)


def question(question_id, question_index, text):
    return SimpleNamespace(
        question=text, question_id=question_id, question_index=question_index
    )


def session_with(session_id="session-1", questions=None):
    return SimpleNamespace(
        session_id=session_id, questions=questions or []
    )


@pytest.fixture
def validator():
    v = AsyncMock()
    v.validate_and_sync_session = AsyncMock(return_value=True)
    return v


@pytest.fixture
def repo_session_interview():
    repo = AsyncMock()
    repo.get_user_session = AsyncMock(return_value=session_with())
    return repo


@pytest.fixture
def repo_session():
    repo = AsyncMock()
    repo.get_current_question_index = AsyncMock(return_value=0)
    return repo


@pytest.fixture
def service(validator, repo_session_interview, repo_session):
    return InterviewQuestionService(
        validator=validator,
        repo_session_interview=repo_session_interview,
        repo_session=repo_session,
    )


class GetQuestionsTests:
    async def test_rejects_invalid_or_unauthorized_session(
        self, service, validator, repo_session_interview
    ):
        validator.validate_and_sync_session.return_value = False

        response = await service.get_questions(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 404
        repo_session_interview.get_user_session.assert_not_called()

    async def test_returns_question_texts_for_valid_session(
        self, service, repo_session_interview
    ):
        repo_session_interview.get_user_session.return_value = session_with(
            session_id="session-1",
            questions=[
                question("q1", 0, "Tell me about yourself."),
                question("q2", 1, "Why this company?"),
            ],
        )

        response = await service.get_questions(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 200
        data = body(response)["data"]
        assert data["session_id"] == "session-1"
        assert data["questions"] == [
            "Tell me about yourself.",
            "Why this company?",
        ]

    async def test_returns_500_when_an_unexpected_error_occurs(
        self, service, repo_session_interview
    ):
        repo_session_interview.get_user_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.get_questions(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 500
        assert "mongo unavailable" in body(response)["error"]


class GetNextQuestionTests:
    async def test_rejects_invalid_or_unauthorized_session(
        self, service, validator
    ):
        validator.validate_and_sync_session.return_value = False

        response = await service.get_next_question(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 404

    async def test_returns_no_more_questions_when_exhausted(
        self, service, repo_session_interview, repo_session
    ):
        repo_session_interview.get_user_session.return_value = session_with(
            questions=[question("q1", 0, "Q1")]
        )
        repo_session.get_current_question_index.return_value = 1

        response = await service.get_next_question(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 200
        assert body(response)["data"]["message"] == "No more questions available."

    async def test_returns_the_current_question(
        self, service, repo_session_interview, repo_session
    ):
        repo_session_interview.get_user_session.return_value = session_with(
            questions=[
                question("q1", 0, "Q1"),
                question("q2", 1, "Q2"),
            ]
        )
        repo_session.get_current_question_index.return_value = 1

        response = await service.get_next_question(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 200
        data = body(response)["data"]
        assert data == {
            "question": "Q2",
            "question_id": "q2",
            "question_index": 1,
        }

    async def test_returns_500_when_an_unexpected_error_occurs(
        self, service, repo_session_interview
    ):
        repo_session_interview.get_user_session.side_effect = RuntimeError(
            "mongo unavailable"
        )

        response = await service.get_next_question(
            session_id="session-1", user_id="user-1"
        )

        assert response.status_code == 500
        assert "mongo unavailable" in body(response)["error"]
