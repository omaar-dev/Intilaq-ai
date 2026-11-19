
from opentelemetry import trace

from Domain.contracts.interview_session_contract import InterviewSessionContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class LoadInterviewQuestionUseCase(TraceableService):

    def __init__(
        self,
        interview_session_repo: InterviewSessionContract,
    ):
        self._interview_session_repo = interview_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.interview.load_question"
        ) as span:

            try:
                context.question = (
                    await self._interview_session_repo.load_question(
                        session_id=context.event.session_id,
                        question_id=context.event.question_id,
                    )
                )

                span.set_attribute(
                    "speech.interview.question_load.status",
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
