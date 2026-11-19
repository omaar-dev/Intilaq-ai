from opentelemetry import trace
from Domain.contracts.hr_interview_session_contract import HRInterviewSessionContract
from Core.base_service import TraceableService
from dtos.transcription_context import TranscriptionContext
from Domain.contracts.interview_client_contract import InterviewClientContract


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class LoadHRQuestionUseCase(TraceableService):

    def __init__(
        self,
        hr_interview_session_repo: HRInterviewSessionContract,
        client_session_repo: InterviewClientContract,
    ):
        self._hr_interview_session_repo = hr_interview_session_repo
        self._client_session_repo = client_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.interview.load_question_context"
        ) as span:

            try:
                span.set_attribute(
                    "speech.operation",
                    "load_interview_context",
                )

                # Load HR Question
                with tracer.start_as_current_span(
                    "speech.interview.load_question"
                ):
                    context.question = (
                        await self._hr_interview_session_repo.load_question(
                            interview_token=context.event.interview_token,
                            question_id=context.event.question_id,
                        )
                    )

                # Load Candidate Answer
                with tracer.start_as_current_span(
                    "speech.interview.load_answer"
                ):
                    context.answer = (
                        await self._client_session_repo.load_answer(
                            interview_token=context.event.interview_token,
                            user_email=context.event.user_email,
                            question_id=context.event.question_id,
                        )
                    )

                span.set_attribute(
                    "speech.interview.context_load.status",
                    "success",
                )

                return context

            except Exception as exc:
                span.record_exception(exc)
                span.set_status(
                    trace.Status(
                        trace.StatusCode.ERROR,
                        description=str(exc),
                    )
                )
                raise
