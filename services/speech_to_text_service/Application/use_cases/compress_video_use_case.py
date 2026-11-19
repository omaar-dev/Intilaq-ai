
from opentelemetry import trace

from Domain.contracts.video_compressor_contract import VideoCompressorContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService

tracer = trace.get_tracer("intilaqai.speech.use_cases")


class CompressVideoUseCase(TraceableService):

    def __init__(
        self,
        compressor: VideoCompressorContract,
    ):
        self._compressor = compressor

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.video.compress"
        ) as span:

            try:
                span.set_attribute(
                    "speech.operation",
                    "video_compression",
                )

                if context.original_video is None:
                    raise ValueError("Original media is missing.")

                if context.media_metadata is None:
                    raise ValueError("Media metadata is missing.")

                destination = context.workspace / "compressed.webm"

                context.compressed_video = await self._compressor.compress(
                    source=context.original_video,
                    destination=destination,
                )

                span.set_attribute(
                    "speech.video.compression.status",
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
