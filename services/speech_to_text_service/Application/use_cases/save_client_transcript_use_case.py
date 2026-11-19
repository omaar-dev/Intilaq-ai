
from opentelemetry import trace

from Domain.contracts.interview_client_contract import InterviewClientContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class SaveClientTranscriptUseCase(TraceableService):

    def __init__(
        self,
        client_session_repo: InterviewClientContract,
    ):
        self._client_session_repo = client_session_repo

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.interview.client_transcript.save"
        ) as span:

            try:
                # Validate transcript
                if context.transcript is None:
                    raise ValueError("Transcript is missing.")

                # Validate answer
                if context.answer is None:
                    raise ValueError("Answer is missing.")

                # Attach transcript to answer
                context.answer.transcript = context.transcript.text

                # Persist updated answer
                await self._client_session_repo.update_answer(
                    interview_token=context.event.interview_token,
                    user_email=context.event.user_email,
                    answer=context.answer,
                )

                span.set_attribute(
                    "speech.interview.client_transcript.save.status",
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
