from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from typing import Dict, List
from datetime import datetime, timezone
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from backend.data_access.mongo.hr.hr_invitation_repository import HRInvitationRepository
from backend.utils.status_utils import compute_evaluation_status
from backend.utils.date_utils import parse_date_range
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.hr.interview_dashboard")

class HRInterviewDashboardService():
    def __init__(
        self,
        repo_hr_session: HRInterviewSessionRepository, 
        repo_client_session: HRClientSessionRepository, 
        ) :
        
        self._repo_hr_session = repo_hr_session
        self._repo_client_session = repo_client_session



    async def get_dashboard(self, hr_id: int) -> dict:
        with tracer.start_as_current_span(
            "hr.interview_dashboard.get_dashboard"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.interview_dashboard.fetch_interviews"
                ) as child_span:
                    interviews = await self._repo_hr_session.get_sessions_by_hr(
                        hr_id=hr_id,
                    )

                    child_span.set_attribute(
                        "interviews.count", len(interviews)
                    )
                    child_span.set_attribute("outcome", "success")

                result = []
                total_candidates = 0
                total_pending = 0

                for interview in interviews:
                    candidate_count = len(interview.candidate_emails)

                    with tracer.start_as_current_span(
                        "hr.interview_dashboard.fetch_candidate_sessions"
                    ) as child_span:
                        sessions = (
                            await self._repo_client_session
                            .get_sessions_by_interview(
                                interview_token=interview.interview_token,
                            )
                        )

                        child_span.set_attribute(
                            "sessions.count", len(sessions)
                        )
                        child_span.set_attribute("outcome", "success")

                    with tracer.start_as_current_span(
                        "hr.interview_dashboard.calculate_pending_candidates"
                    ) as child_span:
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

                        child_span.set_attribute(
                            "candidates.count", candidate_count
                        )
                        child_span.set_attribute(
                            "candidates.pending", pending_candidates
                        )
                        child_span.set_attribute("outcome", "success")

                    result.append(
                        {
                            "interview_token": interview.interview_token,
                            "role": interview.job_title,
                            "num_candidates": candidate_count,
                            "pending_candidates": pending_candidates,
                        }
                    )

                    total_candidates += candidate_count
                    total_pending += pending_candidates

                span.set_attribute("interviews.count", len(interviews))
                span.set_attribute("candidates.total", total_candidates)
                span.set_attribute("candidates.pending", total_pending)
                span.set_attribute("outcome", "success")

                return {
                    "total_candidates": total_candidates,
                    "interviews": result,
                }

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to build interview dashboard",
                    )
                )
                span.set_attribute("outcome", "error")
                raise

    async def get_interview_participants(
        self,
        interview_token: str,
        hr_id: int,
    ) -> Dict:
        with tracer.start_as_current_span(
            "hr.interview_dashboard.get_participants"
        ) as span:
            try:
                # 1. Validate interview ownership
                with tracer.start_as_current_span(
                    "hr.interview_dashboard.validate_interview"
                ) as child_span:
                    interview = await self._repo_hr_session.get_hr_session(
                        hr_id=hr_id,
                        interview_token=interview_token,
                    )

                    if interview is None:
                        child_span.set_attribute(
                            "outcome", "not_found_or_unauthorized"
                        )
                        span.set_attribute(
                            "outcome", "not_found_or_unauthorized"
                        )
                        raise ValueError(
                            "Interview not found or unauthorized."
                        )

                    child_span.set_attribute("outcome", "success")

                # 2. Parse interview date range
                with tracer.start_as_current_span(
                    "hr.interview_dashboard.parse_date_range"
                ) as child_span:
                    role = interview.job_title
                    date_range = interview.date_range
                    candidate_emails = interview.candidate_emails

                    start_end = parse_date_range(date_range)

                    child_span.set_attribute(
                        "candidates.count", len(candidate_emails)
                    )
                    child_span.set_attribute("outcome", "success")

                # 3. Fetch client sessions
                with tracer.start_as_current_span(
                    "hr.interview_dashboard.fetch_client_sessions"
                ) as child_span:
                    sessions = (
                        await self._repo_client_session
                        .get_sessions_by_interview_token(
                            interview_token=interview_token,
                        )
                    )

                    child_span.set_attribute(
                        "sessions.count", len(sessions)
                    )
                    child_span.set_attribute("outcome", "success")

                # 4. Index sessions by email
                with tracer.start_as_current_span(
                    "hr.interview_dashboard.index_sessions"
                ) as child_span:
                    sessions_by_email = {
                        session.user_email: session
                        for session in sessions
                    }

                    child_span.set_attribute(
                        "sessions.indexed_count", len(sessions_by_email)
                    )
                    child_span.set_attribute("outcome", "success")

                # 5. Build participants
                with tracer.start_as_current_span(
                    "hr.interview_dashboard.build_participants"
                ) as child_span:
                    now = datetime.now(timezone.utc)
                    participants: List[Dict] = []

                    for email in candidate_emails:
                        session = sessions_by_email.get(email)

                        participants.append(
                            {
                                "user_name": (
                                    session.username if session else None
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

                    child_span.set_attribute(
                        "participants.count", len(participants)
                    )
                    child_span.set_attribute("outcome", "success")

                span.set_attribute(
                    "participants.count", len(participants)
                )
                span.set_attribute("sessions.count", len(sessions))
                span.set_attribute("outcome", "success")

                # 6. Preserve the existing response contract
                return {
                    "interview_token": interview_token,
                    "hr_id": hr_id,
                    "participants": participants,
                }

            except ValueError:
                # Expected business rejection; preserve existing behavior.
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to retrieve interview participants",
                    )
                )
                span.set_attribute("outcome", "error")
                raise