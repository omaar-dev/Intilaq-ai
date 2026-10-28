import asyncio
import random
from datetime import datetime, timezone
from backend.data_access.mongo.hr.hr_interview_client_repository import HRClientSessionRepository
from backend.enums.workflow.media_enum import MediaEnum
from backend.utils.generate_ulid_utils import generate_ulid
from backend.utils.response_schemas import success_response, error_response
from backend.data_access.mongo.hr.hr_interview_repository import HRInterviewSessionRepository
from backend.domain_services.ai_services.gemini_ai_service import  GeminiAIService
from backend.dtos.hr_dtos.hr_question_session_dto import HRQuestionSessionDTO
from backend.dtos.hr_dtos.hr_interview_session_dto import HRInterviewSessionDTO
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

tracer = trace.get_tracer("intilaqai.hr.interview")
class HRInterviewService():
    def __init__(self, repo_hr_session: HRInterviewSessionRepository , gemini_service : GeminiAIService , repo_client_session :HRClientSessionRepository , validator : InterviewValidatorService):
        self.repo_hr_session = repo_hr_session
        self.gemini_service = gemini_service
        self.repo_client_session = repo_client_session
        self.validator = validator

        
    async def _generate_best_answer(
        self,
        question: HRQuestionSessionDTO,
    ) -> str:
        with tracer.start_as_current_span(
            "hr.interview.generate_best_answer"
        ) as span:
            try:
                response = await self.gemini_service.generate_best_answer(
                    question.question
                )
                answer = response["answer"]

                span.set_attribute("outcome", "success")
                return answer

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Best answer generation failed")
                )
                span.set_attribute("outcome", "error")
                raise


    async def _generate_answers_background(
        self,
        interview_token: str,
        questions: list[HRQuestionSessionDTO],
    ):
        with tracer.start_as_current_span(
            "hr.interview.generate_answers_background"
        ) as span:
            span.set_attribute("questions.count", len(questions))

            semaphore = asyncio.Semaphore(2)

            results = await asyncio.gather(
                *(
                    self._process_question(
                        semaphore=semaphore,
                        interview_token=interview_token,
                        question=question,
                    )
                    for question in questions
                ),
                return_exceptions=True,
            )

            failed_count = sum(
                1 for result in results
                if isinstance(result, BaseException)
            )
            succeeded_count = len(results) - failed_count

            span.set_attribute("questions.succeeded", succeeded_count)
            span.set_attribute("questions.failed", failed_count)

            if failed_count:
                span.set_attribute("outcome", "partial_failure")
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Some background question generations failed",
                    )
                )
            else:
                span.set_attribute("outcome", "success")
            
    async def _generate_questions(self, job_data) -> list[dict]:
        with tracer.start_as_current_span(
            "hr.interview.generate_questions"
        ) as span:
            try:
                questions = await self.gemini_service.generate_questions_for_hr(
                    job_name=job_data.job_title,
                    job_level=job_data.level,
                    job_requirements=job_data.job_requirements,
                )

                if not questions:
                    span.set_attribute("outcome", "empty_result")
                    raise ValueError("No questions generated.")

                span.set_attribute("questions.count", len(questions))
                span.set_attribute("outcome", "success")
                return questions

            except ValueError:
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Question generation failed")
                )
                span.set_attribute("outcome", "error")
                raise


    async def _build_questions(
        self,
        ai_questions: list[dict],
    ) -> list[HRQuestionSessionDTO]:
        with tracer.start_as_current_span(
            "hr.interview.build_questions"
        ) as span:
            questions = []

            for index, question in enumerate(ai_questions):
                questions.append(
                    HRQuestionSessionDTO(
                        question_id=generate_ulid(),
                        question_index=index,
                        question=question["question"],
                        media_type="pending",
                        time_limit=120,
                        ideal_answer=None,
                    )
                )

            span.set_attribute("questions.count", len(questions))
            span.set_attribute("outcome", "success")
            return questions


    def _build_session(
        self,
        interview_token: str,
        hr_id: int,
        level: str,
        job_title: str,
        job_requirements: str,
        interview_time: str,
        date_range: str,
        questions: list[HRQuestionSessionDTO],
    ) -> HRInterviewSessionDTO:
        with tracer.start_as_current_span(
            "hr.interview.build_session"
        ) as span:
            session = HRInterviewSessionDTO(
                interview_token=interview_token,
                hr_id=hr_id,
                level=level,
                job_title=job_title,
                job_requirements=job_requirements,
                questions=questions,
                interview_time=interview_time,
                date_range=date_range,
                created_at=datetime.now(timezone.utc),
            )

            span.set_attribute("questions.count", len(questions))
            span.set_attribute("outcome", "success")
            return session


    async def _save_session(self, session: HRInterviewSessionDTO):
        with tracer.start_as_current_span(
            "hr.interview.save_session"
        ) as span:
            try:
                await self.repo_hr_session.create_session(session=session)
                span.set_attribute("outcome", "success")

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Interview session persistence failed")
                )
                span.set_attribute("outcome", "error")
                raise


    async def _save_generated_answer(
        self,
        interview_token: str,
        question: HRQuestionSessionDTO,
        answer: str,
    ):
        with tracer.start_as_current_span(
            "hr.interview.save_generated_answer"
        ) as span:
            try:
                question.ideal_answer = answer

                await self.repo_hr_session.update_question(
                    interview_token=interview_token,
                    question=question,
                )

                span.set_attribute("outcome", "success")

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Generated answer persistence failed")
                )
                span.set_attribute("outcome", "error")
                raise

    async def _process_question(
        self,
        semaphore: asyncio.Semaphore,
        interview_token: str,
        question: HRQuestionSessionDTO,
    ):
        with tracer.start_as_current_span(
            "hr.interview.process_question"
        ) as span:
            async with semaphore:
                for attempt in range(2):
                    with tracer.start_as_current_span(
                        "hr.interview.generate_answer_attempt"
                    ) as attempt_span:
                        attempt_span.set_attribute(
                            "retry.attempt", attempt + 1
                        )

                        try:
                            answer = await self._generate_best_answer(question)

                            await self._save_generated_answer(
                                interview_token=interview_token,
                                question=question,
                                answer=answer,
                            )

                            attempt_span.set_attribute("outcome", "success")
                            span.set_attribute("outcome", "success")
                            return

                        except Exception as exc:
                            attempt_span.record_exception(exc)
                            attempt_span.set_attribute("outcome", "retry_or_fail")

                            message = str(exc)

                            if (
                                "429" in message
                                or "quota" in message.lower()
                            ):
                                delay = self._extract_retry_delay(message)
                            else:
                                delay = (
                                    (2 ** attempt)
                                    + random.uniform(0.5, 1.5)
                                )

                            if attempt == 1:
                                span.record_exception(exc)
                                span.set_status(
                                    Status(
                                        StatusCode.ERROR,
                                        "Question processing failed after retries",
                                    )
                                )
                                span.set_attribute("outcome", "error")
                                raise

                            await asyncio.sleep(delay)

    def _start_background_generation(
        self,
        session: HRInterviewSessionDTO,
    ):
        with tracer.start_as_current_span(
            "hr.interview.schedule_background_generation"
        ) as span:
            task = asyncio.create_task(
                self._generate_answers_background(
                    interview_token=session.interview_token,
                    questions=session.questions,
                )
            )

            span.set_attribute("outcome", "scheduled")
            return task


    async def create_session(self, request, hr_id: int):
        with tracer.start_as_current_span(
            "hr.interview.create_session"
        ) as span:
            try:
                ai_questions = await self._generate_questions(
                    job_data=request,
                )

                questions = await self._build_questions(
                    ai_questions=ai_questions,
                )

                interview_token = generate_ulid()

                session = self._build_session(
                    interview_token=interview_token,
                    hr_id=hr_id,
                    job_title=request.job_title,
                    level=request.level,
                    job_requirements=request.job_requirements,
                    interview_time=request.interview_time,
                    date_range=request.date_range,
                    questions=questions,
                )

                await self._save_session(session)

                self._start_background_generation(session)

                span.set_attribute("questions.count", len(questions))
                span.set_attribute("outcome", "success")

                return success_response(
                    code=201,
                    data={
                        "interview_token": session.interview_token,
                        "questions": [
                            q.to_document()
                            for q in session.questions
                        ],
                    },
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Interview creation failed")
                )
                span.set_attribute("outcome", "error")

                return error_response(
                    code=500,
                    error_message=str(exc),
                )



    async def update_question(
        self,
        interview_token: str,
        hr_id: int,
        question_id: str,
        update_data,
    ):
        with tracer.start_as_current_span(
            "hr.interview.update_question"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.interview.validate_hr_session"
                ):
                    session = await self.validator.validate_and_sync_hr_session(
                        interview_token=interview_token,
                        hr_id=hr_id,
                    )

                question = next(
                    (
                        q for q in session.questions
                        if q.question_id == question_id
                    ),
                    None,
                )

                if question is None:
                    span.set_attribute("outcome", "question_not_found")
                    return error_response(
                        code=404,
                        error_message="Question not found.",
                    )

                question_changed = False

                if (
                    update_data.question is not None
                    and update_data.question.strip() != question.question
                ):
                    question.question = update_data.question.strip()
                    question_changed = True

                if update_data.media_type is not None:
                    question.media_type = update_data.media_type

                if update_data.time_limit is not None:
                    question.time_limit = update_data.time_limit

                if question_changed:
                    with tracer.start_as_current_span(
                        "hr.interview.regenerate_best_answer"
                    ):
                        answer = await self._generate_best_answer(question)

                        await self._save_generated_answer(
                            interview_token=interview_token,
                            question=question,
                            answer=answer,
                        )
                else:
                    await self.repo_hr_session.update_question(
                        interview_token=interview_token,
                        question=question,
                    )

                span.set_attribute("question.text_changed", question_changed)
                span.set_attribute("outcome", "success")

                return success_response(
                    code=200,
                    data=question.to_document(),
                )

            except ValueError as exc:
                span.set_attribute("outcome", "rejected")
                return error_response(
                    code=404,
                    error_message=str(exc),
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, "Question update failed")
                )
                span.set_attribute("outcome", "error")

                return error_response(
                    code=500,
                    error_message=str(exc),
                )



    async def get_all_basic_questions(
        self,
        interview_token: str,
        hr_id: int,
    ):
        with tracer.start_as_current_span(
            "hr.interview.get_basic_questions"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.interview.validate_hr_session"
                ):
                    session = await self.validator.validate_and_sync_hr_session(
                        interview_token=interview_token,
                        hr_id=hr_id,
                    )

                if not session:
                    span.set_attribute("outcome", "not_found")
                    return error_response(
                        code=404,
                        error_message="No session found for this token",
                    )

                with tracer.start_as_current_span(
                    "hr.interview.build_basic_questions_response"
                ):
                    questions = [
                        {
                            "question_id": q.question_id,
                            "question_index": q.question_index,
                            "question": q.question,
                            "media_type": q.media_type,
                            "time_limit": q.time_limit,
                        }
                        for q in session.questions
                    ]

                span.set_attribute("questions.count", len(questions))
                span.set_attribute("outcome", "success")

                return success_response(
                    code=200,
                    data={"questions": questions},
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to retrieve basic questions",
                    )
                )
                span.set_attribute("outcome", "error")
                raise
        

    async def get_question_answer(
        self,
        interview_token: str,
        user_email: str,
        index: int,
        hr_id: int,
    ):
        with tracer.start_as_current_span(
            "hr.interview.get_question_answer"
        ) as span:
            try:
                with tracer.start_as_current_span(
                    "hr.interview.validate_hr_session"
                ):
                    session = await self.validator.validate_and_sync_hr_session(
                        interview_token=interview_token,
                        hr_id=hr_id,
                    )

                if not session:
                    span.set_attribute("outcome", "interview_not_found")
                    return error_response(
                        code=404,
                        error_message="No session found for this token",
                    )

                with tracer.start_as_current_span(
                    "hr.interview.fetch_client_session"
                ):
                    client_session = (
                        await self.repo_client_session.get_client_session(
                            interview_token=interview_token,
                            user_email=user_email,
                        )
                    )

                if client_session is None:
                    span.set_attribute("outcome", "client_session_not_found")
                    return error_response(
                        code=404,
                        error_message="Client session not found.",
                    )

                with tracer.start_as_current_span(
                    "hr.interview.find_answer"
                ) as answer_span:
                    answer = next(
                        (
                            a for a in client_session.answers
                            if a.question_index == index
                        ),
                        None,
                    )

                    if answer is None:
                        answer_span.set_attribute("outcome", "not_found")
                        span.set_attribute("outcome", "answer_not_found")
                        return error_response(
                            code=404,
                            error_message="Question answer not found.",
                        )

                    answer_span.set_attribute("outcome", "success")

                with tracer.start_as_current_span(
                    "hr.interview.find_question"
                ) as question_span:
                    question = next(
                        (
                            q for q in session.questions
                            if q.question_index == index
                        ),
                        None,
                    )

                    if question is None:
                        question_span.set_attribute("outcome", "not_found")
                        span.set_attribute("outcome", "question_not_found")
                        return error_response(
                            code=404,
                            error_message="Questions not found.",
                        )

                    question_span.set_attribute("outcome", "success")

                with tracer.start_as_current_span(
                    "hr.interview.build_answer_response"
                ) as response_span:
                    response_span.set_attribute(
                        "answer.media_type",
                        answer.media_type,
                    )

                    if answer.media_type == "video":
                        data = {
                            "question_index": question.question_index,
                            "question_id": question.question_id,
                            "media_type": answer.media_type,
                            "media_id": answer.media_id,
                            "time_limit": question.time_limit,
                            "question": question.question,
                            "ideal_answer": question.ideal_answer,
                            "transcript": answer.transcript,
                        }

                    elif answer.media_type == "text":
                        data = {
                            "question_index": question.question_index,
                            "question_id": question.question_id,
                            "media_type": answer.media_type,
                            "time_limit": question.time_limit,
                            "question": question.question,
                            "ideal_answer": question.ideal_answer,
                            "answer_text": answer.answer_text,
                        }

                    else:
                        response_span.set_attribute(
                            "outcome",
                            "unsupported_media_type",
                        )
                        span.set_attribute("outcome", "unsupported_media_type")

                        return error_response(
                            code=400,
                            error_message=(
                                f"Unsupported media type: {answer.media_type}"
                            ),
                        )

                    response_span.set_attribute("outcome", "success")

                span.set_attribute("outcome", "success")

                return success_response(
                    code=200,
                    data=data,
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(
                        StatusCode.ERROR,
                        "Failed to retrieve question answer",
                    )
                )
                span.set_attribute("outcome", "error")
                raise