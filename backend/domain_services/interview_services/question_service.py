
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import (
    InterviewValidatorService,
)
from backend.data_access.mongo.interview.interview_session_repository import (
    InterviewSessionRepository,
)
from backend.data_access.redis.session_redis_repository import (
    SessionRedisRepository,
)


tracer = trace.get_tracer("intilaqai.interview.questions")


class InterviewQuestionService:
    def __init__(
        self,
        validator: InterviewValidatorService,
        repo_session_interview: InterviewSessionRepository,
        repo_session: SessionRedisRepository,
    ):
        self.validator = validator
        self.repo_session_interview = repo_session_interview
        self.repo_session = repo_session

    async def get_questions(self, session_id: str, user_id: str):
        with tracer.start_as_current_span(
            "interview.questions.list"
        ) as span:
            try:
                is_valid = await self.validator.validate_and_sync_session(
                    session_id,
                    user_id,
                )

                if not is_valid:
                    span.set_attribute(
                        "interview.questions.outcome",
                        "not_found_or_unauthorized",
                    )
                    return error_response(
                        code=404,
                        error_message="Session not found or unauthorized",
                    )

                session = await self.repo_session_interview.get_user_session(
                    user_id,
                    session_id,
                )

                questions_only = [
                    question.question
                    for question in session.questions
                ]

                span.set_attribute(
                    "interview.questions.count",
                    len(questions_only),
                )
                span.set_attribute(
                    "interview.questions.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "session_id": session.session_id,
                        "questions": questions_only,
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to retrieve interview questions",
                    )
                )
                span.set_attribute(
                    "interview.questions.outcome",
                    "error",
                )
                return error_response(
                    code=500,
                    error_message=str(exc),
                )

    async def get_next_question(self, session_id: str, user_id: str):
        with tracer.start_as_current_span(
            "interview.questions.next"
        ) as span:
            try:
                is_valid = await self.validator.validate_and_sync_session(
                    session_id,
                    user_id,
                )

                if not is_valid:
                    span.set_attribute(
                        "interview.questions.outcome",
                        "not_found_or_unauthorized",
                    )
                    return error_response(
                        code=404,
                        error_message="Session not found or unauthorized",
                    )

                session = await self.repo_session_interview.get_user_session(
                    user_id,
                    session_id,
                )

                current_index = (
                    await self.repo_session.get_current_question_index(
                        session_id
                    )
                )

                question_count = len(session.questions)

                span.set_attribute(
                    "interview.questions.count",
                    question_count,
                )

                if current_index >= question_count:
                    span.set_attribute(
                        "interview.questions.outcome",
                        "no_more_questions",
                    )
                    return success_response(
                        code=200,
                        data={
                            "message": "No more questions available.",
                        },
                    )

                question = session.questions[current_index]

                span.set_attribute(
                    "interview.questions.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "question": question.question,
                        "question_id": question.question_id,
                        "question_index": question.question_index,
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to retrieve next interview question",
                    )
                )
                span.set_attribute(
                    "interview.questions.outcome",
                    "error",
                )
                return error_response(
                    code=500,
                    error_message=str(exc),
                )
