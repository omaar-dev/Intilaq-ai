from opentelemetry import trace

from backend.utils.response_schemas import (
    success_response,
    error_response,
)
from backend.data_access.redis.session_redis_repository import (
    SessionRedisRepository,
)
from backend.domain_services.interview_services.validator_service import (
    InterviewValidatorService,
)
from backend.data_access.mongo.interview.interview_session_repository import (
    InterviewSessionRepository,
)


tracer = trace.get_tracer("intilaqai.application.interview_session_home")


class InterviewSessionHomeService:
    def __init__(
        self,
        repo_session_interview: InterviewSessionRepository,
        redis_repo: SessionRedisRepository,
        validator: InterviewValidatorService,
    ):
        self.repo_session_interview = repo_session_interview
        self.redis = redis_repo
        self.validator = validator

    async def get_sessions(self, user_id: str):
        with tracer.start_as_current_span(
            "interview.sessions.list"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "interview.sessions.fetch_ids"
                ):
                    session_ids = await self.redis.get_user_session_ids(
                        user_id,
                    )

                if not session_ids:
                    span.set_attribute(
                        "interview.sessions.outcome",
                        "empty",
                    )
                    span.set_attribute(
                        "interview.sessions.count",
                        0,
                    )

                    return success_response(
                        code=200,
                        data={"sessions": []},
                    )

                sessions = []

                # Span واحد للعملية المجمعة بدل إنشاء Span لكل جلسة.
                with tracer.start_as_current_span(
                    "interview.sessions.fetch_documents"
                ):
                    for session_id in session_ids:
                        session = (
                            await self.repo_session_interview.get_user_session(
                                session_id=session_id,
                                user_id=user_id,
                            )
                        )

                        if session is None:
                            continue

                        sessions.append(session.to_document())

                span.set_attribute(
                    "interview.sessions.count",
                    len(sessions),
                )
                span.set_attribute(
                    "interview.sessions.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={"sessions": sessions},
                )

            except Exception:
                span.set_attribute(
                    "interview.sessions.outcome",
                    "error",
                )

                return error_response(
                    code=500,
                    error_message="Failed to retrieve interview sessions.",
                )

    async def get_session_details(
        self,
        session_id: str,
        user_id: str,
    ):
        with tracer.start_as_current_span(
            "interview.session.details"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "interview.session.validate_and_sync"
                ):
                    session = (
                        await self.validator.validate_and_sync_session(
                            session_id=session_id,
                            user_id=user_id,
                        )
                    )

                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data=session.to_document(),
                )

            except ValueError:
                span.set_attribute(
                    "interview.session.outcome",
                    "not_found_or_invalid",
                )

                return error_response(
                    code=404,
                    error_message="Interview session not found or invalid.",
                )

            except Exception:
                span.set_attribute(
                    "interview.session.outcome",
                    "error",
                )

                return error_response(
                    code=500,
                    error_message="Failed to retrieve interview session details.",
                )