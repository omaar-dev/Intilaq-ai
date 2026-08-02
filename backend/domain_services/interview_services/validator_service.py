
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.dtos.hr_dtos.hr_interview_session_dto import HRInterviewSessionDTO
from backend.dtos.interview_session_dto import InterviewSessionDTO

class InterviewValidatorService:
    def __init__(self , repo_session_interview : InterviewSessionRepository , repo_session : SessionRedisRepository ,repo_hr_session : HRInterviewSessionRepository):
        self.repo_session_interview = repo_session_interview
        self.repo_session = repo_session
        self.repo_hr_session = repo_hr_session


    async def validate_and_sync_session(self, session_id: str, user_id: str) -> InterviewSessionDTO:
        session = await self.repo_session_interview.get_user_session(
                session_id=session_id,
                user_id=user_id,
            )

        redis_session_ids = await self.repo_session.get_user_session_ids(user_id)

        if session_id not in redis_session_ids:

         await self.repo_session.add_user_session_id(
            user_id,
            session_id,
         )
        return session
    
    async def validate_and_sync_hr_session(self, interview_token: str, hr_id: int) -> HRInterviewSessionDTO:
        session = await self.repo_hr_session.get_hr_session(
                interview_token=interview_token,
                hr_id=hr_id,
            )

        interview_tokens = await self.repo_session.get_hr_interview_tokens(hr_id)

        if interview_token not in interview_tokens:

         await self.repo_session.add_hr_interview_tokens(
            hr_id,
            interview_token,
         )
        return session

    async def validate_job_data(self, job_data):
        if not job_data.job_title or not job_data.job_title.strip():
            raise ValueError("job_title is required")
