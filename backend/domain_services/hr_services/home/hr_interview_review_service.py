from typing import Dict, Optional
from bson import ObjectId
from backend.core.base_service import TraceableService

from backend.data_access.mongo.interview.interview_media_repository import InterviewMediaRepository     ## HR_db use it in Repo Container  
from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository

class HRInterviewReviewService(TraceableService):
    def __init__(self, repo_interview_media: InterviewMediaRepository ,repo_hr_client_session : HRClientSessionRepository  , repo_hr_session : HRInterviewSessionRepository):
        self._repo_interview_media = repo_interview_media
        self._repo_hr_client_session = repo_hr_client_session
        self._repo_hr_session = repo_hr_session


    async def get_video_stream_by_index(
            self,
            interview_token: str,
            user_email: str,
            index: int,
        ):
            session = await self._repo_hr_client_session.get_client_session(
                interview_token=interview_token,
                user_email=user_email,
              
            )

            if session is None:
                return None, None

            answer = next(
                (
                    answer
                    for answer in session.answers
                    if answer.question_index == index
                ),
                None,
            )

            if answer is None:
                return None, None

            if answer.media_type != "video":
                return None, None

            if not answer.media_id:
                return None, None

            file_stream = await self._repo_interview_media.download(
                answer.media_id
            )

            if file_stream is None:
                return None, None

            filename = (
                f"{interview_token}_q{index}_output.webm"
            )

            return file_stream, filename




    async def update_review_status(
            self,
            interview_token: str,
            user_email: str,
            hr_id: int,
            status: str,
                ) -> Dict:

            interview_session = await self._repo_hr_session.get_session(
                interview_token
            )

            if interview_session is None:
                raise ValueError("Interview session not found.")

            if interview_session.hr_id != hr_id:
                raise ValueError("You are not authorized to review this interview.")

            client_session = await self._repo_hr_client_session.get_client_session(
                interview_token=interview_token,
                user_email=user_email,
            )

            if client_session is None:
                raise ValueError("Client session not found.")

            await self._repo_hr_client_session.set_review_status(
                interview_token=interview_token,
                user_email=user_email,
                status=status,
            )

            return {
                "review_status": status,
            }
