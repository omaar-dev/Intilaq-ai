
from opentelemetry import trace

from Domain.contracts.audio_normalizer_contract import AudioNormalizerContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class NormalizeAudioUseCase(TraceableService):

    def __init__(
        self,
        normalizer: AudioNormalizerContract,
    ):
        self._normalizer = normalizer

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.audio.normalize"
        ) as span:

            try:
                if context.extracted_audio is None:
                    raise ValueError("Extracted audio is missing.")

                context.normalized_audio = (
                    await self._normalizer.normalize(
                        source=context.extracted_audio,
                        workspace=context.workspace,
                    )
                )

                span.set_attribute(
                    "speech.audio.normalization.status",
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
