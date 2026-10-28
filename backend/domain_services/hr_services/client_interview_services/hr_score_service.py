


from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO
from backend.enums.workflow.media_enum import MediaEnum
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.hr.score")
class HRScoreService:
    def __init__(
        self,
        repo_client_session: HRClientSessionRepository,
        repo_hr_session: HRInterviewSessionRepository,
        gemini_service: GeminiAIService,
    ):
        self.repo_client_session = repo_client_session
        self.repo_hr_session = repo_hr_session
        self.gemini_service = gemini_service

    async def _validate_session(
        self,
        interview_token: str,
        user_email: str,
    ) -> ClientSessionDTO:
        with tracer.start_as_current_span(
            "hr.score.validate_session"
        ) as span:
            try:
                session = (
                    await self.repo_client_session.get_client_session(
                        interview_token=interview_token,
                        user_email=user_email,
                    )
                )

                if session is None:
                    span.set_attribute("outcome", "not_found")
                    raise ValueError("Client session not found.")

                span.set_attribute("outcome", "success")
                return session

            except ValueError:
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Session validation failed")
                )
                span.set_attribute("outcome", "error")
                raise

    async def _ensure_similarity_scores(
        self,
        session: ClientSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "hr.score.ensure_similarity_scores"
        ) as span:
            try:
                interview = await self.repo_hr_session.get_session(
                    interview_token=session.interview_token
                )

                if interview is None:
                    span.set_attribute("outcome", "interview_not_found")
                    raise ValueError("Interview session not found.")

                questions = {
                    question.question_id: question
                    for question in interview.questions
                }

                evaluated = 0
                skipped = 0
                calculated = 0

                for answer in session.answers:
                    if answer.similarity_score is not None:
                        evaluated += 1
                        continue

                    question = questions.get(answer.question_id)

                    if question is None:
                        span.set_attribute("outcome", "question_not_found")
                        raise ValueError(
                            f"Question '{answer.question_id}' not found."
                        )

                    candidate_answer = (
                        answer.transcript
                        if answer.media_type == "video"
                        else answer.answer_text
                    )

                    if not candidate_answer:
                        skipped += 1
                        continue

                    if not question.ideal_answer:
                        skipped += 1
                        continue

                    with tracer.start_as_current_span(
                        "hr.score.generate_similarity"
                    ) as gemini_span:
                        gemini_span.set_attribute(
                            "ai.provider", "gemini"
                        )
                        gemini_span.set_attribute(
                            "answer.media_type", answer.media_type
                        )

                        try:
                            # Preserved as in the original code.
                            similarity_score = (
                                self.gemini_service
                                .analyze_similarity_score_hr(
                                    answer=candidate_answer,
                                    ideal_answer=question.ideal_answer,
                                )
                            )

                            gemini_span.set_attribute(
                                "outcome", "success"
                            )

                        except Exception as exc:
                            gemini_span.record_exception(exc)
                            gemini_span.set_status(
                                Status(
                                    StatusCode.ERROR,
                                    "Similarity generation failed",
                                )
                            )
                            gemini_span.set_attribute(
                                "outcome", "error"
                            )
                            raise

                    answer.similarity_score = similarity_score

                    with tracer.start_as_current_span(
                        "hr.score.save_similarity"
                    ) as save_span:
                        try:
                            await self.repo_client_session.save_similarity_score(
                                interview_token=session.interview_token,
                                user_email=session.user_email,
                                question_id=answer.question_id,
                                similarity_score=similarity_score,
                            )
                            save_span.set_attribute(
                                "outcome", "success"
                            )

                        except Exception as exc:
                            save_span.record_exception(exc)
                            save_span.set_status(
                                Status(
                                    StatusCode.ERROR,
                                    "Similarity score persistence failed",
                                )
                            )
                            save_span.set_attribute(
                                "outcome", "error"
                            )
                            raise

                    calculated += 1

                span.set_attribute(
                    "scores.already_evaluated", evaluated
                )
                span.set_attribute("scores.calculated", calculated)
                span.set_attribute("scores.skipped", skipped)
                span.set_attribute("outcome", "success")

            except ValueError:
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Similarity score processing failed",
                    )
                )
                span.set_attribute("outcome", "error")
                raise

    async def _calculate_score(
        self,
        session: ClientSessionDTO,
    ) -> float:
        with tracer.start_as_current_span(
            "hr.score.calculate_average"
        ) as span:
            try:
                total_score = 0.0
                answered_questions = 0

                for answer in session.answers:
                    if answer.similarity_score is None:
                        continue

                    total_score += answer.similarity_score
                    answered_questions += 1

                span.set_attribute(
                    "scores.evaluated_count", answered_questions
                )

                if answered_questions == 0:
                    span.set_attribute("outcome", "no_evaluated_answers")
                    raise ValueError("No evaluated answers found.")

                score = round(
                    total_score / answered_questions,
                    2,
                )

                span.set_attribute("outcome", "success")
                return score

            except ValueError:
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Score calculation failed")
                )
                span.set_attribute("outcome", "error")
                raise

    async def _save_score(
        self,
        session: ClientSessionDTO,
        score: float,
    ) -> None:
        with tracer.start_as_current_span(
            "hr.score.save_overall"
        ) as span:
            try:
                session.overall_score = score

                await self.repo_client_session.save_overall_score(
                    interview_token=session.interview_token,
                    user_email=session.user_email,
                    overall_score=score,
                )

                span.set_attribute("outcome", "success")

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Overall score persistence failed")
                )
                span.set_attribute("outcome", "error")
                raise

    async def get_overall_score(
        self,
        interview_token: str,
        user_email: str,
    ) -> float:
        with tracer.start_as_current_span(
            "hr.score.get_overall"
        ) as span:
            try:
                session = await self._validate_session(
                    interview_token=interview_token,
                    user_email=user_email,
                )

                await self._ensure_similarity_scores(
                    session=session,
                )

                score = await self._calculate_score(
                    session=session,
                )

                await self._save_score(
                    session=session,
                    score=score,
                )

                span.set_attribute("outcome", "success")
                return score

            except ValueError:
                span.set_attribute("outcome", "rejected")
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Overall score workflow failed")
                )
                span.set_attribute("outcome", "error")
                raise