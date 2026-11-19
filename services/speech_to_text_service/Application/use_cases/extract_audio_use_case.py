
from opentelemetry import trace

from Domain.contracts.audio_extractor_contract import AudioExtractorContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class ExtractAudioUseCase(TraceableService):

    def __init__(
        self,
        extractor: AudioExtractorContract,
    ):
        self._extractor = extractor

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.audio.extract"
        ) as span:

            try:
                span.set_attribute(
                    "speech.operation",
                    "audio_extraction",
                )

                if context.original_video is None:
                    raise ValueError("Original media is missing.")

                destination = context.workspace / "audio.opus"

                context.extracted_audio = await self._extractor.extract(
                    source=context.original_video,
                    destination=destination,
                )

                span.set_attribute(
                    "speech.audio.extraction.status",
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
