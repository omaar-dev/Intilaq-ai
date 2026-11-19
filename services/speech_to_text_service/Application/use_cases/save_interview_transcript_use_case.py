
from opentelemetry import trace

from Domain.contracts.interview_session_contract import InterviewSessionContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class SaveInterviewTranscriptUseCase(TraceableService):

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
            "speech.interview.transcript.save"
        ) as span:

            try:
                if context.transcript is None:
                    raise ValueError("Transcript is missing.")

                if context.question is None:
                    raise ValueError("Question is missing.")

                context.question.answer.transcript = (
                    context.transcript.text
                )

                await self._interview_session_repo.update_question(
                    session_id=context.event.session_id,
                    question=context.question,
                )

                span.set_attribute(
                    "speech.interview.transcript.save.status",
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
