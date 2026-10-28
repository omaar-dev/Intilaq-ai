
import asyncio
import random
import re

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from backend.dtos.interview_session_dto import InterviewSessionDTO
from backend.dtos.question_session_dto import QuestionSessionDTO
from backend.enums.workflow.stage_enum import WorkFlowStageEnum
from backend.enums.workflow.status_enum import WorkFlowStatusEnum
from backend.utils.response_schemas import success_response, error_response
from backend.domain_services.ai_services.gemini_ai_service import GeminiAIService
from backend.domain_services.interview_services.validator_service import InterviewValidatorService
from backend.data_access.mongo.interview.interview_session_repository import InterviewSessionRepository
from backend.data_access.redis.session_redis_repository import SessionRedisRepository
from backend.utils.generate_ulid_utils import generate_ulid


tracer = trace.get_tracer("intilaqai.interview.session")


class InterviewSessionService:
    def __init__(
        self,
        validator: InterviewValidatorService,
        gemini_service: GeminiAIService,
        repo_session_interview: InterviewSessionRepository,
        repo_session: SessionRedisRepository,
    ):
        self.validator = validator
        self.gemini_service = gemini_service
        self.repo_session_interview = repo_session_interview
        self.repo_session = repo_session

        # Keep strong references to active background tasks.
        self._background_tasks: set[asyncio.Task] = set()

    def _extract_retry_delay(self, error_message: str) -> int:
        with tracer.start_as_current_span(
            "interview.session.extract_retry_delay"
        ) as span:
            match = re.search(
                r"retry_delay.*seconds:\s*(\d+)",
                error_message,
            )
            delay = int(match.group(1)) if match else 40

            span.set_attribute(
                "interview.session.retry_delay_seconds",
                delay,
            )
            span.set_attribute(
                "interview.session.outcome",
                "success",
            )
            return delay

    async def _generate_best_answer(
        self,
        question: QuestionSessionDTO,
    ) -> str:
        with tracer.start_as_current_span(
            "interview.session.generate_best_answer"
        ) as span:
            try:
                response = await self.gemini_service.generate_best_answer(
                    question.question
                )
                answer = response["answer"]

                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )
                return answer

            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )
                raise

    async def _generate_questions(self, job_data) -> list[dict]:
        with tracer.start_as_current_span(
            "interview.session.generate_questions"
        ) as span:
            try:
                questions = (
                    await self.gemini_service.generate_interview_questions(
                        role=job_data.job_title,
                        level=job_data.level,
                        job_description=job_data.description,
                    )
                )

                if not questions:
                    span.set_attribute(
                        "interview.session.outcome",
                        "empty_result",
                    )
                    raise ValueError("No questions generated.")

                span.set_attribute(
                    "interview.session.question_count",
                    len(questions),
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )
                return questions

            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                if not isinstance(exc, ValueError):
                    span.set_attribute(
                        "interview.session.outcome",
                        "failed",
                    )
                raise

    async def _save_generated_answer(
        self,
        session_id: str,
        question: QuestionSessionDTO,
        answer: str,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.save_generated_answer"
        ) as span:
            try:
                question.best_model_answer = answer
                question.workflow.generation.status = (
                    WorkFlowStatusEnum.COMPLETED
                )
                question.workflow.current_stage = WorkFlowStageEnum.UPLOAD
                question.workflow.status = WorkFlowStatusEnum.PROCESSING

                await self.repo_session_interview.save_question(
                    session_id=session_id,
                    question=question,
                    session=None,

                )

                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )

            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )
                raise

    async def _mark_generation_retrying(
        self,
        session_id: str,
        question: QuestionSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.mark_generation_retrying"
        ) as span:
            question.workflow.generation.status = (
                WorkFlowStatusEnum.RETRYING
            )

            await self.repo_session_interview.save_question(
                session_id=session_id,
                question=question,
            )

            span.set_attribute(
                "interview.session.outcome",
                "success",
            )

    async def _mark_generation_failed(
        self,
        session_id: str,
        question: QuestionSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.mark_generation_failed"
        ) as span:
            question.workflow.generation.status = (
                WorkFlowStatusEnum.FAILED
            )

            await self.repo_session_interview.save_question(
                session_id=session_id,
                question=question,
                session=None,

            )

            span.set_attribute(
                "interview.session.outcome",
                "success",
            )

    async def _process_question(
        self,
        semaphore: asyncio.Semaphore,
        session_id: str,
        question: QuestionSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.process_question"
        ) as process_span:
            try:
                async with semaphore:
                    process_span.set_attribute(
                        "interview.session.outcome",
                        "in_progress",
                    )

                    # Preserves existing behavior: one attempt only.
                    for attempt in range(1):
                        with tracer.start_as_current_span(
                            "interview.session.generate_answer_attempt"
                        ) as attempt_span:
                            attempt_span.set_attribute(
                                "interview.session.attempt",
                                attempt + 1,
                            )

                            try:
                                answer = await self._generate_best_answer(
                                    question
                                )

                                await self._save_generated_answer(
                                    session_id=session_id,
                                    question=question,
                                    answer=answer,
                                )

                                attempt_span.set_attribute(
                                    "interview.session.outcome",
                                    "success",
                                )
                                process_span.set_attribute(
                                    "interview.session.outcome",
                                    "success",
                                )
                                return

                            except asyncio.CancelledError:
                                attempt_span.set_attribute(
                                    "interview.session.outcome",
                                    "cancelled",
                                )
                                process_span.set_attribute(
                                    "interview.session.outcome",
                                    "cancelled",
                                )
                                raise

                            except Exception as exc:
                                attempt_span.record_exception(exc)
                                attempt_span.set_status(
                                    Status(
                                        StatusCode.ERROR,
                                        type(exc).__name__,
                                    )
                                )
                                attempt_span.set_attribute(
                                    "interview.session.outcome",
                                    "failed",
                                )

                                message = str(exc)

                                if attempt == 0:
                                    await self._mark_generation_retrying(
                                        session_id=session_id,
                                        question=question,
                                    )

                                if (
                                    "429" in message
                                    or "quota" in message.lower()
                                ):
                                    delay = self._extract_retry_delay(
                                        message
                                    )
                                else:
                                    delay = (
                                        (2 ** attempt)
                                        + random.uniform(0.5, 1.5)
                                    )

                                attempt_span.set_attribute(
                                    "interview.session.retry_delay_seconds",
                                    delay,
                                )
                                await asyncio.sleep(delay)

                    await self._mark_generation_failed(
                        session_id=session_id,
                        question=question,
                    )

                    process_span.set_attribute(
                        "interview.session.outcome",
                        "failed",
                    )
                    process_span.set_status(
                        Status(
                            StatusCode.ERROR,
                            "Answer generation failed",
                        )
                    )

            except asyncio.CancelledError:
                process_span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                process_span.record_exception(exc)
                process_span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                process_span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )
                raise

    async def _generate_answers_background(
        self,
        session_id: str,
        questions: list[QuestionSessionDTO],
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.generate_answers_background"
        ) as span:
            span.set_attribute(
                "interview.session.question_count",
                len(questions),
            )

            try:
                if not questions:
                    span.set_attribute(
                        "interview.session.outcome",
                        "no_questions",
                    )
                    return

                semaphore = asyncio.Semaphore(2)
                span.set_attribute(
                    "interview.session.concurrency_limit",
                    2,
                )

                # Preserve the existing delay.
                await asyncio.sleep(15)

                span.set_attribute(
                    "interview.session.execution_started",
                    True,
                )

                results = await asyncio.gather(
                    *(
                        self._process_question(
                            semaphore=semaphore,
                            session_id=session_id,
                            question=question,
                        )
                        for question in questions
                    ),
                    return_exceptions=True,
                )

                failed_tasks = sum(
                    isinstance(result, BaseException)
                    for result in results
                )

                span.set_attribute(
                    "interview.session.failed_task_count",
                    failed_tasks,
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "success" if failed_tasks == 0 else "partial_failure",
                )

                if failed_tasks:
                    span.set_status(
                        Status(
                            StatusCode.ERROR,
                            "One or more question tasks failed",
                        )
                    )

            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )
                raise

    async def _build_questions(
        self,
        ai_questions: list[dict],
    ) -> list[QuestionSessionDTO]:
        with tracer.start_as_current_span(
            "interview.session.build_questions"
        ) as span:
            questions = [
                QuestionSessionDTO(
                    question_id=generate_ulid(),
                    question_index=index,
                    question=item["question"],
                    best_model_answer=None,
                )
                for index, item in enumerate(ai_questions)
            ]

            span.set_attribute(
                "interview.session.question_count",
                len(questions),
            )
            span.set_attribute(
                "interview.session.outcome",
                "success",
            )
            return questions

    def _build_session(
        self,
        session_id: str,
        user_id: str,
        job_data,
        questions: list[QuestionSessionDTO],
    ) -> InterviewSessionDTO:
        with tracer.start_as_current_span(
            "interview.session.build"
        ) as span:
            session = InterviewSessionDTO(
                session_id=session_id,
                user_id=user_id,
                job_title=job_data.job_title,
                level=job_data.level,
                questions=questions,
                current_question_index=0,
            )

            span.set_attribute(
                "interview.session.question_count",
                len(questions),
            )
            span.set_attribute(
                "interview.session.outcome",
                "success",
            )
            return session

    async def _save_session(
        self,
        session: InterviewSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.persist"
        ) as span:
            try:
                await self.repo_session_interview.create_session(session)
                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )
            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )
                raise

    async def _cache_session(
        self,
        session: InterviewSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.cache"
        ) as span:
            try:
                await self.repo_session.add_user_session_id(
                    session.user_id,
                    session.session_id,
                )
                await self.repo_session.set_current_question_index(
                    session.session_id,
                    0,
                )

                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )
            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise
            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )
                raise

    def _on_background_task_done(
        self,
        task: asyncio.Task,
    ) -> None:
        self._background_tasks.discard(task)

        if task.cancelled():
            # Cancellation is handled and recorded by the task's own span.
            return

        exc = task.exception()
        if exc is None:
            return

        # This span records an otherwise unhandled background-task failure.
        # No logger is used.
        with tracer.start_as_current_span(
            "interview.session.background_task_failure"
        ) as span:
            span.record_exception(exc)
            span.set_status(
                Status(StatusCode.ERROR, type(exc).__name__)
            )
            span.set_attribute(
                "interview.session.outcome",
                "failed",
            )
            span.set_attribute(
                "error.type",
                type(exc).__name__,
            )

    def _start_background_generation(
        self,
        session: InterviewSessionDTO,
    ) -> None:
        with tracer.start_as_current_span(
            "interview.session.schedule_background_generation"
        ) as span:
            try:
                task = asyncio.create_task(
                    self._generate_answers_background(
                        session.session_id,
                        session.questions,
                    ),
                    name=f"generate-answers-{session.session_id}",
                )

                self._background_tasks.add(task)
                task.add_done_callback(
                    self._on_background_task_done
                )

                span.set_attribute(
                    "interview.session.question_count",
                    len(session.questions),
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "scheduled",
                )

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "scheduling_failed",
                )
                raise

    async def create_session(self, job_data, user):
        with tracer.start_as_current_span(
            "interview.session.create"
        ) as span:
            try:
                ai_questions = await self._generate_questions(
                    job_data=job_data
                )

                session_id = generate_ulid()

                questions = await self._build_questions(
                    ai_questions=ai_questions
                )

                session = self._build_session(
                    session_id=session_id,
                    user_id=user["user_id"],
                    job_data=job_data,
                    questions=questions,
                )

                await self._save_session(session)
                await self._cache_session(session)

                self._start_background_generation(session)

                span.set_attribute(
                    "interview.session.question_count",
                    len(questions),
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )

                return success_response(
                    code=201,
                    data={
                        "message": "Interview session Created",
                        "session_id": session.session_id,
                    },
                )

            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )

                return error_response(
                    code=500,
                    error_message=str(exc),
                )

    async def start_session(
        self,
        session_id: str,
        user_id: str,
    ):
        with tracer.start_as_current_span(
            "interview.session.start"
        ) as span:
            try:
                is_valid = await self.validator.validate_and_sync_session(
                    session_id,
                    user_id,
                )

                if not is_valid:
                    span.set_attribute(
                        "interview.session.outcome",
                        "not_found_or_unauthorized",
                    )
                    return error_response(
                        code=404,
                        error_message="Session not found or unauthorized",
                    )

                await self.repo_session.set_session_status(
                    session_id,
                    "active",
                )
                await self.repo_session.set_current_question_index(
                    session_id,
                    0,
                )

                span.set_attribute(
                    "interview.session.outcome",
                    "success",
                )

                return success_response(
                    code=200,
                    data={
                        "message": "Session started successfully",
                        "session_id": session_id,
                    },
                )

            except asyncio.CancelledError:
                span.set_attribute(
                    "interview.session.outcome",
                    "cancelled",
                )
                raise

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    Status(StatusCode.ERROR, type(exc).__name__)
                )
                span.set_attribute(
                    "interview.session.outcome",
                    "failed",
                )

                return error_response(
                    code=500,
                    error_message=str(exc),
                )
