from datetime import datetime
from http.client import HTTPException

from backend.utils.response_schemas import success_response, error_response
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository

class InterviewSessionHomeService:
    def __init__(self,repo_session_interview: InterviewSessionRepository,redis_repo: SessionRedisRepository, validator: InterviewValidatorService
    ):
        self.repo_session_interview = repo_session_interview
        self.redis = redis_repo
        self.validator = validator
      

    async def get_sessions(
                self,
                user_id: str,
            ):
                try:

                    session_ids = await self.redis.get_user_session_ids(
                        user_id,
                    )

                    if not session_ids:

                        return success_response(
                            code=200,
                            data={
                                "sessions": [],
                            },
                        )

                    sessions = []

                    for session_id in session_ids:

                        session = await self.repo_session_interview.get_user_session(
                            session_id=session_id,
                            user_id=user_id,
                        )

                        if session is None:
                            continue

                        sessions.append(
                            session.to_document(),
                        )

                    return success_response(
                        code=200,
                        data={
                            "sessions": sessions,
                        },
                    )

                except Exception as e:

                    return error_response(
                        code=500,
                        error_message=str(e),
                    )

    async def get_session_details(
                self,
                session_id: str,
                user_id: str,
            ):
                try:

                    session = await self.validator.validate_and_sync_session(
                        session_id=session_id,
                        user_id=user_id,
                    )

                    return success_response(
                        code=200,
                        data=session.to_document(),
                    )

                except ValueError as e:

                    return error_response(
                        code=404,
                        error_message=str(e),
                    )

                except Exception as e:

                    return error_response(
                        code=500,
                        error_message=str(e),
                    )