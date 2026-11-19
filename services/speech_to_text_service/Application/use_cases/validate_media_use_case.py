
from opentelemetry import trace

from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class ValidateMediaUseCase(TraceableService):

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.media.validate"
        ) as span:

            try:
                metadata = context.media_metadata

                if metadata is None:
                    raise ValueError("Media metadata is missing.")

                if metadata.duration_seconds <= 0:
                    raise ValueError("Invalid media duration.")

                if context.original_video.stat().st_size <= 0:
                    raise ValueError("Invalid media size.")

                span.set_attribute(
                    "speech.media.validation.status",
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
