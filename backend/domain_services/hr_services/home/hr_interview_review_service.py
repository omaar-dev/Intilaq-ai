from typing import Dict, Optional
from bson import ObjectId

from backend.data_access.mongo.interview.interview_media_repository import InterviewMediaRepository     ## HR_db use it in Repo Container  
from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.hr.interview_review")

class HRInterviewReviewService():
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
        with tracer.start_as_current_span(
            "hr.interview_review.get_video_stream"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.interview_review.fetch_client_session"
                ) as child_span:
                    session = (
                        await self._repo_hr_client_session.get_client_session(
                            interview_token=interview_token,
                            user_email=user_email,
                        )
                    )

                    if session is None:
                        child_span.set_attribute("outcome", "not_found")
                        span.set_attribute("outcome", "client_session_not_found")
                        return None, None

                    child_span.set_attribute("outcome", "success")

                with tracer.start_as_current_span(
                    "hr.interview_review.find_answer"
                ) as child_span:
                    answer = next(
                        (
                            item
                            for item in session.answers
                            if item.question_index == index
                        ),
                        None,
                    )

                    if answer is None:
                        child_span.set_attribute("outcome", "not_found")
                        span.set_attribute("outcome", "answer_not_found")
                        return None, None

                    child_span.set_attribute("outcome", "success")

                if answer.media_type != "video":
                    span.set_attribute("outcome", "not_video")
                    return None, None

                if not answer.media_id:
                    span.set_attribute("outcome", "media_id_missing")
                    return None, None

                with tracer.start_as_current_span(
                    "hr.interview_review.download_video"
                ) as child_span:
                    file_stream = await self._repo_interview_media.download(
                        answer.media_id
                    )

                    if file_stream is None:
                        child_span.set_attribute("outcome", "file_not_found")
                        span.set_attribute("outcome", "media_not_found")
                        return None, None

                    child_span.set_attribute("outcome", "success")

                filename = f"{interview_token}_q{index}_output.webm"

                span.set_attribute("outcome", "success")
                return file_stream, filename

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Video stream retrieval failed",
                    )
                )
                span.set_attribute("outcome", "error")
                raise




    async def update_review_status(
        self,
        interview_token: str,
        user_email: str,
        hr_id: int,
        status: str,
    ) -> Dict:
        with tracer.start_as_current_span(
            "hr.interview_review.update_status"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.interview_review.fetch_interview"
                ) as child_span:
                    interview_session = (
                        await self._repo_hr_session.get_session(
                            interview_token
                        )
                    )

                    if interview_session is None:
                        child_span.set_attribute("outcome", "not_found")
                        span.set_attribute("outcome", "interview_not_found")
                        raise ValueError("Interview session not found.")

                    child_span.set_attribute("outcome", "success")

                if interview_session.hr_id != hr_id:
                    span.set_attribute("outcome", "unauthorized")
                    raise ValueError(
                        "You are not authorized to review this interview."
                    )

                with tracer.start_as_current_span(
                    "hr.interview_review.fetch_client_session"
                ) as child_span:
                    client_session = (
                        await self._repo_hr_client_session.get_client_session(
                            interview_token=interview_token,
                            user_email=user_email,
                        )
                    )

                    if client_session is None:
                        child_span.set_attribute("outcome", "not_found")
                        span.set_attribute("outcome", "client_session_not_found")
                        raise ValueError("Client session not found.")

                    child_span.set_attribute("outcome", "success")

                with tracer.start_as_current_span(
                    "hr.interview_review.persist_status"
                ) as child_span:
                    await self._repo_hr_client_session.set_review_status(
                        interview_token=interview_token,
                        user_email=user_email,
                        status=status,
                    )
                    child_span.set_attribute("outcome", "success")

                span.set_attribute("outcome", "success")

                return {
                    "review_status": status,
                }

            except ValueError:
                # Expected business rejection; preserve the original exception.
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Review status update failed",
                    )
                )
                span.set_attribute("outcome", "error")
                raise