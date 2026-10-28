from datetime import datetime, timezone
from time import time
from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_score_dto import QuestionScoreDTO
from backend.dtos.session_summary_dto import SessionSummaryDTO
from backend.dtos.user_dashboard_dto import UserDashboardDto
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.mongo.interview.interview_user_dashboard import InterviewUserDashboard
from backend.dtos.session_score_dto import SessionScoreDTO

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.interview.score")

class InterviewScoreService():
    def __init__(self, validator: InterviewValidatorService, repo_session_interview: InterviewSessionRepository , repo_user_dashboard : InterviewUserDashboard):
        self.validator = validator
        self.repo_session_interview = repo_session_interview
        self.repo_user_dashboard = repo_user_dashboard
            

    async def calculate_score(self, session_id: str, user_id: str):
        with tracer.start_as_current_span(
            "interview.score.calculate"
        ) as span:
            try:
                session = await self.validator.validate_and_sync_session(
                    session_id=session_id,
                    user_id=user_id,
                )

                question_scores: list[QuestionScoreDTO] = []
                total_score = 0.0

                for question in session.questions:
                    similarity = question.evaluation.similarity_score

                    if similarity is None:
                        continue

                    total_score += similarity
                    question_scores.append(
                        QuestionScoreDTO(
                            question_index=question.question_index,
                            score=round(similarity, 2),
                        )
                    )

                answered_questions = len(question_scores)

                if answered_questions == 0:
                    span.set_attribute(
                        "interview.score.outcome",
                        "no_evaluated_questions",
                    )
                    return error_response(
                        code=404,
                        error_message="No evaluated questions found.",
                    )

                max_score = answered_questions * 10
                final_score = round((total_score / max_score) * 100, 2)

                session_score = SessionScoreDTO(
                    session_id=session.session_id,
                    answered_questions=answered_questions,
                    final_score=final_score,
                    question_scores=question_scores,
                )

                span.set_attribute(
                    "interview.score.answered_questions",
                    answered_questions,
                )
                span.set_attribute(
                    "interview.score.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data=session_score.to_document(),
                )

            except ValueError as exc:
                span.set_attribute(
                    "interview.score.outcome",
                    "validation_error",
                )
                return error_response(
                    code=404,
                    error_message=str(exc),
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Score calculation failed")
                )
                span.set_attribute(
                    "interview.score.outcome",
                    "error",
                )
                return error_response(
                    code=500,
                    error_message=str(exc),
                )


    async def _validate_session(
        self,
        session_id: str,
        user_id: str,
    ) -> InterviewSessionDTO:
        with tracer.start_as_current_span(
            "interview.score.validate_session"
        ) as span:
            session = await self.validator.validate_and_sync_session(
                session_id=session_id,
                user_id=user_id,
            )
            span.set_attribute("interview.score.outcome", "success")
            return session


    async def _calculate_session_summary(
        self,
        session: InterviewSessionDTO,
    ) -> SessionSummaryDTO:
        with tracer.start_as_current_span(
            "interview.score.calculate_summary"
        ) as span:
            total_questions = len(session.questions)
            total_score = 0.0
            answered_questions = 0

            for question in session.questions:
                similarity = question.evaluation.similarity_score

                if similarity is None:
                    continue

                total_score += similarity
                answered_questions += 1

            if answered_questions == 0:
                span.set_attribute(
                    "interview.score.outcome",
                    "no_evaluated_questions",
                )
                raise ValueError("No evaluated questions found.")

            max_score = answered_questions * 10
            final_score = round((total_score / max_score) * 100, 2)
            accuracy = round(total_score / answered_questions, 2)

            summary = SessionSummaryDTO(
                total_questions=total_questions,
                answered_questions=answered_questions,
                final_score=final_score,
                accuracy=accuracy,
                completed_at=datetime.now(timezone.utc),
            )

            span.set_attribute(
                "interview.score.total_questions",
                total_questions,
            )
            span.set_attribute(
                "interview.score.answered_questions",
                answered_questions,
            )
            span.set_attribute("interview.score.outcome", "success")

            return summary


    async def _save_session_summary(
        self,
        session: InterviewSessionDTO,
        summary: SessionSummaryDTO,
    ):
        with tracer.start_as_current_span(
            "interview.score.save_summary"
        ) as span:
            session.session_summary = summary

            await self.repo_session_interview.save_session_summary(
                session_id=session.session_id,
                summary=summary,
            )

            span.set_attribute("interview.score.outcome", "success")


    async def _complete_questions_workflow(
        self,
        session: InterviewSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.score.complete_workflow"
        ) as span:
            completed_at = datetime.now(timezone.utc)
            completed_count = 0

            for question in session.questions:
                if question.evaluation.similarity_score is None:
                    continue

                question.workflow.score.status = WorkFlowStatusEnum.COMPLETED
                question.workflow.score.completed_at = completed_at
                question.workflow.status = WorkFlowStatusEnum.COMPLETED
                question.workflow.current_stage = WorkFlowStageEnum.SCORE

                await self.repo_session_interview.save_question(
                    session_id=session.session_id,
                    question=question,
                )
                completed_count += 1

            span.set_attribute(
                "interview.score.completed_questions",
                completed_count,
            )
            span.set_attribute("interview.score.outcome", "success")


    async def _update_dashboard(
        self,
        session: InterviewSessionDTO,
        summary: SessionSummaryDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.score.update_dashboard"
        ) as span:
            dashboard = await self.repo_user_dashboard.get_dashboard(
                user_id=session.user_id,
            )

            if dashboard is None:
                dashboard = UserDashboardDto(user_id=session.user_id)

            previous_interviews = dashboard.total_interviews

            dashboard.total_interviews += 1
            dashboard.total_questions += summary.total_questions
            dashboard.answered_questions += summary.answered_questions

            dashboard.avg_score = round(
                (
                    (dashboard.avg_score * previous_interviews)
                    + summary.final_score
                ) / dashboard.total_interviews,
                2,
            )

            dashboard.accuracy = round(
                (
                    (dashboard.accuracy * previous_interviews)
                    + summary.accuracy
                ) / dashboard.total_interviews,
                2,
            )

            dashboard.last_completed_at = summary.completed_at
            dashboard.updated_at = datetime.now(timezone.utc)

            await self.repo_user_dashboard.save_dashboard(dashboard)

            span.set_attribute("interview.score.outcome", "success")


    async def end_session(self, session_id: str, user_id: str):
        with tracer.start_as_current_span(
            "interview.score.end_session"
        ) as span:
            try:
                session = await self._validate_session(
                    session_id=session_id,
                    user_id=user_id,
                )

                summary = await self._calculate_session_summary(session)

                await self._complete_questions_workflow(session)
                await self._save_session_summary(session, summary)
                await self._update_dashboard(session, summary)

                span.set_attribute(
                    "interview.score.answered_questions",
                    summary.answered_questions,
                )
                span.set_attribute("interview.score.outcome", "success")

                return self._build_response(summary=summary)

            except ValueError as exc:
                span.set_attribute(
                    "interview.score.outcome",
                    "validation_error",
                )
                return error_response(
                    code=404,
                    error_message=str(exc),
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Failed to end interview session")
                )
                span.set_attribute("interview.score.outcome", "error")

                return error_response(
                    code=500,
                    error_message=str(exc),
                )
