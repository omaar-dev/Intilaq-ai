
from opentelemetry import trace

from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class ValidateTranscriptUseCase(TraceableService):

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.transcript.validate"
        ) as span:

            try:
                if context.transcript is None:
                    raise ValueError("Transcript is missing.")

                if not context.transcript.text.strip():
                    raise ValueError("Transcript is empty.")

                span.set_attribute(
                    "speech.transcript.validation.status",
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
