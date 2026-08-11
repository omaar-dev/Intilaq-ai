from backend.core.base_service import TraceableService
from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from typing import Dict, List
from datetime import datetime, timezone
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from backend.data_access.mongo.hr.hr_invitation_repository import HRInvitationRepository
from backend.utils.status_utils import compute_evaluation_status
from backend.utils.date_utils import parse_date_range

class HRInterviewDashboardService(TraceableService):
    def __init__(
        self,
        repo_hr_session: HRInterviewSessionRepository, 
        repo_client_session: HRClientSessionRepository, 
        ) :
        
        self._repo_hr_session = repo_hr_session
        self._repo_client_session = repo_client_session



    async def get_dashboard(
            self,
            hr_id: int,
        ) -> dict:

            interviews = await self._repo_hr_session.get_sessions_by_hr(
                hr_id=hr_id,
            )

            result = []
            total_candidates = 0

            for interview in interviews:

                candidate_count = len(
                    interview.candidate_emails
                )

                sessions = await self._repo_client_session.get_sessions_by_interview(
                    interview_token=interview.interview_token,
                )

                sessions_by_email = {
                    session.user_email: session
                    for session in sessions
                }

                pending_candidates = 0

                for email in interview.candidate_emails:

                    session = sessions_by_email.get(email)

                    if (
                        session is None
                        or session.review_status in (None, "pending")
                    ):
                        pending_candidates += 1

                result.append(
                    {
                        "interview_token": interview.interview_token,
                        "role": interview.job_title,
                        "num_candidates": candidate_count,
                        "pending_candidates": pending_candidates,
                    }
                )

                total_candidates += candidate_count

            return {
                "total_candidates": total_candidates,
                "interviews": result,
            }


    async def get_interview_participants(
            self,
            interview_token: str,
            hr_id: int,
        ) -> Dict:

            # 1. Validate interview belongs to this HR

            interview = await self._repo_hr_session.get_hr_session(
                hr_id=hr_id,
                interview_token=interview_token,
            )

            if interview is None:
                raise ValueError(
                    "Interview not found or unauthorized."
                )

            # 2. Interview metadata

            role = interview.job_title

            date_range = interview.date_range

            candidate_emails = interview.candidate_emails

            start_end = parse_date_range(date_range)

            # 3. Get all client sessions for this interview

            sessions = (
                await self._repo_client_session
                .get_sessions_by_interview_token(
                    interview_token=interview_token,
                )
            )

            # 4. Index sessions by email

            sessions_by_email = {
                session.user_email: session
                for session in sessions
            }

            # 5. Build participants

            now = datetime.now(timezone.utc)

            participants: List[Dict] = []

            for email in candidate_emails:

                session = sessions_by_email.get(email)

                participants.append(
                    {
                        "user_name": (
                            session.username
                            if session
                            else None
                        ),
                        "user_email": email,
                        "role": role,
                        "date": date_range,
                        "review_status": (
                            session.review_status
                            if session and session.review_status
                            else "pending"
                        ),
                        "evaluation_status": compute_evaluation_status(
                            session=session,
                            start_end=start_end,
                            now=now,
                        ),
                    }
                )

            # 6. Final response data

            return {
                "interview_token": interview_token,
                "hr_id": hr_id,
                "participants": participants,
            }