from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.core.base_service import TraceableService
class InterviewQuestionService(TraceableService):
    def __init__(self, validator: InterviewValidatorService , repo_session_interview : InterviewSessionRepository , repo_session : SessionRedisRepository) :
        self.validator = validator
        self.repo_session_interview = repo_session_interview
        self.repo_session = repo_session


    async def get_questions(self, session_id: str, user_id: str):
        is_valid = await self.validator.validate_and_sync_session(session_id, user_id)
        if not is_valid:
            return error_response(code=404, error_message="Session not found or unauthorized")

        session = await self.repo_session_interview.get_user_session(user_id,session_id)

        questions_only = [question.question for question in session.questions ]
        return success_response(code=200, data={"session_id": session.session_id, "questions":questions_only })

    async def get_next_question(self, session_id: str, user_id: str):
        is_valid = await self.validator.validate_and_sync_session(session_id, user_id)
        if not is_valid:
            return error_response(code=404, error_message="Session not found or unauthorized")

        session = await self.repo_session_interview.get_user_session(user_id,session_id)
        current_index = await self.repo_session.get_current_question_index(session_id)
        if current_index >=len (session.questions): 
             return success_response(code=200, data={"message": "No more questions available."})

        question = session.questions[current_index]
        return success_response(code=200, data={
            "question": question.question,
            "question_id": question.question_id , 
            "question_index": question.question_index
        })
