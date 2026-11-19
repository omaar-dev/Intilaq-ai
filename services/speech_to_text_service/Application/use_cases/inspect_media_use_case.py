
from opentelemetry import trace

from Domain.contracts.media_inspector_contract import MediaInspectorContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class InspectMediaUseCase(TraceableService):

    def __init__(
        self,
        media_inspect: MediaInspectorContract,
    ):
        self._media_inspect = media_inspect

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.media.inspect"
        ) as span:

            try:
                if context.original_video is None:
                    raise ValueError("Original media path is missing.")

                context.media_metadata = await self._media_inspect.inspect(
                    context.original_video
                )

                span.set_attribute(
                    "speech.media.inspection.status",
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
