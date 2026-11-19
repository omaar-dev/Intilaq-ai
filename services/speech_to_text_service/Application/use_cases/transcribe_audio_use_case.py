
from opentelemetry import trace

from Domain.contracts.speech_recognizer_contract import SpeechRecognizerContract
from dtos.transcription_context import TranscriptionContext
from Core.base_service import TraceableService


tracer = trace.get_tracer("intilaqai.speech.use_cases")


class TranscribeAudioUseCase(TraceableService):

    def __init__(
        self,
        speech_recognizer: SpeechRecognizerContract,
    ):
        self._speech_recognizer = speech_recognizer

    async def execute(
        self,
        context: TranscriptionContext,
    ) -> TranscriptionContext:

        with tracer.start_as_current_span(
            "speech.audio.transcribe"
        ) as span:

            try:
                if context.normalized_audio is None:
                    raise ValueError("Normalized audio is missing.")

                context.transcript = (
                    await self._speech_recognizer.transcribe(
                        audio=context.normalized_audio
                    )
                )

                span.set_attribute(
                    "speech.audio.transcription.status",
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
